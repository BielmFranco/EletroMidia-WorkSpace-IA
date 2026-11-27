"""Operações sobre as colunas do quadro."""

from __future__ import annotations

import logging

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import (
    DadosInvalidos,
    OperacaoNaoPermitida,
    RecursoNaoEncontrado,
)
from app.database import models

log = logging.getLogger(__name__)


def listar_colunas(sessao: Session) -> list[models.ColunaKanban]:
    """Colunas na ordem do quadro."""
    return list(
        sessao.scalars(
            select(models.ColunaKanban).order_by(models.ColunaKanban.position)
        )
    )


def primeira_coluna(sessao: Session) -> models.ColunaKanban:
    """Coluna de menor posição. É onde um ticket sem status definido nasce."""
    coluna = sessao.scalars(
        select(models.ColunaKanban).order_by(models.ColunaKanban.position).limit(1)
    ).first()
    if coluna is None:
        # Só acontece se a semeadura não rodou — falha clara, não silenciosa.
        raise RecursoNaoEncontrado("Nenhuma coluna existe no quadro.")
    return coluna


def coluna_final(sessao: Session) -> models.ColunaKanban:
    """Coluna de maior posição: o estado terminal do quadro ("Concluído").

    Identifica o concluído pela posição, não pelo nome: renomear a última
    coluna não quebra a marcação de conclusão.
    """
    coluna = sessao.scalars(
        select(models.ColunaKanban)
        .order_by(models.ColunaKanban.position.desc())
        .limit(1)
    ).first()
    if coluna is None:
        raise RecursoNaoEncontrado("Nenhuma coluna existe no quadro.")
    return coluna


def coluna_de_instalacao(sessao: Session) -> models.ColunaKanban | None:
    """A coluna marcada como "instalação marcada", se alguma estiver."""
    return sessao.scalars(
        select(models.ColunaKanban).where(models.ColunaKanban.marca_instalacao.is_(True))
    ).first()


def marcar_instalacao(sessao: Session, coluna_id: int, ativa: bool) -> models.ColunaKanban:
    """Liga ou desliga a marca de "instalação marcada" numa coluna.

    No máximo uma coluna carrega a marca: ligar numa desliga nas outras. A
    última coluna é recusada — ela conclui os cards, e mandar para lá toda obra
    com data marcaria como concluída uma instalação que ainda nem aconteceu.

    Não faz commit: quem chama aplica a regra aos cards na mesma transação.
    """
    coluna = obter_coluna(sessao, coluna_id)
    if ativa:
        if coluna.id == coluna_final(sessao).id:
            raise OperacaoNaoPermitida(
                "A última coluna conclui os cards e não pode receber as obras "
                "com instalação marcada. Escolha uma coluna antes dela."
            )
        sessao.execute(
            update(models.ColunaKanban)
            .where(models.ColunaKanban.id != coluna.id)
            .values(marca_instalacao=False)
        )
    coluna.marca_instalacao = ativa
    sessao.flush()
    return coluna


def obter_coluna(sessao: Session, coluna_id: int) -> models.ColunaKanban:
    coluna = sessao.get(models.ColunaKanban, coluna_id)
    if coluna is None:
        raise RecursoNaoEncontrado(f"Coluna {coluna_id} não existe.")
    return coluna


# --- Editar o quadro --------------------------------------------------------
# Até aqui as colunas eram fixas, semeadas uma vez. Estas funções deixam o
# usuário montar o fluxo dele — criar, renomear, reordenar e excluir —, e por
# isso cada uma precisa defender duas invariantes que o resto do código assume:
# as posições são 0..n-1 sem buraco, e o quadro nunca fica sem coluna.

LIMITE_COLUNAS = 12
"""Teto de colunas. Acima disso o quadro deixa de caber na tela e vira rolagem
horizontal infinita; é limite de usabilidade, não do banco."""

TAMANHO_NOME = 80  # igual ao da coluna no banco


def _renumerar(sessao: Session) -> None:
    """Deixa as posições em 0..n-1, na ordem atual.

    `coluna_final` lê o estado concluído pela maior posição, e `primeira_coluna`
    pelo menor: buraco na numeração não quebra nenhuma das duas, mas posições
    repetidas deixariam a ordem do quadro ao acaso do id.
    """
    for indice, coluna in enumerate(listar_colunas(sessao)):
        if coluna.position != indice:
            coluna.position = indice


def _nome_valido(sessao: Session, nome: str, *, ignorar: int | None = None) -> str:
    limpo = " ".join(nome.split())
    if not limpo:
        raise DadosInvalidos("O nome da coluna não pode ficar vazio.")
    if len(limpo) > TAMANHO_NOME:
        raise DadosInvalidos(
            f"O nome da coluna passa de {TAMANHO_NOME} caracteres."
        )
    existente = sessao.scalar(
        select(models.ColunaKanban).where(
            func.lower(models.ColunaKanban.name) == limpo.lower()
        )
    )
    # Comparação sem caixa: o banco barraria só "Backlog" igual a "Backlog", e
    # duas colunas "Backlog"/"backlog" lado a lado seriam indistinguíveis.
    if existente is not None and existente.id != ignorar:
        raise OperacaoNaoPermitida(f'Já existe uma coluna chamada "{existente.name}".')
    return limpo


