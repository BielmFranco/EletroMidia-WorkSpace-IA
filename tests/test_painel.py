"""O painel de abertura: visão, fluxo e resumo do dia.

Tudo com `hoje` e fuso fixos — a conta de "dia" é a parte que erra calada
(um card das 22h em Recife é do dia seguinte em UTC).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.api import seguranca
from app.core.exceptions import DadosInvalidos
from app.database.models import Prioridade
from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import kanban_service, painel_service, ticket_service

UTC = timezone.utc
RECIFE = timezone(timedelta(hours=-3))
HOJE = date(2026, 12, 3)  # quinta-feira


def _card(sessao, titulo, *, criado: datetime, **campos):
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title=titulo, **campos))
    ticket.created_at = criado
    sessao.commit()
    return ticket


def _concluir(sessao, ticket, quando: datetime):
    final = kanban_service.coluna_final(sessao)
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=final.id)
    ticket.completed_at = quando
    sessao.commit()


def _as(dia: date, hora: int = 12) -> datetime:
    return datetime(dia.year, dia.month, dia.day, hora, 0, 0)


# --- Visão -------------------------------------------------------------------------


def test_banco_vazio_da_zeros_e_nenhum_alerta(sessao) -> None:
    v = painel_service.visao(sessao, hoje=HOJE, fuso=UTC)

    assert v["total"] == 0 and v["abertas"] == 0
    assert v["alertas"] == []


def test_abertas_concluidas_e_criticas(sessao) -> None:
    a = _card(sessao, "A", criado=_as(HOJE), priority=Prioridade.CRITICA)
    _card(sessao, "B", criado=_as(HOJE))
    _concluir(sessao, a, _as(HOJE))

    v = painel_service.visao(sessao, hoje=HOJE, fuso=UTC)

    assert (v["total"], v["abertas"], v["concluidas"]) == (2, 1, 1)
    # Crítica concluída não é crítica em aberto.
    assert v["criticas_abertas"] == 0


def test_criadas_em_7_dias_contra_os_7_anteriores(sessao) -> None:
    _card(sessao, "hoje", criado=_as(HOJE))
    _card(sessao, "ha 6 dias", criado=_as(HOJE - timedelta(days=6)))
    _card(sessao, "ha 7 dias", criado=_as(HOJE - timedelta(days=7)))

    v = painel_service.visao(sessao, hoje=HOJE, fuso=UTC)

    assert (v["criadas_7d"], v["criadas_7d_antes"]) == (2, 1)


def test_dia_e_o_do_relogio_local_nao_o_utc(sessao) -> None:
    """Criado às 01h UTC de hoje = 22h de ONTEM em Recife."""
    _card(sessao, "noite", criado=datetime(2026, 12, 3, 1, 0, 0))

    v = painel_service.visao(sessao, hoje=HOJE, fuso=RECIFE)
    d = painel_service.dia(sessao, date(2026, 12, 2), fuso=RECIFE)

    assert d["criadas"] == 1
    assert v["criadas_7d"] == 1


def test_instalacoes_da_semana_por_intersecao(sessao) -> None:
    segunda = HOJE - timedelta(days=HOJE.weekday())
    _card(sessao, "dentro", criado=_as(HOJE), start_date=HOJE)
    _card(sessao, "comeca antes, termina dentro", criado=_as(HOJE),
          start_date=segunda - timedelta(days=3), end_date=segunda)
    _card(sessao, "semana que vem", criado=_as(HOJE), start_date=segunda + timedelta(days=7))

    v = painel_service.visao(sessao, hoje=HOJE, fuso=UTC)

    assert v["instalacoes_semana"] == 2
    assert (v["com_data"], v["sem_data"]) == (3, 0)


def test_alertas_saem_dos_dados(sessao) -> None:
    _card(sessao, "vencida", criado=_as(HOJE), due_date=HOJE - timedelta(days=1))
    _card(sessao, "critica sem instalador", criado=_as(HOJE), priority=Prioridade.CRITICA)
    _card(sessao, "com data", criado=_as(HOJE), start_date=HOJE, installer="Carlos")

    textos = [a["texto"] for a in painel_service.visao(sessao, hoje=HOJE, fuso=UTC)["alertas"]]

    assert any("prazo de contrato vencido" in t for t in textos)
    assert any("crítica(s) sem instalador" in t for t in textos)
    assert any("2 de 3 obra(s) sem data" in t for t in textos)


def test_lixeira_fica_fora(sessao) -> None:
    t = _card(sessao, "excluido", criado=_as(HOJE))
    ticket_service.excluir_ticket(sessao, t.id)

    assert painel_service.visao(sessao, hoje=HOJE, fuso=UTC)["total"] == 0


# --- Resumo do dia ----------------------------------------------------------------------


def test_resumo_do_dia_fecha_a_conta(sessao) -> None:
    ontem = HOJE - timedelta(days=1)
    velho = _card(sessao, "velho", criado=_as(ontem))
    _card(sessao, "novo", criado=_as(HOJE))
    _concluir(sessao, velho, _as(HOJE))

    d = painel_service.dia(sessao, HOJE, fuso=UTC)

    assert d["abertas_inicio"] == 1
    assert (d["criadas"], d["concluidas"]) == (1, 1)
    # Início + criadas − concluídas = fim.
    assert d["abertas_fim"] == d["abertas_inicio"] + d["criadas"] - d["concluidas"] == 1


def test_historico_do_dia_em_portugues(sessao) -> None:
    t = _card(sessao, "Residencial Horizonte", criado=_as(HOJE))
    ticket_service.editar_ticket(sessao, t.id, TicketEditar(start_date=date(2026, 12, 12)))
    hoje_real = datetime.now(UTC).date()

    d = painel_service.dia(sessao, hoje_real, fuso=UTC)

    detalhes = [e["detalhe"] for e in d["eventos"] if e["titulo"] == "Residencial Horizonte"]
    assert "Data de instalação: — → 12/12/2026" in detalhes


def test_instalacoes_do_dia(sessao) -> None:
    _card(sessao, "obra de 3 dias", criado=_as(HOJE), start_date=HOJE - timedelta(days=1),
          end_date=HOJE + timedelta(days=1), installer="KM")
    _card(sessao, "outro dia", criado=_as(HOJE), start_date=HOJE + timedelta(days=5))

    d = painel_service.dia(sessao, HOJE, fuso=UTC)

    assert [i["title"] for i in d["instalacoes"]] == ["obra de 3 dias"]


# --- Rotas ---------------------------------------------------------------------------------


def _auth(token):
    return {seguranca.CABECALHO: token}


def test_rotas_respondem_e_exigem_token(cliente, token) -> None:
    assert cliente.get("/api/painel").status_code == 401
    assert cliente.get("/api/painel", headers=_auth(token)).status_code == 200
    assert cliente.get("/api/painel/dia?data=2026-12-03", headers=_auth(token)).status_code == 200
    assert cliente.get("/api/painel/dia?data=03/12", headers=_auth(token)).status_code == 400


def test_alerta_limite_7_dias_e_preset_limite_contrato(sessao) -> None:
    from app.importacao import presets

    detectado = presets.detectar(
        ["Nº Obra", "Ponto", "Estado", "Manutenção dos Elevadores", "Limite Contrato"]
    )
    assert detectado is not None
    assert detectado[1].due_date == "Limite Contrato"

    _card(sessao, "Vence em 5 dias", criado=_as(HOJE), due_date=HOJE + timedelta(days=5))
    _card(sessao, "Vence em 20 dias", criado=_as(HOJE), due_date=HOJE + timedelta(days=20))

    v = painel_service.visao(sessao, hoje=HOJE, fuso=UTC)
    assert v["prazo_7_dias"] == 1
    assert any(
        "1 obra(s) com data limite nos próximos 7 dias." in a["texto"] for a in v["alertas"]
    )
