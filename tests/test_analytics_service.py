"""Métricas de tempo: lead time, conclusões por dia, taxa de conclusão.

Tudo depende de `completed_at`, preenchido ao mover um card para a coluna
final. Os testes concluem via `mover_ticket`, o mesmo caminho da tela.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.api import seguranca
from app.database.models import agora
from app.schemas.ticket import TicketCriar
from app.services import analytics_service, kanban_service, ticket_service


def _auth(token):
    return {seguranca.CABECALHO: token}


def _concluir(sessao, titulo: str):
    """Cria um ticket e o move para a coluna final (marca completed_at)."""
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title=titulo))
    final = kanban_service.coluna_final(sessao)
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=final.id)
    return ticket


def test_resumo_vazio_sem_concluidos(sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Aberta"))

    dados = analytics_service.resumo(sessao)

    assert dados["total"] == 1
    assert dados["concluidos"] == 0
    assert dados["taxa_conclusao"] == 0.0
    assert dados["lead_time"]["amostra"] == 0
    assert dados["lead_time"]["media_dias"] is None
    assert dados["concluidos_por_dia"] == []


def test_taxa_de_conclusao(sessao) -> None:
    _concluir(sessao, "Feita")
    ticket_service.criar_ticket(sessao, TicketCriar(title="Pendente"))

    dados = analytics_service.resumo(sessao)

    assert dados["total"] == 2
    assert dados["concluidos"] == 1
    assert dados["taxa_conclusao"] == 0.5


def test_lead_time_em_dias(sessao) -> None:
    # Nasce 4 dias atrás; concluir agora dá ~4 dias de lead time.
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Antiga"))
    ticket.created_at = agora() - timedelta(days=4)
    sessao.commit()
    final = kanban_service.coluna_final(sessao)
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=final.id)

    lt = analytics_service.resumo(sessao)["lead_time"]

    assert lt["amostra"] == 1
    assert lt["media_dias"] == pytest.approx(4.0, abs=0.1)
    assert lt["mediana_dias"] == pytest.approx(4.0, abs=0.1)


def test_concluidos_por_dia_conta(sessao) -> None:
    _concluir(sessao, "A")
    _concluir(sessao, "B")

    por_dia = analytics_service.resumo(sessao)["concluidos_por_dia"]

    assert len(por_dia) == 1  # ambas concluídas hoje
    assert por_dia[0]["total"] == 2


def test_analytics_rota_vazia(cliente, token) -> None:
    resposta = cliente.get("/api/analytics", headers=_auth(token))

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["concluidos"] == 0
    assert corpo["lead_time"]["amostra"] == 0
