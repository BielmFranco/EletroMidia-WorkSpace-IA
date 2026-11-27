"""Cadastro de instaladores e o caminho card → agenda.

Os instaladores da operação são poucos e fixos. Até aqui o nome era texto
livre no card, e a lista de escolha saía só do que já estava digitado — com
banco sem instalador, não havia o que escolher. Estes testes defendem o
cadastro e o que ele precisa garantir: o card escolhe dele, a agenda mostra
a linha de cada um, e salvar um card com data põe a obra na agenda.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.api import seguranca
from app.core.exceptions import DadosInvalidos, OperacaoNaoPermitida
from app.schemas.ticket import TicketCriar
from app.services import agenda_service, instalador_service, ticket_service

SEGUNDA = date(2026, 11, 30)
QUINTA = date(2026, 12, 3)


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


# --- Cadastro -------------------------------------------------------------------


def test_cadastra_e_lista_em_ordem_alfabetica(sessao) -> None:
    instalador_service.criar(sessao, "JF Serviços")
    instalador_service.criar(sessao, "Gleidson")

    assert instalador_service.nomes(sessao) == ["Gleidson", "JF Serviços"]


def test_nome_repetido_com_outra_caixa_e_recusado(sessao) -> None:
    """Duas linhas na agenda para a mesma pessoa dividiriam as obras dela."""
    instalador_service.criar(sessao, "Gleidson")

    with pytest.raises(OperacaoNaoPermitida):
        instalador_service.criar(sessao, "  gleidson ")


def test_nome_vazio_e_recusado_e_espaco_repetido_some(sessao) -> None:
    with pytest.raises(DadosInvalidos):
        instalador_service.criar(sessao, "   ")

    assert instalador_service.criar(sessao, " JF   Serviços ").name == "JF Serviços"


def test_remover_do_cadastro_nao_mexe_no_card(sessao) -> None:
    instalador = instalador_service.criar(sessao, "Gleidson")
    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Obra", installer="Gleidson", start_date=QUINTA)
    )

    nos_cards = instalador_service.remover(sessao, instalador.id)

    assert nos_cards == 1
    sessao.refresh(ticket)
    assert ticket.installer == "Gleidson"


def test_opcoes_juntam_cadastro_e_nomes_que_so_existem_nos_cards(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")

    assert instalador_service.opcoes(sessao, ["Alan de Jesus", "gleidson"]) == [
        "Gleidson",
        "Alan de Jesus",
    ]


# --- Agenda ------------------------------------------------------------------------


def test_cadastrado_tem_linha_na_semana_mesmo_sem_obra(sessao) -> None:
    instalador_service.criar(sessao, "JF Serviços")

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    linha = next(l for l in dados["linhas"] if l["nome"] == "JF Serviços")
    assert linha["obras"] == 0
    assert all(not c["obras"] for c in linha["celulas"])
    # Linha vazia não é gente em campo.
    assert dados["resumo"]["pessoas"] == 0


def test_filtrar_um_instalador_nao_traz_a_linha_do_outro(sessao) -> None:
    instalador_service.criar(sessao, "JF Serviços")
    instalador_service.criar(sessao, "Gleidson")

    dados = agenda_service.semana(sessao, de=SEGUNDA, instalador="Gleidson")

    assert [l["nome"] for l in dados["linhas"]] == ["Gleidson"]


def test_agrupar_por_empresa_nao_mistura_instalador(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")

    dados = agenda_service.semana(sessao, de=SEGUNDA, agrupar="empresa")

    assert dados["linhas"] == []


def test_lista_de_instaladores_da_agenda_traz_os_cadastrados(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")
    ticket_service.criar_ticket(
        sessao, TicketCriar(title="Obra", installer="Gleidson", start_date=QUINTA)
    )

    assert agenda_service.instaladores(sessao) == [{"nome": "Gleidson", "obras": 1}]


# --- Rotas ----------------------------------------------------------------------------


def test_rotas_cadastram_listam_e_removem(cliente, token) -> None:
    criado = cliente.post("/api/instaladores", json={"nome": "Gleidson"}, headers=_auth(token))
    assert criado.status_code == 201

    repetido = cliente.post("/api/instaladores", json={"nome": "GLEIDSON"}, headers=_auth(token))
    assert repetido.status_code == 409

    lista = cliente.get("/api/instaladores", headers=_auth(token)).json()["itens"]
    assert [i["nome"] for i in lista] == ["Gleidson"]

    removido = cliente.delete(f"/api/instaladores/{criado.json()['id']}", headers=_auth(token))
    assert removido.status_code == 200
    assert cliente.get("/api/instaladores", headers=_auth(token)).json()["itens"] == []


def test_filtros_do_quadro_oferecem_o_cadastrado_antes_de_qualquer_card(cliente, token) -> None:
    cliente.post("/api/instaladores", json={"nome": "JF Serviços"}, headers=_auth(token))

    filtros = cliente.get("/api/filtros", headers=_auth(token)).json()

    assert filtros["instaladores"] == ["JF Serviços"]


def test_rotas_exigem_token(cliente) -> None:
    assert cliente.get("/api/instaladores").status_code == 401
    assert cliente.post("/api/instaladores", json={"nome": "X"}).status_code == 401


# --- Card salvo no quadro aparece na agenda -------------------------------------------


def test_card_salvo_com_data_e_instalador_aparece_na_agenda(cliente, token) -> None:
    """O caminho inteiro, pela API, como a tela faz: criar o card no quadro e
    abrir a semana dele na agenda."""
    cliente.post("/api/instaladores", json={"nome": "Gleidson"}, headers=_auth(token))
    criado = cliente.post(
        "/api/tickets",
        json={
            "title": "Residencial Pontes",
            "installer": "Gleidson",
            "start_date": QUINTA.isoformat(),
            "end_date": QUINTA.isoformat(),
        },
        headers=_auth(token),
    )
    assert criado.status_code == 201

    semana = cliente.get(
        "/api/agenda/semana", params={"de": SEGUNDA.isoformat()}, headers=_auth(token)
    ).json()

    linha = next(l for l in semana["linhas"] if l["nome"] == "Gleidson")
    quinta = next(c for c in linha["celulas"] if c["data"] == QUINTA.isoformat())
    assert [o["title"] for o in quinta["obras"]] == ["Residencial Pontes"]


# --- Dias disponíveis -------------------------------------------------------------


def test_dia_com_obra_tira_o_instalador_dos_disponiveis(sessao) -> None:
    """Quinta com obra do Gleidson: na quinta só o JF aparece disponível."""
    instalador_service.criar(sessao, "Gleidson")
    instalador_service.criar(sessao, "JF Serviços")
    ticket_service.criar_ticket(
        sessao, TicketCriar(title="Obra", installer="Gleidson", start_date=QUINTA)
    )

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    por_dia = {d["data"]: d["disponiveis"] for d in dados["dias"]}
    assert por_dia[QUINTA.isoformat()] == ["JF Serviços"]
    assert por_dia[SEGUNDA.isoformat()] == ["Gleidson", "JF Serviços"]


def test_obra_de_varios_dias_ocupa_todos_eles(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")
    ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Obra longa", installer="Gleidson",
            start_date=SEGUNDA, end_date=QUINTA,
        ),
    )

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    ocupados = [d["data"] for d in dados["dias"] if "Gleidson" not in d["disponiveis"]]
    assert ocupados == [
        "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
    ]


def test_conta_de_dias_disponiveis_ignora_fim_de_semana(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")
    ticket_service.criar_ticket(
        sessao, TicketCriar(title="Obra", installer="Gleidson", start_date=QUINTA)
    )

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    linha = next(l for l in dados["linhas"] if l["nome"] == "Gleidson")
    # Segunda a sexta são 5 dias úteis; a quinta tem obra.
    assert linha["dias_disponiveis"] == 4


def test_linha_sem_instalador_nao_tem_disponibilidade(sessao) -> None:
    """A linha "Sem instalador" junta obras sem dono; não é uma pessoa."""
    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra", start_date=QUINTA))

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    sem = next(l for l in dados["linhas"] if l["sem_responsavel"])
    assert sem["dias_disponiveis"] is None


def test_agrupar_por_empresa_nao_lista_disponiveis(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")

    dados = agenda_service.semana(sessao, de=SEGUNDA, agrupar="empresa")

    assert all(d["disponiveis"] == [] for d in dados["dias"])


def test_filtro_de_instalador_restringe_os_disponiveis(sessao) -> None:
    instalador_service.criar(sessao, "Gleidson")
    instalador_service.criar(sessao, "JF Serviços")

    dados = agenda_service.semana(sessao, de=SEGUNDA, instalador="JF Serviços")

    assert all(d["disponiveis"] == ["JF Serviços"] for d in dados["dias"])
