"""Regras prontas (presets) de importação por formato de planilha conhecido.

Alguns relatórios chegam sempre com o mesmo layout. Em vez de o usuário mapear
as colunas à mão toda vez, o sistema reconhece o formato pelos cabeçalhos e já
devolve o mapeamento. O usuário só revisa a prévia e confirma.

A detecção é tolerante a acento, maiúscula e pontuação: compara por uma chave
normalizada (só letras e números, sem acento, minúsculo). Assim "N° Obra",
"Nº Obra" e "n obra" batem na mesma coluna.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from app.schemas.importacao import MapeamentoColunas


# Indicadores ordinal/grau de "Nº"/"N°"/"1ª": tirados antes de normalizar, senão
# o NFKD transforma "º" em "o" e "Nº Obra" viraria "noobra" (!= "N° Obra").
_INDICADORES = {ord(c): None for c in "ºª°"}


def _chave(texto: str) -> str:
    """Normaliza um cabeçalho: sem acento nem ordinal, só alfanumérico, minúsculo."""
    texto = texto.translate(_INDICADORES)
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return "".join(c for c in sem_acento.lower() if c.isalnum())


@dataclass(frozen=True)
class Preset:
    """Uma regra de importação: como reconhecer a planilha e como mapeá-la."""

    nome: str
    # Campo do ticket -> chave normalizada (ou tupla de sinônimos) da coluna.
    campos: dict[str, str | tuple[str, ...]]
    # Chaves normalizadas que precisam existir para reconhecer o formato.
    detectar: tuple[str, ...]
    # Deriva a prioridade do texto da coluna de prioridade (valor normalizado
    # -> prioridade). Só vale se o campo "priority" for mapeado.
    priority_map: dict[str, str] | None = None


# Relatório "Status Obras" da Eletromidia. O usuário quer só estes quatro
# campos; as outras 33 colunas são descartadas. Nº Obra é o identificador
# (dedup) e aparece no card; Manutenção dos Elevadores vira o responsável.
STATUS_OBRAS = Preset(
    nome="Status Obras (Eletromidia)",
    campos={
        "title": "ponto",
        "external_id": "nobra",
        # "Ambiente" é o tipo de edificação ("Edifícios Residenciais"). A coluna
        # "Estado" do relatório é a UF e tem campo próprio — eram dois dados
        # diferentes disputando a categoria do card.
        "category": "ambiente",
        "state": "estado",
        "address": ("endereco", "enderecocompleto", "logradouro"),
        "point_code": ("codponto", "codigoponto"),
        "screens_count": ("telas", "qtdtelas"),
        "assignee": "manutencaodoselevadores",
        "due_date": "limitecontrato",
        "priority": "prazoemdias",
        # Quem executa e quando. O relatório traz as datas com hora
        # ("08/05/2025 12:11"); o normalizador descarta a hora.
        "installer": "instalador",
        "start_date": "inicioinstalacao",
        "end_date": "fiminstalacao",
        # "Status" do relatório não casa com nenhuma coluna do quadro
        # ("Instalação Agendada", "Aguardando Entrega de Material"). Mapear
        # aqui faz a tela montar o de/para em vez de jogar tudo no Backlog em
        # silêncio; o usuário escolhe o destino de cada situação uma vez.
        "status": "status",
    },
    detectar=("nobra", "ponto", "estado", "manutencaodoselevadores"),
    # "Prazo em Dias" é situação, não data: vira a urgência do card.
    priority_map={
        "vencido": "critica",
        "faltammenosde15dias": "alta",
        "faltammenosde30dias": "media",
        "faltammaisde30dias": "baixa",
    },
)

PRESETS: tuple[Preset, ...] = (STATUS_OBRAS,)


def detectar(cabecalhos: list[str]) -> tuple[str, MapeamentoColunas] | None:
    """Reconhece o formato pelos cabeçalhos e devolve (nome, mapeamento).

    Devolve None quando nenhum preset bate — aí o usuário mapeia à mão.
    """
    chave_para_real: dict[str, str] = {}
    for cabecalho in cabecalhos:
        chave_para_real.setdefault(_chave(cabecalho), cabecalho)

    for preset in PRESETS:
        if all(chave in chave_para_real for chave in preset.detectar):
            argumentos: dict[str, object] = {}
            for campo, alvo in preset.campos.items():
                chaves = (alvo,) if isinstance(alvo, str) else alvo
                for chave in chaves:
                    if chave in chave_para_real:
                        argumentos[campo] = chave_para_real[chave]
                        break
            # Só deriva a prioridade se a coluna de origem dela existir.
            if preset.priority_map and "priority" in argumentos:
                argumentos["priority_map"] = dict(preset.priority_map)
            return preset.nome, MapeamentoColunas(**argumentos)
    return None
