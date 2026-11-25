"""Importação de planilha: prévia sem gravar e gravação transacional.

Duas funções públicas:

- `preparar` lê a tabela já lida pelo leitor, aplica o mapeamento e a
  validação, e devolve o que entraria, o que seria recusado e o que é
  duplicata. Não escreve nada no banco.
- `executar` chama `preparar` e grava os válidos numa transação única, mais a
  linha de `imports` que dá rastreabilidade a cada ticket criado.

Dedup: o banco garante unicidade de `external_id` só dentro de uma mesma
importação (UNIQUE source_import_id + external_id). Reimportar o mesmo arquivo
geraria outro `import_id`, então o banco não barraria — por isso o dedup entre
importações é feito aqui: pula a linha cujo `external_id` já existe em algum
ticket não excluído, e também a segunda ocorrência dentro do próprio arquivo.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DadosInvalidos
from app.database import models
from app.database.models import OrigemAlteracao, StatusImportacao
from app.importacao import normalizacao
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar
from app.services import kanban_service, ticket_service

# Quantos valores distintos de status a tela aceita mostrar para o usuário
# ligar um a um. Acima disso, a coluna escolhida provavelmente não é status
# (um identificador, por exemplo) e a tela diz isso em vez de travar.
MAX_VALORES_STATUS = 40


@dataclass(frozen=True)
class LinhaRejeitada:
    """Uma linha que não entra, com o número (1 = primeira linha de dados)."""

    linha: int
    motivo: str


@dataclass
class PreviaImportacao:
    """O que aconteceria se o usuário confirmasse. Nenhuma escrita até aqui."""

    validos: list[TicketCriar] = field(default_factory=list)
    rejeitados: list[LinhaRejeitada] = field(default_factory=list)
    duplicados: list[int] = field(default_factory=list)
    # Valores da coluna de status que não casaram com nenhuma coluna do quadro,
    # e quantas linhas trouxeram cada um. Essas linhas entram, mas na primeira
    # coluna — a tela avisa antes de o usuário confirmar.
    status_ignorados: Counter[str] = field(default_factory=Counter)

    @property
    def total(self) -> int:
        return len(self.validos) + len(self.rejeitados) + len(self.duplicados)

    def status(self) -> StatusImportacao:
        """Classifica o resultado para registrar em `imports`."""
        if not self.validos:
            return StatusImportacao.ERRO
        if self.rejeitados or self.duplicados:
            return StatusImportacao.PARCIAL
        return StatusImportacao.CONCLUIDA


def _externos_existentes(sessao: Session) -> set[str]:
    """external_id de todos os tickets não excluídos. Base do dedup entre arquivos."""
    consulta = select(models.Ticket.external_id).where(
        models.Ticket.external_id.is_not(None),
        models.Ticket.excluido_em.is_(None),
    )
    return {valor for valor in sessao.scalars(consulta) if valor}


def _indices(tabela: TabelaPlanilha, mapa: MapeamentoColunas) -> dict[str, int]:
    """Posição de cada coluna mapeada no cabeçalho. Coluna ausente é erro de mapeamento."""
    posicao = {nome: i for i, nome in enumerate(tabela.cabecalhos)}
    faltando = [c for c in mapa.colunas_usadas() if c not in posicao]
    if faltando:
        raise DadosInvalidos(
            "O mapeamento aponta para colunas que não existem na planilha: "
            + ", ".join(repr(c) for c in faltando)
        )
    return posicao


def _destinos(sessao: Session) -> dict[str, int]:
    """Nome normalizado de cada coluna do quadro para o seu id."""
    return {
        normalizacao.chave(coluna.name): coluna.id
        for coluna in kanban_service.listar_colunas(sessao)
    }


def _coluna_destino(
    bruto: str, mapa: MapeamentoColunas, destinos: dict[str, int]
) -> int | None:
    """Resolve o texto da coluna de status para um id de coluna do quadro.

    Procura primeiro no `status_map` que o usuário montou na tela; sem entrada
    lá, tenta o próprio valor da célula como nome de coluna (planilha que já
    escreve "Em andamento" não precisa de mapa). Nada encontrado devolve None:
    a linha entra na primeira coluna e o valor é contado para a tela avisar.
    """
    alvo = bruto
    if mapa.status_map:
        # O mapa vem da tela com os valores crus como chave; normalizar os dois
        # lados evita que acento ou caixa diferente perca a entrada.
        por_chave = {normalizacao.chave(k): v for k, v in mapa.status_map.items()}
        alvo = por_chave.get(normalizacao.chave(bruto), bruto)
    return destinos.get(normalizacao.chave(alvo))


def _campos_da_linha(
    linha: list[str | None],
    mapa: MapeamentoColunas,
    posicao: dict[str, int],
    destinos: dict[str, int],
) -> tuple[dict[str, object], str | None]:
    """Monta os campos do ticket a partir de uma linha, já normalizando tipos.

    Devolve também o valor de status que não foi reconhecido, quando houver —
    quem chama decide o que fazer com ele (aqui: contar e seguir).

    Pode levantar DadosInvalidos (prioridade/data inválidas). O título vazio é
    deixado para o schema do ticket recusar, para a mensagem sair padronizada.
    """

    def valor(coluna: str | None) -> str | None:
        if coluna is None:
            return None
        return linha[posicao[coluna]]

    # Célula de título vazia vira "" (não None): assim o validador do ticket
    # recusa com a mensagem em português "O título do ticket não pode ser
    # vazio.", em vez do erro de tipo em inglês do Pydantic.
    campos: dict[str, object] = {"title": valor(mapa.title) or ""}

    if mapa.description:
        campos["description"] = valor(mapa.description)
    if mapa.assignee:
        campos["assignee"] = valor(mapa.assignee)
    if mapa.category:
        campos["category"] = valor(mapa.category)
    if mapa.external_id:
        campos["external_id"] = valor(mapa.external_id)
    if mapa.installer:
        campos["installer"] = valor(mapa.installer)
    if mapa.tower:
        campos["tower"] = valor(mapa.tower)

    bruto_prioridade = valor(mapa.priority) if mapa.priority else None
    if bruto_prioridade is not None:
        if mapa.priority_map:
            # Preset com mapa de valores (ex.: "Vencido" -> crítica). Valor fora
            # do mapa deixa a prioridade padrão, sem derrubar a linha.
            derivada = normalizacao.prioridade_derivada(
                bruto_prioridade, mapa.priority_map
            )
            if derivada is not None:
                campos["priority"] = derivada
        else:
            campos["priority"] = normalizacao.prioridade(bruto_prioridade)

    bruto_data = valor(mapa.due_date) if mapa.due_date else None
    if bruto_data is not None:
        campos["due_date"] = normalizacao.data(bruto_data)

    # Período do serviço. Vazio não é erro: obra ainda não agendada.
    for campo, coluna in (("start_date", mapa.start_date), ("end_date", mapa.end_date)):
        bruto = valor(coluna) if coluna else None
        if bruto:
            campos[campo] = normalizacao.data(bruto)

    status_ignorado = None
    bruto_status = valor(mapa.status) if mapa.status else None
    if bruto_status:
        destino = _coluna_destino(bruto_status, mapa, destinos)
        if destino is None:
            # Status desconhecido não derruba a demanda: o card existe e vai
            # para a primeira coluna, mas o valor é devolvido para a contagem.
            status_ignorado = bruto_status
        else:
            campos["status_id"] = destino

    return campos, status_ignorado


def valores_da_coluna(
    tabela: TabelaPlanilha, coluna: str, *, limite: int = MAX_VALORES_STATUS
) -> tuple[list[tuple[str, int]], int]:
    """Valores distintos de uma coluna, do mais frequente ao menos, com contagem.

    É o que a tela precisa para o usuário ligar cada situação da planilha a uma
    coluna do quadro. Agrupa por chave normalizada (acento e caixa não criam
    valores diferentes) e devolve a grafia que apareceu primeiro. O segundo item
    do retorno é o total de distintos, que pode ser maior que `limite`.
    """
    if coluna not in tabela.cabecalhos:
        raise DadosInvalidos(f"A planilha não tem a coluna {coluna!r}.")
    indice = tabela.cabecalhos.index(coluna)

    contagem: Counter[str] = Counter()
    grafia: dict[str, str] = {}
    for linha in tabela.linhas:
        bruto = linha[indice]
        if not bruto:
            continue
        chave = normalizacao.chave(bruto)
        if not chave:
            continue
        contagem[chave] += 1
        grafia.setdefault(chave, bruto)

    ordenados = [(grafia[c], n) for c, n in contagem.most_common()]
    return ordenados[:limite], len(ordenados)


def preparar(
    sessao: Session, tabela: TabelaPlanilha, mapa: MapeamentoColunas
) -> PreviaImportacao:
    """Valida linha a linha sem gravar. Classifica em válido, rejeitado, duplicado."""
    posicao = _indices(tabela, mapa)
    existentes = _externos_existentes(sessao)
    destinos = _destinos(sessao) if mapa.status else {}
    vistos_no_arquivo: set[str] = set()
    previa = PreviaImportacao()

    for numero, linha in enumerate(tabela.linhas, start=1):
        try:
            campos, status_ignorado = _campos_da_linha(linha, mapa, posicao, destinos)
        except DadosInvalidos as erro:
            previa.rejeitados.append(LinhaRejeitada(numero, str(erro)))
            continue

        externo = campos.get("external_id")
        if isinstance(externo, str) and (
            externo in existentes or externo in vistos_no_arquivo
        ):
            previa.duplicados.append(numero)
            continue

        try:
            ticket = TicketCriar(**campos)
        except ValidationError as erro:
            previa.rejeitados.append(LinhaRejeitada(numero, _motivo(erro)))
            continue

        previa.validos.append(ticket)
        if status_ignorado is not None:
            previa.status_ignorados[status_ignorado] += 1
        if isinstance(externo, str):
            vistos_no_arquivo.add(externo)

    return previa


def _motivo(erro: ValidationError) -> str:
    """Primeira mensagem de um erro de validação, em texto curto para a tela."""
    problemas = erro.errors()
    if not problemas:
        return "Linha inválida."
    primeiro = problemas[0]
    campo = ".".join(str(p) for p in primeiro.get("loc", ())) or "campo"
    return f"{campo}: {primeiro.get('msg', 'valor inválido')}"


def executar(
    sessao: Session,
    *,
    nome_arquivo: str,
    tabela: TabelaPlanilha,
    mapa: MapeamentoColunas,
) -> models.Importacao:
    """Grava os tickets válidos e a linha de importação numa transação única.

    Devolve o registro de `imports`, de onde saem a contagem e o status
    (concluída, parcial ou erro). Nada é gravado parcialmente: um erro no meio
    desfaz o lote inteiro.
    """
    previa = preparar(sessao, tabela, mapa)

    importacao = models.Importacao(
        filename=nome_arquivo,
        records_count=len(previa.validos),
        status=previa.status(),
    )
    sessao.add(importacao)
    sessao.flush()  # id da importação, para carimbar cada ticket

    for ticket in previa.validos:
        dados = ticket.model_copy(update={"source_import_id": importacao.id})
        ticket_service.criar_ticket(
            sessao, dados, origem=OrigemAlteracao.IMPORTACAO, commit=False
        )

    sessao.commit()
    return importacao
