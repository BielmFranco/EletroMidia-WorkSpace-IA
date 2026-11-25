"""Filtros do quadro: instalador, empresa, categoria, torre e período.

Todos combinam com E e rodam no banco. O caso que justifica o arquivo inteiro
é o filtro de período: ele é por interseção, não por data de início.
"""

from __future__ import annotations

from datetime import date

from app.api import seguranca
from app.schemas.ticket import TicketCriar
from app.services import ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _criar(sessao, titulo, **campos):
    return ticket_service.criar_ticket(sessao, TicketCriar(title=titulo, **campos))


def _titulos(cliente, token, consulta: str) -> list[str]:
    dados = cliente.get(f"/api/kanban{consulta}", headers=_auth(token)).json()
    return [t["title"] for c in dados["colunas"] for t in c["tickets"]]


def _total(cliente, token, consulta: str) -> int:
    dados = cliente.get(f"/api/kanban{consulta}", headers=_auth(token)).json()
    return sum(c["total"] for c in dados["colunas"])


# --- Eixos simples ----------------------------------------------------------


def test_filtra_por_instalador(cliente, token, sessao) -> None:
    _criar(sessao, "Do Alan", installer="Alan de Jesus")
    _criar(sessao, "Do Jose", installer="Jose Gleidson")

    assert _titulos(cliente, token, "?instalador=Alan de Jesus") == ["Do Alan"]


def test_filtra_por_empresa_categoria_e_torre(cliente, token, sessao) -> None:
    _criar(sessao, "Alvo", assignee="OTIS", category="Edifícios Residenciais", tower="Torre A")
    _criar(sessao, "Outra", assignee="VITALTEC", category="Edifícios Comerciais", tower="Torre B")

    assert _titulos(cliente, token, "?empresa=OTIS") == ["Alvo"]
    assert _titulos(cliente, token, "?categoria=Edifícios Comerciais") == ["Outra"]
    assert _titulos(cliente, token, "?torre=Torre A") == ["Alvo"]


def test_filtros_combinam_com_e(cliente, token, sessao) -> None:
    _criar(sessao, "Alan na OTIS", installer="Alan", assignee="OTIS")
    _criar(sessao, "Alan na VITALTEC", installer="Alan", assignee="VITALTEC")
    _criar(sessao, "Jose na OTIS", installer="Jose", assignee="OTIS")

    assert _titulos(cliente, token, "?instalador=Alan&empresa=OTIS") == ["Alan na OTIS"]


def test_sem_filtro_traz_tudo(cliente, token, sessao) -> None:
    _criar(sessao, "Uma", installer="Alan")
    _criar(sessao, "Outra")

    assert _total(cliente, token, "") == 2


# --- Período ----------------------------------------------------------------


def test_periodo_acha_obra_de_varios_dias_por_um_dia_do_meio(
    cliente, token, sessao
) -> None:
    """O erro clássico seria filtrar por data de início e perder esta obra."""
    _criar(
        sessao,
        "Obra longa",
        start_date=date(2026, 11, 16),
        end_date=date(2026, 11, 27),
    )

    achados = _titulos(cliente, token, "?de=2026-11-20&ate=2026-11-20")

    assert achados == ["Obra longa"]


def test_periodo_exclui_quem_esta_fora(cliente, token, sessao) -> None:
    _criar(sessao, "Antes", start_date=date(2026, 11, 1), end_date=date(2026, 11, 5))
    _criar(sessao, "Depois", start_date=date(2026, 12, 1), end_date=date(2026, 12, 5))
    _criar(sessao, "Dentro", start_date=date(2026, 11, 20), end_date=date(2026, 11, 21))

    assert _titulos(cliente, token, "?de=2026-11-10&ate=2026-11-25") == ["Dentro"]


def test_periodo_aberto_de_um_lado_so(cliente, token, sessao) -> None:
    _criar(sessao, "Antiga", start_date=date(2026, 1, 10))
    _criar(sessao, "Futura", start_date=date(2026, 12, 10))

    assert _titulos(cliente, token, "?de=2026-06-01") == ["Futura"]
    assert _titulos(cliente, token, "?ate=2026-06-01") == ["Antiga"]


def test_card_sem_data_fica_fora_do_filtro_de_periodo(cliente, token, sessao) -> None:
    """Uma obra sem agendamento não acontece em dia nenhum."""
    _criar(sessao, "Sem data")
    _criar(sessao, "Com data", start_date=date(2026, 11, 20))

    assert _titulos(cliente, token, "?de=2026-11-01&ate=2026-11-30") == ["Com data"]


def test_data_invalida_no_filtro_responde_400(cliente, token) -> None:
    resposta = cliente.get("/api/kanban?de=20/11/2026", headers=_auth(token))
    assert resposta.status_code == 400


# --- Opções dos selects -----------------------------------------------------


def test_filtros_devolve_so_o_que_existe_no_banco(cliente, token, sessao) -> None:
    _criar(sessao, "Uma", installer="Alan", assignee="OTIS", category="Residencial")
    _criar(sessao, "Outra", installer="Alan", assignee="VITALTEC")

    dados = cliente.get("/api/filtros", headers=_auth(token)).json()

    assert dados["instaladores"] == ["Alan"]
    assert dados["empresas"] == ["OTIS", "VITALTEC"]
    assert dados["categorias"] == ["Residencial"]
    # Nenhum card tem torre: a lista vem vazia e a tela esconde o select.
    assert dados["torres"] == []


def test_filtros_ignora_card_excluido(cliente, token, sessao) -> None:
    ticket = _criar(sessao, "Excluída", installer="Fantasma")
    ticket_service.excluir_ticket(sessao, ticket.id)

    dados = cliente.get("/api/filtros", headers=_auth(token)).json()

    assert dados["instaladores"] == []
