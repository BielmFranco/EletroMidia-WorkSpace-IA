"""Criar, editar, mover e excluir tickets.

Regras que este módulo garante:

- Toda mudança grava uma linha em `ticket_history`, com a origem (manual, ia,
  importacao). É a trilha de auditoria que a Fase 7 vai exigir da IA.
- Excluir é soft delete: preenche `excluido_em`, não apaga a linha.
- Listagens escondem o que foi excluído, salvo pedido explícito.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import OperacaoNaoPermitida, RecursoNaoEncontrado
from app.database import models
from app.database.models import OrigemAlteracao, Ticket
from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import kanban_service

# Rótulos de ação no histórico. Constantes, para não divergir entre chamadas.
ACAO_CRIADO = "criado"
ACAO_EDITADO = "editado"
ACAO_MOVIDO = "movido"
ACAO_EXCLUIDO = "excluido"


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _registrar(
    sessao: Session,
    ticket: Ticket,
    acao: str,
    *,
    origem: OrigemAlteracao,
    anterior: str | None = None,
    novo: str | None = None,
) -> None:
    """Acrescenta uma linha de histórico ao ticket."""
    ticket.historico.append(
        models.HistoricoTicket(
            action=acao,
            old_value=anterior,
            new_value=novo,
            source=origem,
        )
    )


def _proxima_posicao(sessao: Session, status_id: int) -> int:
    """Posição no fim da coluna: maior posição atual + 1."""
    maior = sessao.scalar(
        select(func.max(Ticket.position)).where(
            Ticket.status_id == status_id, Ticket.excluido_em.is_(None)
        )
    )
    return 0 if maior is None else maior + 1


def criar_ticket(
    sessao: Session,
    dados: TicketCriar,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
    commit: bool = True,
) -> Ticket:
    """Cria um ticket. Sem status informado, nasce na primeira coluna.

    `commit=False` deixa a transação aberta para o chamador: a importação cria
    muitos tickets e fecha tudo num commit só, para que um erro no meio desfaça
    o lote inteiro em vez de deixar metade gravada.
    """
    if dados.status_id is None:
        coluna = kanban_service.primeira_coluna(sessao)
    else:
        coluna = kanban_service.obter_coluna(sessao, dados.status_id)

    ticket = Ticket(
        title=dados.title,
        description=dados.description,
        status_id=coluna.id,
        priority=dados.priority,
        due_date=dados.due_date,
        assignee=dados.assignee,
        category=dados.category,
        source_import_id=dados.source_import_id,
        external_id=dados.external_id,
        position=_proxima_posicao(sessao, coluna.id),
    )
    sessao.add(ticket)
    sessao.flush()  # garante o id antes de registrar o histórico
    _registrar(sessao, ticket, ACAO_CRIADO, origem=origem, novo=ticket.title)
    if commit:
        sessao.commit()
    return ticket


def obter_ticket(
    sessao: Session, ticket_id: int, *, incluir_excluidos: bool = False
) -> Ticket:
    ticket = sessao.get(Ticket, ticket_id)
    if ticket is None or (ticket.excluido_em is not None and not incluir_excluidos):
        raise RecursoNaoEncontrado(f"Ticket {ticket_id} não existe.")
    return ticket


def listar_tickets(
    sessao: Session, *, incluir_excluidos: bool = False
) -> list[Ticket]:
    consulta = select(Ticket).order_by(Ticket.status_id, Ticket.position)
    if not incluir_excluidos:
        consulta = consulta.where(Ticket.excluido_em.is_(None))
    return list(sessao.scalars(consulta))


def editar_ticket(
    sessao: Session,
    ticket_id: int,
    dados: TicketEditar,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> Ticket:
    """Aplica só os campos enviados. Cada campo mudado vira uma linha de histórico."""
    ticket = obter_ticket(sessao, ticket_id)
    mudancas = dados.model_dump(exclude_unset=True)

    for campo, novo in mudancas.items():
        anterior = getattr(ticket, campo)
        if anterior == novo:
            continue
        setattr(ticket, campo, novo)
        _registrar(
            sessao,
            ticket,
            ACAO_EDITADO,
            origem=origem,
            anterior=f"{campo}={anterior}",
            novo=f"{campo}={novo}",
        )

    sessao.commit()
    return ticket


def _tickets_ordenados(
    sessao: Session, coluna_id: int, *, excluir_id: int | None = None
) -> list[Ticket]:
    """Tickets vivos de uma coluna, em ordem, opcionalmente sem um deles."""
    consulta = (
        select(Ticket)
        .where(Ticket.status_id == coluna_id, Ticket.excluido_em.is_(None))
        .order_by(Ticket.position, Ticket.id)
    )
    tickets = list(sessao.scalars(consulta))
    if excluir_id is not None:
        tickets = [t for t in tickets if t.id != excluir_id]
    return tickets


def _reindexar(tickets: list[Ticket]) -> None:
    """Renumera posições para 0..n-1 contíguos, na ordem da lista."""
    for indice, ticket in enumerate(tickets):
        if ticket.position != indice:
            ticket.position = indice


def mover_ticket(
    sessao: Session,
    ticket_id: int,
    *,
    coluna_id: int,
    posicao: int | None = None,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> Ticket:
    """Move o ticket para uma coluna e índice, renumerando as posições.

    `posicao` é o índice 0-based onde o card deve ficar; None joga no fim.
    Insere na lista da coluna destino e renumera 0..n-1, para que soltar no
    meio não deixe posições repetidas ou buracos. Trocando de coluna, a origem
    também é renumerada e a mudança vira histórico. Reordenar dentro da mesma
    coluna não gera histórico — não é uma troca de status.
    """
    ticket = obter_ticket(sessao, ticket_id)
    coluna = kanban_service.obter_coluna(sessao, coluna_id)
    antiga = ticket.status_id

    destino = _tickets_ordenados(sessao, coluna.id, excluir_id=ticket.id)
    indice = len(destino) if posicao is None else max(0, min(posicao, len(destino)))
    destino.insert(indice, ticket)

    ticket.status_id = coluna.id
    _reindexar(destino)

    if antiga != coluna.id:
        _reindexar(_tickets_ordenados(sessao, antiga, excluir_id=ticket.id))
        _registrar(
            sessao,
            ticket,
            ACAO_MOVIDO,
            origem=origem,
            anterior=str(antiga),
            novo=str(coluna.id),
        )

    sessao.commit()
    return ticket


def excluir_ticket(
    sessao: Session,
    ticket_id: int,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> Ticket:
    """Soft delete: esconde o ticket sem apagá-lo. Excluir duas vezes é recusado."""
    # Busca incluindo já excluídos: senão o segundo excluir diria "não existe"
    # em vez de "já excluído".
    ticket = obter_ticket(sessao, ticket_id, incluir_excluidos=True)
    if ticket.excluido_em is not None:
        raise OperacaoNaoPermitida(f"Ticket {ticket_id} já está excluído.")

    ticket.excluido_em = _agora()
    _registrar(sessao, ticket, ACAO_EXCLUIDO, origem=origem)
    sessao.commit()
    return ticket
