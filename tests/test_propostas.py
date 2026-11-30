"""Mover card pelo Consultor: o modelo prepara, só o clique executa.

O que precisa ficar de pé: preparar não mexe no quadro; aprovar confere de
novo no backend (pendente, prazo, coluna de origem) antes de mover; o pedido
comum "mova X para Y" não depende do modelo para sair certo.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import seguranca
from app.api.server import criar_app
from app.core.exceptions import OperacaoNaoPermitida
from app.database.models import (
    ColunaKanban,
    HistoricoTicket,
    OrigemAlteracao,
    PropostaAcaoIA,
    StatusProposta,
    agora,
)
from app.schemas.ticket import TicketCriar
from app.services import ia_service, proposta_service, ticket_service


def _coluna(sessao, nome: str) -> ColunaKanban:
    return sessao.scalars(select(ColunaKanban).where(ColunaKanban.name == nome)).one()


@pytest.fixture
def card(sessao):
    return ticket_service.criar_ticket(sessao, TicketCriar(title="Luar de Prata"))


def test_preparar_nao_move(sessao, card) -> None:
    resultado = proposta_service.preparar_mover(sessao, card="luar de prata", coluna="em revisao")

    sessao.refresh(card)
    assert card.status_id == _coluna(sessao, "Backlog").id
    assert resultado["proposta"]["de"] == "Backlog"
    assert resultado["proposta"]["para"] == "Em revisão"
    proposta = sessao.get(PropostaAcaoIA, resultado["proposta"]["id"])
    assert proposta.status is StatusProposta.PENDENTE


def test_aprovar_move_e_registra_autoria_da_ia(sessao, card) -> None:
    pid = proposta_service.preparar_mover(sessao, card="Luar de Prata", coluna="Em revisão")["proposta"]["id"]

    proposta_service.aprovar(sessao, pid)

    sessao.refresh(card)
    assert card.status_id == _coluna(sessao, "Em revisão").id
    historico = sessao.scalars(select(HistoricoTicket).where(HistoricoTicket.ticket_id == card.id)).all()
    assert any(h.source is OrigemAlteracao.IA for h in historico)
    with pytest.raises(OperacaoNaoPermitida):
        proposta_service.aprovar(sessao, pid)  # não executa duas vezes


def test_card_que_mudou_de_coluna_nao_anda(sessao, card) -> None:
    pid = proposta_service.preparar_mover(sessao, card="Luar de Prata", coluna="Concluído")["proposta"]["id"]
    ticket_service.mover_ticket(sessao, card.id, coluna_id=_coluna(sessao, "A fazer").id)

    with pytest.raises(OperacaoNaoPermitida, match="mudou de coluna"):
        proposta_service.aprovar(sessao, pid)

    sessao.refresh(card)
    assert card.status_id == _coluna(sessao, "A fazer").id


def test_proposta_vencida_nao_executa(sessao, card) -> None:
    pid = proposta_service.preparar_mover(sessao, card="Luar de Prata", coluna="Concluído")["proposta"]["id"]
    proposta = sessao.get(PropostaAcaoIA, pid)
    proposta.expires_at = agora() - timedelta(minutes=1)
    sessao.commit()

    with pytest.raises(OperacaoNaoPermitida, match="expirou"):
        proposta_service.aprovar(sessao, pid)


def test_cancelar(sessao, card) -> None:
    pid = proposta_service.preparar_mover(sessao, card="Luar de Prata", coluna="Concluído")["proposta"]["id"]

    proposta_service.rejeitar(sessao, pid)

    with pytest.raises(OperacaoNaoPermitida):
        proposta_service.aprovar(sessao, pid)


@pytest.mark.parametrize(
    ("card", "coluna", "erro"),
    [
        ("Obra que não existe", "Concluído", "Não achei nenhum card"),
        ("Luar de Prata", "Coluna X", "Não achei a coluna"),
        ("Luar de Prata", "Backlog", "já está"),
        ("Luar", "Concluído", "Mais de um card"),
    ],
)
def test_preparar_explica_o_que_faltou(sessao, card, coluna, erro) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Luar de Prata"))
    ticket_service.criar_ticket(sessao, TicketCriar(title="Luar do Porto"))

    resultado = proposta_service.preparar_mover(sessao, card=card, coluna=coluna)

    assert erro in resultado["erro"]
    assert not sessao.scalars(select(PropostaAcaoIA)).all()


def test_card_com_origem_sem_aspas(sessao, card) -> None:
    resultado = proposta_service.preparar_mover(sessao, card="Luar de Prata em Backlog", coluna="Concluído")
    assert resultado["proposta"]["card"] == "Luar de Prata"


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ('Mova "Luar de Prata" em "Backlog" Para "Em revisão"', ("Luar de Prata", "Em revisão")),
        ("mova Massape para Concluído", ("Massape", "Concluído")),
        ("Mova o card Massape da coluna Backlog para a coluna Concluído.", ("Massape", "Concluído")),
        ("Pode mover a obra 21033 pra Concluído?", ("21033", "Concluído")),
        ("Quais obras mudaram de coluna hoje?", None),
    ],
)
def test_pedido_de_mover_lido_no_codigo(texto, esperado) -> None:
    assert ia_service.pedido_de_mover(texto) == esperado


def test_conversa_prepara_sem_chamar_o_modelo(fabrica_sessao, card) -> None:
    class ModeloQueNaoPodeSerChamado:
        def gerar(self, historico, declaracoes):
            raise AssertionError("o modelo não deveria ser chamado")

    resposta, historico = ia_service.conversar(
        ModeloQueNaoPodeSerChamado(), fabrica_sessao, [], 'Mova "Luar de Prata" para "Concluído"'
    )

    assert "Aprove" in resposta
    assert historico[-2]["resultado"]["proposta"]["para"] == "Concluído"


def test_rotas_aprovar_e_cancelar(config, fabrica_sessao, sessao, card) -> None:
    token = seguranca.gerar_token()
    cfg = dataclasses.replace(config, ia_habilitada=True, ia_motor="local")
    h = {seguranca.CABECALHO: token}
    um = proposta_service.preparar_mover(sessao, card="Luar de Prata", coluna="Concluído")["proposta"]["id"]

    with TestClient(criar_app(cfg, token, fabrica_sessao, modelo_ia=object())) as c:
        ok = c.post(f"/api/ia/propostas/{um}/aprovar", headers=h)
        de_novo = c.post(f"/api/ia/propostas/{um}/aprovar", headers=h)
        nada = c.post("/api/ia/propostas/999/aprovar", headers=h)
        sem_token = c.post(f"/api/ia/propostas/{um}/cancelar")

    assert ok.status_code == 200 and ok.json()["status"] == "executada"
    assert de_novo.status_code == 409
    assert nada.status_code == 404
    assert sem_token.status_code in (401, 403)
    payload = json.loads(sessao.get(PropostaAcaoIA, um).payload)
    assert payload["ticket_id"] == card.id
