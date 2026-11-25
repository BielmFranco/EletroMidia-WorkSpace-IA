"""Agenda do instalador: em que dias existe obra registrada.

O caso que mais importa aqui é a obra de vários dias. Agrupar pela data de
início mostraria o instalador parado em dias nos quais ele está dentro da obra,
e o erro passa despercebido porque a resposta parece plausível.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.api import seguranca
from app.core.exceptions import DadosInvalidos
from app.schemas.ticket import TicketCriar
from app.services import agenda_service, ticket_service


def _obra(sessao, titulo, instalador, inicio=None, fim=None, **extra):
    return ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title=titulo,
            installer=instalador,
            start_date=inicio,
            end_date=fim,
            **extra,
        ),
    )


def _dias_com_obra(resultado) -> list[str]:
    return [d["data"] for d in resultado["dias"] if d["obras"]]


# --- Expansão por período ---------------------------------------------------


def test_obra_de_varios_dias_ocupa_todos_os_dias(sessao) -> None:
    _obra(sessao, "Ibéria", "Alan", date(2026, 11, 16), date(2026, 11, 20))

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 14), ate=date(2026, 11, 22)
    )

    assert _dias_com_obra(resultado) == [
        "2026-11-16",
        "2026-11-17",
        "2026-11-18",
        "2026-11-19",
        "2026-11-20",
    ]
    assert resultado["dias_com_obra"] == 5
    assert resultado["obras_no_periodo"] == 1


def test_obra_de_um_dia_ocupa_so_aquele_dia(sessao) -> None:
    _obra(sessao, "Walk Brigadeiro", "Alan", date(2026, 11, 18))

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 17), ate=date(2026, 11, 19)
    )

    assert _dias_com_obra(resultado) == ["2026-11-18"]


def test_obra_que_atravessa_o_fim_do_periodo_aparece(sessao) -> None:
    """A obra começa antes e termina depois: todos os dias do meio contam."""
    _obra(sessao, "Longa", "Alan", date(2026, 11, 1), date(2026, 12, 31))

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 20), ate=date(2026, 11, 22)
    )

    assert len(_dias_com_obra(resultado)) == 3


def test_dia_sem_obra_vem_vazio_e_marcado(sessao) -> None:
    _obra(sessao, "Só na segunda", "Alan", date(2026, 11, 16))

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 14), ate=date(2026, 11, 16)
    )

    por_data = {d["data"]: d for d in resultado["dias"]}
    assert por_data["2026-11-15"]["obras"] == []
    # 14/11/2026 é sábado e 15 é domingo.
    assert por_data["2026-11-14"]["fim_de_semana"] is True
    assert por_data["2026-11-16"]["fim_de_semana"] is False


def test_agenda_so_traz_o_instalador_pedido(sessao) -> None:
    _obra(sessao, "Do Alan", "Alan", date(2026, 11, 16))
    _obra(sessao, "Do Jose", "Jose", date(2026, 11, 16))

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 16), ate=date(2026, 11, 16)
    )

    titulos = [o["title"] for d in resultado["dias"] for o in d["obras"]]
    assert titulos == ["Do Alan"]


def test_card_excluido_sai_da_agenda(sessao) -> None:
    obra = _obra(sessao, "Cancelada", "Alan", date(2026, 11, 16))
    ticket_service.excluir_ticket(sessao, obra.id)

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 16), ate=date(2026, 11, 16)
    )

    assert resultado["obras_no_periodo"] == 0


# --- Obras sem data ---------------------------------------------------------


def test_obra_sem_data_e_contada_a_parte(sessao) -> None:
    """Ela não cai em dia nenhum; sem o aviso a agenda parece mais vazia."""
    _obra(sessao, "Sem agendamento", "Alan")
    _obra(sessao, "Agendada", "Alan", date(2026, 11, 16))

    resultado = agenda_service.agenda(
        sessao, instalador="Alan", de=date(2026, 11, 16), ate=date(2026, 11, 16)
    )

    assert resultado["sem_data"] == 1
    assert resultado["obras_no_periodo"] == 1


# --- Período ----------------------------------------------------------------


def test_periodo_padrao_comeca_hoje(sessao) -> None:
    resultado = agenda_service.agenda(sessao, instalador="Alan")

    assert resultado["de"] == date.today().isoformat()
    assert len(resultado["dias"]) == agenda_service.JANELA_PADRAO


def test_fim_antes_do_inicio_e_recusado(sessao) -> None:
    with pytest.raises(DadosInvalidos):
        agenda_service.agenda(
            sessao, instalador="Alan", de=date(2026, 11, 20), ate=date(2026, 11, 10)
        )


def test_periodo_longo_demais_e_recusado(sessao) -> None:
    inicio = date(2026, 1, 1)
    with pytest.raises(DadosInvalidos):
        agenda_service.agenda(
            sessao,
            instalador="Alan",
            de=inicio,
            ate=inicio + timedelta(days=agenda_service.MAX_DIAS),
        )


def test_instalador_vazio_e_recusado(sessao) -> None:
    with pytest.raises(DadosInvalidos):
        agenda_service.agenda(sessao, instalador="   ")


# --- Lista de instaladores --------------------------------------------------


def test_instaladores_sai_do_banco_ordenado_por_volume(sessao) -> None:
    for i in range(3):
        _obra(sessao, f"Alan {i}", "Alan", date(2026, 11, 16))
    _obra(sessao, "Jose 1", "Jose", date(2026, 11, 16))
    _obra(sessao, "Sem instalador", None, date(2026, 11, 16))

    itens = agenda_service.instaladores(sessao)

    assert itens == [{"nome": "Alan", "obras": 3}, {"nome": "Jose", "obras": 1}]


# --- Rotas ------------------------------------------------------------------


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def test_rota_agenda_exige_token(cliente) -> None:
    assert cliente.get("/api/agenda?instalador=Alan").status_code == 401


def test_rota_agenda_responde_com_os_dias(cliente, token) -> None:
    cliente.post(
        "/api/tickets",
        json={
            "title": "Ibéria",
            "installer": "Alan",
            "start_date": "2026-11-16",
            "end_date": "2026-11-18",
        },
        headers=_auth(token),
    )

    resposta = cliente.get(
        "/api/agenda?instalador=Alan&de=2026-11-16&ate=2026-11-18",
        headers=_auth(token),
    )

    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["dias_com_obra"] == 3
    assert len(dados["dias"]) == 3


def test_rota_agenda_recusa_data_invalida(cliente, token) -> None:
    resposta = cliente.get(
        "/api/agenda?instalador=Alan&de=16/11/2026", headers=_auth(token)
    )
    assert resposta.status_code == 400


def test_rota_instaladores_lista_quem_tem_obra(cliente, token) -> None:
    cliente.post(
        "/api/tickets",
        json={"title": "Obra", "installer": "Alan"},
        headers=_auth(token),
    )

    dados = cliente.get("/api/agenda/instaladores", headers=_auth(token)).json()

    assert dados["itens"] == [{"nome": "Alan", "obras": 1}]
