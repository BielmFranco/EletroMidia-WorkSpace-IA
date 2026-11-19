"""Rotas do Kanban: ler o quadro e mover um card, sob token."""

from __future__ import annotations

from app.api import seguranca
from app.schemas.ticket import TicketCriar
from app.services import kanban_service, ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def test_kanban_exige_token(cliente) -> None:
    assert cliente.get("/api/kanban").status_code == 401


def test_kanban_lista_colunas_e_tickets(cliente, token, sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Primeira"))

    resposta = cliente.get("/api/kanban", headers=_auth(token))

    assert resposta.status_code == 200
    colunas = resposta.json()["colunas"]
    nomes = [c["name"] for c in colunas]
    assert nomes == ["Backlog", "A fazer", "Em andamento", "Em revisão", "Concluído"]
    backlog = next(c for c in colunas if c["name"] == "Backlog")
    assert [t["title"] for t in backlog["tickets"]] == ["Primeira"]


def test_kanban_traz_total_real(cliente, token, sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="a"))
    ticket_service.criar_ticket(sessao, TicketCriar(title="b"))

    resp = cliente.get("/api/kanban", headers=_auth(token)).json()
    backlog = next(c for c in resp["colunas"] if c["name"] == "Backlog")

    assert backlog["total"] == 2
    assert len(backlog["tickets"]) == 2  # abaixo do teto, mostra todos


def test_kanban_nao_mostra_excluido(cliente, token, sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Some"))
    ticket_service.excluir_ticket(sessao, ticket.id)

    resposta = cliente.get("/api/kanban", headers=_auth(token))

    titulos = [t["title"] for c in resposta.json()["colunas"] for t in c["tickets"]]
    assert "Some" not in titulos


def test_mover_troca_coluna(cliente, token, sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Mover"))
    destino = kanban_service.listar_colunas(sessao)[2]  # Em andamento

    resposta = cliente.post(
        f"/api/tickets/{ticket.id}/mover",
        json={"coluna_id": destino.id, "posicao": 0},
        headers=_auth(token),
    )

    assert resposta.status_code == 200
    assert resposta.json()["status_id"] == destino.id


def test_mover_ticket_inexistente_404(cliente, token) -> None:
    resposta = cliente.post(
        "/api/tickets/9999/mover",
        json={"coluna_id": 1},
        headers=_auth(token),
    )

    assert resposta.status_code == 404


def test_mover_coluna_inexistente_404(cliente, token, sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="X"))

    resposta = cliente.post(
        f"/api/tickets/{ticket.id}/mover",
        json={"coluna_id": 9999},
        headers=_auth(token),
    )

    assert resposta.status_code == 404
