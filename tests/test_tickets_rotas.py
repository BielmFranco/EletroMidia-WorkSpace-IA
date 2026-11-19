"""Rota de criação manual de ticket, sob token."""

from __future__ import annotations

from app.api import seguranca
from app.services import kanban_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def test_criar_exige_token(cliente) -> None:
    assert cliente.post("/api/tickets", json={"title": "X"}).status_code == 401


def test_criar_nasce_na_primeira_coluna(cliente, token, sessao) -> None:
    resposta = cliente.post(
        "/api/tickets", json={"title": "Demanda manual"}, headers=_auth(token)
    )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["title"] == "Demanda manual"
    assert corpo["priority"] == "media"
    primeira = kanban_service.primeira_coluna(sessao)
    assert corpo["status_id"] == primeira.id

    # Aparece no quadro.
    quadro = cliente.get("/api/kanban", headers=_auth(token)).json()
    titulos = [t["title"] for c in quadro["colunas"] for t in c["tickets"]]
    assert "Demanda manual" in titulos


def test_criar_em_coluna_especifica(cliente, token, sessao) -> None:
    destino = kanban_service.listar_colunas(sessao)[2]  # Em andamento

    resposta = cliente.post(
        "/api/tickets",
        json={
            "title": "Direto em andamento",
            "priority": "alta",
            "assignee": "Ana",
            "status_id": destino.id,
        },
        headers=_auth(token),
    )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["status_id"] == destino.id
    assert corpo["priority"] == "alta"
    assert corpo["assignee"] == "Ana"


def test_criar_titulo_vazio_recusado(cliente, token) -> None:
    resposta = cliente.post(
        "/api/tickets", json={"title": "   "}, headers=_auth(token)
    )

    assert resposta.status_code == 422


def test_criar_coluna_inexistente_404(cliente, token) -> None:
    resposta = cliente.post(
        "/api/tickets",
        json={"title": "Fantasma", "status_id": 9999},
        headers=_auth(token),
    )

    assert resposta.status_code == 404


def test_criar_campo_desconhecido_recusado(cliente, token) -> None:
    resposta = cliente.post(
        "/api/tickets",
        json={"title": "X", "inesperado": "y"},
        headers=_auth(token),
    )

    assert resposta.status_code == 422


# --- Editar -----------------------------------------------------------------


def test_editar_muda_campos(cliente, token, sessao) -> None:
    from app.schemas.ticket import TicketCriar
    from app.services import ticket_service

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Original"))

    resposta = cliente.patch(
        f"/api/tickets/{ticket.id}",
        json={"title": "Editado", "priority": "alta", "assignee": "Ana"},
        headers=_auth(token),
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["title"] == "Editado"
    assert corpo["priority"] == "alta"
    assert corpo["assignee"] == "Ana"


def test_editar_titulo_vazio_recusado(cliente, token, sessao) -> None:
    from app.schemas.ticket import TicketCriar
    from app.services import ticket_service

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="X"))

    resposta = cliente.patch(
        f"/api/tickets/{ticket.id}", json={"title": "   "}, headers=_auth(token)
    )

    assert resposta.status_code == 422


def test_editar_inexistente_404(cliente, token) -> None:
    resposta = cliente.patch(
        "/api/tickets/9999", json={"title": "X"}, headers=_auth(token)
    )

    assert resposta.status_code == 404


# --- Excluir ----------------------------------------------------------------


def test_excluir_soft_e_some_do_quadro(cliente, token, sessao) -> None:
    from app.schemas.ticket import TicketCriar
    from app.services import ticket_service

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Excluir"))

    resposta = cliente.delete(f"/api/tickets/{ticket.id}", headers=_auth(token))

    assert resposta.status_code == 200
    assert resposta.json()["excluido"] is True

    quadro = cliente.get("/api/kanban", headers=_auth(token)).json()
    titulos = [t["title"] for c in quadro["colunas"] for t in c["tickets"]]
    assert "Excluir" not in titulos


def test_excluir_inexistente_404(cliente, token) -> None:
    resposta = cliente.delete("/api/tickets/9999", headers=_auth(token))

    assert resposta.status_code == 404


def test_excluir_duas_vezes_409(cliente, token, sessao) -> None:
    from app.schemas.ticket import TicketCriar
    from app.services import ticket_service

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Dup"))
    cliente.delete(f"/api/tickets/{ticket.id}", headers=_auth(token))

    resposta = cliente.delete(f"/api/tickets/{ticket.id}", headers=_auth(token))

    assert resposta.status_code == 409
