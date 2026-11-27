"""A coluna de "instalação marcada" e o card que anda para ela sozinho.

A regra: uma coluna do quadro pode carregar a marca de instalação marcada.
Card que ganha data de instalação (`start_date`, o que a agenda lê) anda para
ela — e só para a frente. Os testes defendem principalmente o que NÃO pode
acontecer: puxar de volta um card concluído, concluir uma obra que ainda nem
foi instalada, mover card por causa de uma edição que não mexeu na data.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.api import seguranca
from app.core.exceptions import OperacaoNaoPermitida
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import importacao_service, kanban_service, ticket_service

DIA = date(2026, 12, 3)


def _coluna(sessao, nome):
    return next(c for c in kanban_service.listar_colunas(sessao) if c.name == nome)


def _marcar(sessao, nome="A fazer"):
    """Marca a coluna e devolve ela. Padrão: "A fazer", a segunda do quadro."""
    coluna = kanban_service.marcar_instalacao(sessao, _coluna(sessao, nome).id, True)
    sessao.commit()
    return coluna


def _nome_da_coluna(sessao, ticket) -> str:
    sessao.refresh(ticket)
    return kanban_service.obter_coluna(sessao, ticket.status_id).name


# --- A marca ------------------------------------------------------------------


def test_sem_coluna_marcada_nada_anda(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra", start_date=DIA))

    assert _nome_da_coluna(sessao, ticket) == "Backlog"


def test_so_uma_coluna_carrega_a_marca(sessao) -> None:
    _marcar(sessao, "A fazer")
    _marcar(sessao, "Em andamento")

    marcadas = [c.name for c in kanban_service.listar_colunas(sessao) if c.marca_instalacao]
    assert marcadas == ["Em andamento"]


def test_a_ultima_coluna_nao_pode_ser_a_de_instalacao(sessao) -> None:
    """Ela conclui os cards: mandar para lá toda obra com data a concluiria."""
    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.marcar_instalacao(sessao, kanban_service.coluna_final(sessao).id, True)


def test_renomear_a_coluna_nao_desliga_a_regra(sessao) -> None:
    coluna = _marcar(sessao)
    kanban_service.renomear_coluna(sessao, coluna.id, "Instalação marcada")

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra", start_date=DIA))

    assert _nome_da_coluna(sessao, ticket) == "Instalação marcada"


# --- Card que ganha data -------------------------------------------------------


def test_card_criado_com_data_nasce_na_coluna_marcada(sessao) -> None:
    _marcar(sessao)

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra", start_date=DIA))

    assert _nome_da_coluna(sessao, ticket) == "A fazer"


def test_card_sem_data_fica_onde_nasceu(sessao) -> None:
    _marcar(sessao)

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))

    assert _nome_da_coluna(sessao, ticket) == "Backlog"


def test_editar_a_data_leva_o_card(sessao) -> None:
    _marcar(sessao)
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))

    ticket_service.editar_ticket(sessao, ticket.id, TicketEditar(start_date=DIA))

    assert _nome_da_coluna(sessao, ticket) == "A fazer"
    assert ticket.historico[-1].action == ticket_service.ACAO_MOVIDO


def test_card_mais_adiantado_nao_volta(sessao) -> None:
    """Em andamento já passou da instalação marcada: fica onde está."""
    _marcar(sessao)
    adiante = _coluna(sessao, "Em andamento")
    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Obra", status_id=adiante.id)
    )

    ticket_service.editar_ticket(sessao, ticket.id, TicketEditar(start_date=DIA))

    assert _nome_da_coluna(sessao, ticket) == "Em andamento"


def test_card_concluido_nao_perde_a_conclusao(sessao) -> None:
    _marcar(sessao)
    final = kanban_service.coluna_final(sessao)
    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Obra", status_id=final.id)
    )
    assert ticket.completed_at is not None

    ticket_service.editar_ticket(sessao, ticket.id, TicketEditar(start_date=DIA))

    assert _nome_da_coluna(sessao, ticket) == "Concluído"
    assert ticket.completed_at is not None


def test_editar_outro_campo_nao_desfaz_o_arrasto(sessao) -> None:
    """O usuário arrastou o card com data de volta ao Backlog. Corrigir o
    título não pode puxá-lo de novo — a regra só roda quando a data muda."""
    _marcar(sessao)
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra", start_date=DIA))
    ticket_service.mover_ticket(
        sessao, ticket.id, coluna_id=kanban_service.primeira_coluna(sessao).id
    )

    ticket_service.editar_ticket(sessao, ticket.id, TicketEditar(title="Obra Recife"))

    assert _nome_da_coluna(sessao, ticket) == "Backlog"


def test_coluna_marcada_arrastada_para_o_fim_nao_conclui_ninguem(sessao) -> None:
    coluna = _marcar(sessao)
    kanban_service.mover_coluna(sessao, coluna.id, len(kanban_service.listar_colunas(sessao)) - 1)
    assert kanban_service.coluna_final(sessao).id == coluna.id

    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra", start_date=DIA))

    assert ticket.completed_at is None
    assert _nome_da_coluna(sessao, ticket) == "Backlog"


# --- Os que já tinham data ------------------------------------------------------


def test_ligar_a_marca_leva_os_que_ja_tinham_data(sessao) -> None:
    com_data = ticket_service.criar_ticket(sessao, TicketCriar(title="A", start_date=DIA))
    sem_data = ticket_service.criar_ticket(sessao, TicketCriar(title="B"))

    _marcar(sessao)
    movidos = ticket_service.encaminhar_todos(sessao)
    sessao.commit()

    assert movidos == 1
    assert _nome_da_coluna(sessao, com_data) == "A fazer"
    assert _nome_da_coluna(sessao, sem_data) == "Backlog"


def test_ler_a_data_do_titulo_tambem_leva(sessao) -> None:
    _marcar(sessao)
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra Recife 03/12/2026"))

    ticket_service.preencher_datas_do_titulo(sessao)

    assert _nome_da_coluna(sessao, ticket) == "A fazer"


def test_importacao_com_data_entra_na_coluna_marcada(sessao) -> None:
    _marcar(sessao)
    tabela = TabelaPlanilha(
        cabecalhos=["Ponto", "Instalação"],
        linhas=[["Ibéria", "03/12/2026"], ["Walk", ""]],
    )

    importacao_service.executar(
        sessao,
        nome_arquivo="obras.xlsx",
        tabela=tabela,
        mapa=MapeamentoColunas(title="Ponto", start_date="Instalação"),
    )

    por_titulo = {t.title: t for t in ticket_service.listar_tickets(sessao)}
    assert _nome_da_coluna(sessao, por_titulo["Ibéria"]) == "A fazer"
    assert _nome_da_coluna(sessao, por_titulo["Walk"]) == "Backlog"


# --- Rota -------------------------------------------------------------------------


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def test_rota_marca_e_diz_quantos_andaram(cliente, token, sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="A", start_date=DIA))
    coluna = _coluna(sessao, "A fazer")

    resposta = cliente.post(
        f"/api/colunas/{coluna.id}/instalacao", json={"ativa": True}, headers=_auth(token)
    )

    assert resposta.status_code == 200
    assert resposta.json() == {"id": coluna.id, "instalacao": True, "movidos": 1}
    quadro = cliente.get("/api/kanban", headers=_auth(token)).json()["colunas"]
    assert [c["name"] for c in quadro if c["instalacao"]] == ["A fazer"]


def test_rota_recusa_a_ultima_coluna(cliente, token, sessao) -> None:
    final = kanban_service.coluna_final(sessao)

    resposta = cliente.post(
        f"/api/colunas/{final.id}/instalacao", json={"ativa": True}, headers=_auth(token)
    )

    assert resposta.status_code == 409


def test_rota_exige_token(cliente) -> None:
    assert cliente.post("/api/colunas/1/instalacao", json={"ativa": True}).status_code == 401
