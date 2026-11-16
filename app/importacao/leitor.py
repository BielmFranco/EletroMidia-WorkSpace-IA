"""Lê o conteúdo cru de uma planilha .xlsx ou .csv.

Esta camada não conhece ticket nem banco: devolve só cabeçalhos e linhas de
texto. Validar e mapear é trabalho das fases seguintes. Assim o leitor é
testável com um arquivo de exemplo e nada mais.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.core.exceptions import DadosInvalidos

# Só estes dois. .xls binário antigo exigiria xlrd e ficou fora (ver
# requirements.txt). Outros formatos são recusados com mensagem clara.
EXTENSOES_SUPORTADAS = (".xlsx", ".csv")


@dataclass(frozen=True)
class TabelaPlanilha:
    """Resultado da leitura: cabeçalhos e linhas, tudo como texto ou None.

    `linhas` não inclui o cabeçalho. Cada linha tem o mesmo comprimento de
    `cabecalhos` (preenchida com None quando a planilha traz células a menos).
    """

    cabecalhos: list[str]
    linhas: list[list[str | None]]

    @property
    def total_linhas(self) -> int:
        return len(self.linhas)


def _texto(valor: object) -> str | None:
    """Normaliza uma célula para texto enxuto ou None.

    Datas viram ISO (o normalizador de data as reconhece); inteiros perdem o
    `.0` que o Excel põe em todo número; vazio e espaços viram None.
    """
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    texto = str(valor).strip()
    return texto or None


def _tabela(cabecalhos_crus: list[object], linhas_cruas: list[list[object]]) -> TabelaPlanilha:
    """Monta a TabelaPlanilha a partir de células cruas, já validando o cabeçalho."""
    cabecalhos = [_texto(c) for c in cabecalhos_crus]
    if not cabecalhos or all(c is None for c in cabecalhos):
        raise DadosInvalidos("A planilha não tem cabeçalho na primeira linha.")

    vazios = [i + 1 for i, c in enumerate(cabecalhos) if c is None]
    if vazios:
        raise DadosInvalidos(
            f"Há coluna sem nome no cabeçalho (posição {vazios[0]}). "
            "Nomeie todas as colunas ou remova as vazias."
        )

    nomes = [c for c in cabecalhos if c is not None]
    if len(set(nomes)) != len(nomes):
        raise DadosInvalidos(
            "Há nomes de coluna repetidos no cabeçalho. Cada coluna precisa "
            "de um nome único para o mapeamento funcionar."
        )

    largura = len(cabecalhos)
    linhas: list[list[str | None]] = []
    for crua in linhas_cruas:
        celulas = [_texto(v) for v in crua][:largura]
        celulas += [None] * (largura - len(celulas))  # completa linhas curtas
        if all(c is None for c in celulas):
            continue  # linha totalmente vazia: ignora, não é dado
        linhas.append(celulas)

    return TabelaPlanilha(cabecalhos=[c for c in cabecalhos if c is not None], linhas=linhas)


def _ler_xlsx(conteudo: bytes) -> TabelaPlanilha:
    try:
        planilha = load_workbook(
            io.BytesIO(conteudo), read_only=True, data_only=True
        )
    except InvalidFileException as erro:
        raise DadosInvalidos("Arquivo .xlsx inválido ou corrompido.") from erro
    except Exception as erro:  # openpyxl lança tipos variados em arquivo quebrado
        raise DadosInvalidos("Não foi possível ler o arquivo .xlsx.") from erro

    try:
        aba = planilha.active
        linhas = list(aba.iter_rows(values_only=True))
    finally:
        planilha.close()

    if not linhas:
        raise DadosInvalidos("A planilha está vazia.")

    cabecalho, *corpo = linhas
    return _tabela(list(cabecalho), [list(linha) for linha in corpo])


def _ler_csv(conteudo: bytes) -> TabelaPlanilha:
    # utf-8-sig tira o BOM que o Excel grava; se não for UTF-8, tenta latin-1,
    # que decodifica qualquer byte sem erro (comum em CSV exportado no Windows).
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = conteudo.decode("latin-1")

    if not texto.strip():
        raise DadosInvalidos("O arquivo .csv está vazio.")

    # Descobre o separador (vírgula, ponto e vírgula, tab) numa amostra.
    amostra = texto[:4096]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=",;\t")
    except csv.Error:
        dialeto = csv.excel  # cai no padrão vírgula se não conseguir decidir

    leitor = csv.reader(io.StringIO(texto), dialeto)
    linhas = list(leitor)
    if not linhas:
        raise DadosInvalidos("O arquivo .csv está vazio.")

    cabecalho, *corpo = linhas
    return _tabela(list(cabecalho), [list(linha) for linha in corpo])


def extensao_suportada(nome: str) -> bool:
    return nome.lower().endswith(EXTENSOES_SUPORTADAS)


def ler(nome: str, conteudo: bytes) -> TabelaPlanilha:
    """Lê a planilha pelo tipo do arquivo. Recusa formato não suportado e vazio."""
    if not conteudo:
        raise DadosInvalidos("O arquivo está vazio.")

    nome_baixo = nome.lower()
    if nome_baixo.endswith(".xlsx"):
        return _ler_xlsx(conteudo)
    if nome_baixo.endswith(".csv"):
        return _ler_csv(conteudo)

    raise DadosInvalidos(
        f"Formato não suportado: {nome}. Use .xlsx ou .csv "
        "(salve .xls antigo como .xlsx no Excel)."
    )
