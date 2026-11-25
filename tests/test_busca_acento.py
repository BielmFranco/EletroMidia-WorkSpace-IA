"""Busca que ignora acento e caixa.

O LIKE do SQLite só dobra maiúscula em ASCII: "A" casa com "a", mas "Â" não
casa com "â". Na prática, buscar "LÂMPADA" não achava "lâmpada" — e qualquer
termo acentuado só funcionava se o usuário acertasse a caixa.
"""

from __future__ import annotations

import pytest

from app.api import seguranca
from app.schemas.ticket import TicketCriar
from app.services import ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _achados(cliente, token, termo: str) -> list[str]:
    dados = cliente.get(f"/api/kanban?busca={termo}", headers=_auth(token)).json()
    return [t["title"] for c in dados["colunas"] for t in c["tickets"]]


@pytest.fixture
def quadro(sessao):
    for titulo in ("Trocar lâmpada do hall", "Revisão da Ibéria", "Manutenção OTIS"):
        ticket_service.criar_ticket(sessao, TicketCriar(title=titulo))


@pytest.mark.parametrize(
    "termo", ["lâmpada", "LÂMPADA", "lampada", "LAMPADA", "Lâmpada", "lÂmPaDa"]
)
def test_acha_com_qualquer_acento_e_caixa(cliente, token, quadro, termo) -> None:
    assert _achados(cliente, token, termo) == ["Trocar lâmpada do hall"]


def test_termo_sem_acento_acha_titulo_com_acento(cliente, token, quadro) -> None:
    assert _achados(cliente, token, "iberia") == ["Revisão da Ibéria"]


def test_termo_com_acento_acha_titulo_sem_acento(sessao, cliente, token) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Manutencao sem acento"))

    assert _achados(cliente, token, "manutenção") == ["Manutencao sem acento"]


def test_busca_continua_filtrando_de_verdade(cliente, token, quadro) -> None:
    """A tolerância não pode virar "acha tudo"."""
    assert _achados(cliente, token, "elevador") == []


def test_busca_casa_nos_campos_novos(sessao, cliente, token) -> None:
    ticket_service.criar_ticket(
        sessao,
        TicketCriar(title="Obra", installer="José Gleidson", tower="Torre Barcelona"),
    )

    assert _achados(cliente, token, "jose gleidson") == ["Obra"]
    assert _achados(cliente, token, "BARCELONA") == ["Obra"]


def test_busca_com_espaco_preserva_a_frase(sessao, cliente, token) -> None:
    """`sem_acento` mantém espaços; `chave` não serviria aqui."""
    ticket_service.criar_ticket(sessao, TicketCriar(title="Rua 7 de Setembro"))

    assert _achados(cliente, token, "7 de setembro") == ["Rua 7 de Setembro"]