def contar_cards(sessao: Session, coluna_id: int) -> int:
    """Cards apontando para a coluna, inclusive os que estão na lixeira.

    O da lixeira conta porque ele guarda a coluna de origem: apagar a coluna
    sem levá-lo junto deixaria a restauração sem destino.
    """
    return int(
        sessao.scalar(
            select(func.count())
            .select_from(models.Ticket)
            .where(models.Ticket.status_id == coluna_id)
        )
        or 0
    )


def criar_coluna(sessao: Session, nome: str) -> models.ColunaKanban:
    """Cria uma coluna no fim do quadro.

    O fim é onde Jira e Trello põem a coluna nova, e é também onde este
    sistema lê o estado concluído (`coluna_final`): quem cria uma coluna no
    fim passa a marcar conclusão por ela. A tela diz isso antes do clique.
    """
    atuais = listar_colunas(sessao)
    if len(atuais) >= LIMITE_COLUNAS:
        raise OperacaoNaoPermitida(
            f"O quadro já tem {LIMITE_COLUNAS} colunas, que é o limite."
        )
    coluna = models.ColunaKanban(
        name=_nome_valido(sessao, nome), position=len(atuais)
    )
    sessao.add(coluna)
    sessao.commit()
    log.info("Coluna criada: %s", coluna.name)
    return coluna


def renomear_coluna(sessao: Session, coluna_id: int, nome: str) -> models.ColunaKanban:
    """Troca o nome da coluna. Não move nem mexe em card nenhum."""
    coluna = obter_coluna(sessao, coluna_id)
    coluna.name = _nome_valido(sessao, nome, ignorar=coluna.id)
    sessao.commit()
    return coluna


def mover_coluna(
    sessao: Session, coluna_id: int, posicao: int
) -> list[models.ColunaKanban]:
    """Põe a coluna no índice dado e renumera o resto."""
    colunas = listar_colunas(sessao)
    alvo = next((c for c in colunas if c.id == coluna_id), None)
    if alvo is None:
        raise RecursoNaoEncontrado(f"Coluna {coluna_id} não existe.")
    destino = max(0, min(posicao, len(colunas) - 1))
    colunas.remove(alvo)
    colunas.insert(destino, alvo)
    for indice, coluna in enumerate(colunas):
        coluna.position = indice
    sessao.commit()
    return colunas


def excluir_coluna(
    sessao: Session, coluna_id: int, destino_id: int | None = None
) -> int:
    """Apaga a coluna. Devolve quantos cards foram levados para `destino_id`.

    Coluna com card só sai com destino informado: apagar card junto com a
    coluna seria perda silenciosa de dado, e deixar o card sem coluna quebraria
    o quadro. A última coluna do quadro não sai de jeito nenhum — sem coluna
    nenhuma, não há onde um ticket nascer.
    """
    coluna = obter_coluna(sessao, coluna_id)
    if len(listar_colunas(sessao)) <= 1:
        raise OperacaoNaoPermitida(
            "Esta é a única coluna do quadro; o quadro não pode ficar sem nenhuma."
        )

    cards = contar_cards(sessao, coluna_id)
    if cards and destino_id is None:
        raise OperacaoNaoPermitida(
            f'A coluna "{coluna.name}" tem {cards} card(s). '
            "Escolha para qual coluna eles vão antes de excluir."
        )

    movidos = 0
    if cards:
        if destino_id == coluna_id:
            raise OperacaoNaoPermitida("O destino tem de ser outra coluna.")
        destino = obter_coluna(sessao, destino_id)  # type: ignore[arg-type]
        # Os cards entram no fim do destino. Reaproveitar a posição antiga
        # empilharia dois cards no mesmo índice e a ordem viraria sorteio.
        maior = sessao.scalar(
            select(func.max(models.Ticket.position)).where(
                models.Ticket.status_id == destino.id,
                models.Ticket.excluido_em.is_(None),
            )
        )
        deslocamento = 0 if maior is None else maior + 1
        sessao.execute(
            update(models.Ticket)
            .where(models.Ticket.status_id == coluna_id)
            .values(
                status_id=destino.id,
                position=models.Ticket.position + deslocamento,
            )
        )
        movidos = cards

    # O UPDATE acima moveu os cards no banco, mas a coleção `coluna.tickets`
    # já carregada ainda os teria em mãos — e apagar a coluna com ela cheia
    # faria o ORM tentar deixar os cards sem coluna.
    sessao.expire(coluna, ["tickets"])
    sessao.delete(coluna)
    sessao.flush()
    _renumerar(sessao)
    sessao.commit()
    # O UPDATE em conjunto passa por fora do mapa de identidade do ORM: sem
    # isto, objetos já carregados continuariam dizendo a coluna antiga.
    sessao.expire_all()
    log.info("Coluna excluída: %s (%s card(s) movidos)", coluna.name, movidos)
    return movidos
