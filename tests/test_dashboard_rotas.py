"""Rota do dashboard, sob token."""

from __future__ import annotations

from app.api import seguranca
from app.schemas.ticket import TicketCriar
from app.services import ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def test_dashboard_exige_token(cliente) -> None:
    assert cliente.get("/api/dashboard").status_code == 401


def test_dashboard_vazio(cliente, token) -> None:
    resposta = cliente.get("/api/dashboard", headers=_auth(token))

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["total"] == 0
    assert len(corpo["por_prioridade"]) == 4
    assert len(corpo["por_coluna"]) == 5


def test_dashboard_reflete_tickets(cliente, token, sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="x", assignee="Ana"))

    corpo = cliente.get("/api/dashboard", headers=_auth(token)).json()

    assert corpo["total"] == 1
    assert corpo["por_responsavel"][0]["responsavel"] == "Ana"
