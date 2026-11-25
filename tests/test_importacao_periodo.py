"""Importação de instalador, torre e período do serviço.

Os formatos vêm do relatório real "Status Obras": o instalador é texto, e as
datas de instalação chegam com hora ("08/05/2025 12:11").
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import inspect

from app.core.exceptions import DadosInvalidos
from app.importacao import normalizacao
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar
from app.services import importacao_service, ticket_service


def _tabela(cabecalhos, linhas) -> TabelaPlanilha:
    return TabelaPlanilha(cabecalhos=cabecalhos, linhas=linhas)


# --- Migração ---------------------------------------------------------------


def test_colunas_novas_existem_no_banco(fabrica_sessao) -> None:
    """A migração roda na abertura; sem ela nada mais aqui funcionaria."""
    with fabrica_sessao() as sessao:
        colunas = {c["name"] for c in inspect(sessao.bind).get_columns("tickets")}

    assert {"installer", "tower", "start_date", "end_date"} <= colunas


# --- Data com hora ----------------------------------------------------------


def test_data_com_hora_e_aceita_e_perde_a_hora() -> None:
    """O relatório traz "08/05/2025 12:11"; antes isso derrubava a linha."""
    assert normalizacao.data("08/05/2025 12:11") == date(2025, 5, 8)
    assert normalizacao.data("22/04/2025 08:30:15") == date(2025, 4, 22)
    assert normalizacao.data("2026-11-16 09:00") == date(2026, 11, 16)


def test_data_sem_hora_continua_valendo() -> None:
    assert normalizacao.data("20/04/2025") == date(2025, 4, 20)
    assert normalizacao.data("2026-11-16") == date(2026, 11, 16)


def test_texto_que_nao_e_data_continua_recusado() -> None:
    with pytest.raises(DadosInvalidos):
        normalizacao.data("quinta que vem")


# --- Regra do período -------------------------------------------------------


def test_uma_data_so_vira_servico_de_um_dia() -> None:
    criar = TicketCriar(title="X", start_date=date(2026, 11, 16))
    assert criar.end_date == date(2026, 11, 16)

    criar = TicketCriar(title="X", end_date=date(2026, 11, 16))
    assert criar.start_date == date(2026, 11, 16)


def test_fim_antes_do_inicio_e_recusado() -> None:
    with pytest.raises(ValueError):
        TicketCriar(
            title="X", start_date=date(2026, 11, 20), end_date=date(2026, 11, 10)
        )


def test_sem_data_nenhuma_os_dois_ficam_vazios() -> None:
    criar = TicketCriar(title="X")
    assert criar.start_date is None and criar.end_date is None


# --- Importação -------------------------------------------------------------


MAPA = MapeamentoColunas(
    title="Ponto",
    installer="Instalador",
    tower="Torre",
    start_date="Inicio",
    end_date="Fim",
)


def test_importa_instalador_torre_e_periodo(sessao) -> None:
    tabela = _tabela(
        ["Ponto", "Instalador", "Torre", "Inicio", "Fim"],
        [["Ibéria", "Alan de Jesus", "Torre Barcelona", "16/11/2026 09:00", "27/11/2026 17:00"]],
    )

    importacao_service.executar(
        sessao, nome_arquivo="obras.xlsx", tabela=tabela, mapa=MAPA
    )

    ticket = ticket_service.listar_tickets(sessao)[0]
    assert ticket.installer == "Alan de Jesus"
    assert ticket.tower == "Torre Barcelona"
    assert ticket.start_date == date(2026, 11, 16)
    assert ticket.end_date == date(2026, 11, 27)


def test_planilha_com_uma_coluna_de_data_grava_os_dois_extremos(sessao) -> None:
    tabela = _tabela(["Ponto", "Inicio"], [["Walk Brigadeiro", "08/05/2025 12:11"]])
    mapa = MapeamentoColunas(title="Ponto", start_date="Inicio")

    importacao_service.executar(sessao, nome_arquivo="a.csv", tabela=tabela, mapa=mapa)

    ticket = ticket_service.listar_tickets(sessao)[0]
    assert ticket.start_date == ticket.end_date == date(2025, 5, 8)


def test_planilha_sem_as_colunas_novas_continua_importando(sessao) -> None:
    tabela = _tabela(["Ponto"], [["Sem nada disso"]])

    importacao = importacao_service.executar(
        sessao,
        nome_arquivo="a.csv",
        tabela=tabela,
        mapa=MapeamentoColunas(title="Ponto"),
    )

    assert importacao.records_count == 1
    ticket = ticket_service.listar_tickets(sessao)[0]
    assert ticket.installer is None and ticket.start_date is None


def test_data_suja_recusa_a_linha_com_motivo(sessao) -> None:
    tabela = _tabela(
        ["Ponto", "Inicio"], [["Boa", "16/11/2026"], ["Ruim", "sem data definida"]]
    )
    mapa = MapeamentoColunas(title="Ponto", start_date="Inicio")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert [t.title for t in previa.validos] == ["Boa"]
    assert len(previa.rejeitados) == 1
    assert "sem data definida" in previa.rejeitados[0].motivo


def test_fim_antes_do_inicio_recusa_a_linha(sessao) -> None:
    tabela = _tabela(
        ["Ponto", "Inicio", "Fim"], [["Invertida", "20/11/2026", "10/11/2026"]]
    )
    mapa = MapeamentoColunas(title="Ponto", start_date="Inicio", end_date="Fim")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos == []
    assert len(previa.rejeitados) == 1


# --- Preset do relatório real -----------------------------------------------


def test_preset_status_obras_mapeia_instalador_e_datas() -> None:
    from app.importacao import presets

    cabecalhos = [
        "Nº Obra",
        "Ponto",
        "Estado",
        "Manutenção dos Elevadores",
        "Prazo em Dias",
        "Status",
        "Início Instalação",
        "Fim Instalação",
        "Instalador",
    ]

    reconhecido = presets.detectar(cabecalhos)

    assert reconhecido is not None
    _, mapa = reconhecido
    assert mapa.installer == "Instalador"
    assert mapa.start_date == "Início Instalação"
    assert mapa.end_date == "Fim Instalação"
    assert mapa.status == "Status"
