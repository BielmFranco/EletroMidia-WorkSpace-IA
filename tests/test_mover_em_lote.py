"""Mover os cards marcados na tela para uma coluna, todos de uma vez."""

from __future__ import annotations

from datetime import date

import pytest

from app.api import seguranca
from app.core.exceptions import RecursoNaoEncontrado
from app.schemas.ticket import TicketCriar
from app.services import kanban_service, ticket_service


def _coluna(sessao, nome):
    return next(c for c in kanban_service.listar_colunas(sessao) if c.name == nome)


def _cards(sessao, *titulos, coluna=None):
    status = _coluna(sessao, coluna).id if coluna else None
    return [ticket_service.criar_ticket(sessao, TicketCriar(title=t, status_id=status)) for t in titulos]


def _titulos_na(sessao, nome):
    coluna = _coluna(sessao, nome)
    return [t.title for t in ticket_service.listar_tickets(sessao) if t.status_id == coluna.id]


def test_move_todos_para_o_fim_da_coluna(sessao) -> None:
    _cards(sessao, "já estava", coluna="Em andamento")
    a, b = _cards(sessao, "A", "B")

    movidos = ticket_service.mover_em_lote(
        sessao, [a.id, b.id], coluna_id=_coluna(sessao, "Em andamento").id
    )

    assert movidos == 2
    assert _titulos_na(sessao, "Em andamento") == ["já estava", "A", "B"]
    assert _titulos_na(sessao, "Backlog") == []


def test_ordem_e_a_do_quadro_nao_a_do_clique(sessao) -> None:
    """Marcados de baixo para cima, entram de cima para baixo."""
    a, b, c = _cards(sessao, "A", "B", "C")

    ticket_service.mover_em_lote(sessao, [c.id, a.id, b.id], coluna_id=_coluna(sessao, "A fazer").id)

    assert _titulos_na(sessao, "A fazer") == ["A", "B", "C"]


def test_card_que_ja_esta_no_destino_fica_e_nao_conta(sessao) -> None:
    (no_destino,) = _cards(sessao, "no destino", coluna="A fazer")
    (outro,) = _cards(sessao, "outro")

    movidos = ticket_service.mover_em_lote(
        sessao, [no_destino.id, outro.id], coluna_id=_coluna(sessao, "A fazer").id
    )

    assert movidos == 1
    assert _titulos_na(sessao, "A fazer") == ["no destino", "outro"]


def test_coluna_de_origem_fica_sem_buraco(sessao) -> None:
    a, b, c = _cards(sessao, "A", "B", "C")

    ticket_service.mover_em_lote(sessao, [b.id], coluna_id=_coluna(sessao, "A fazer").id)

    sessao.expire_all()
    restantes = sorted(
        (t for t in ticket_service.listar_tickets(sessao) if t.status_id == a.status_id),
        key=lambda t: t.position,
    )
    assert [t.position for t in restantes] == [0, 1]


def test_mover_para_concluido_marca_a_conclusao(sessao) -> None:
    (card,) = [
        ticket_service.criar_ticket(
            sessao, TicketCriar(title="obra", start_date=date(2026, 3, 1), end_date=date(2026, 3, 9))
        )
    ]

    ticket_service.mover_em_lote(sessao, [card.id], coluna_id=kanban_service.coluna_final(sessao).id)

    assert card.completed_at.date() == date(2026, 3, 9)


def test_cada_card_ganha_historico(sessao) -> None:
    a, b = _cards(sessao, "A", "B")

    ticket_service.mover_em_lote(sessao, [a.id, b.id], coluna_id=_coluna(sessao, "A fazer").id)

    assert a.historico[-1].action == ticket_service.ACAO_MOVIDO
    assert b.historico[-1].action == ticket_service.ACAO_MOVIDO


def test_card_inexistente_nao_move_nenhum(sessao) -> None:
    (a,) = _cards(sessao, "A")

    with pytest.raises(RecursoNaoEncontrado):
        ticket_service.mover_em_lote(sessao, [a.id, 9999], coluna_id=_coluna(sessao, "A fazer").id)

    sessao.rollback()
    assert _titulos_na(sessao, "Backlog") == ["A"]


# --- Rota ------------------------------------------------------------------------------


def _auth(token):
    return {seguranca.CABECALHO: token}


def test_rota_move_e_responde_quantos(cliente, token, sessao) -> None:
    a, b = _cards(sessao, "A", "B")
    destino = _coluna(sessao, "Em revisão").id

    resposta = cliente.post(
        "/api/tickets/mover-em-lote",
        json={"ids": [a.id, b.id], "coluna_id": destino},
        headers=_auth(token),
    )

    assert resposta.status_code == 200
    assert resposta.json() == {"movidos": 2}


def test_rota_recusa_lista_vazia_coluna_inexistente_e_sem_token(cliente, token) -> None:
    url = "/api/tickets/mover-em-lote"
    assert cliente.post(url, json={"ids": [], "coluna_id": 1}, headers=_auth(token)).status_code == 422
    assert cliente.post(url, json={"ids": [1], "coluna_id": 999}, headers=_auth(token)).status_code == 404
    assert cliente.post(url, json={"ids": [1], "coluna_id": 1}).status_code == 401
