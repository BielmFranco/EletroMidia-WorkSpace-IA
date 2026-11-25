"""Lixeira: card excluído some do quadro, mas continua recuperável.

Excluir já era soft delete desde a Fase 2; o que estes testes cobrem é a parte
nova — ver, restaurar e, só aqui, apagar de verdade.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.api import seguranca
from app.core.exceptions import OperacaoNaoPermitida, RecursoNaoEncontrado
from app.database import models
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar
from app.services import importacao_service, kanban_service, ticket_service


def _criar(sessao, titulo: str) -> models.Ticket:
    return ticket_service.criar_ticket(sessao, TicketCriar(title=titulo))


def _total_linhas(sessao) -> int:
    """Linhas na tabela, incluindo as excluídas. Soft delete não muda isto."""
    return int(sessao.scalar(select(func.count()).select_from(models.Ticket)) or 0)


# --- Ver --------------------------------------------------------------------


def test_excluido_sai_do_quadro_mas_continua_no_banco(sessao) -> None:
    ticket = _criar(sessao, "Vai para a lixeira")

    ticket_service.excluir_ticket(sessao, ticket.id)

    assert ticket_service.listar_tickets(sessao) == []
    assert _total_linhas(sessao) == 1
    assert [t.id for t in ticket_service.listar_excluidos(sessao)] == [ticket.id]
    assert ticket_service.contar_excluidos(sessao) == 1


def test_lixeira_vazia_quando_nada_foi_excluido(sessao) -> None:
    _criar(sessao, "Fica no quadro")

    assert ticket_service.listar_excluidos(sessao) == []
    assert ticket_service.contar_excluidos(sessao) == 0


def test_lixeira_respeita_o_limite_mas_conta_tudo(sessao) -> None:
    for i in range(5):
        ticket_service.excluir_ticket(sessao, _criar(sessao, f"Card {i}").id)

    assert len(ticket_service.listar_excluidos(sessao, limite=2)) == 2
    # A contagem não pode mentir por causa do teto da tela.
    assert ticket_service.contar_excluidos(sessao) == 5


# --- Restaurar --------------------------------------------------------------


def test_restaurar_devolve_o_card_ao_quadro(sessao) -> None:
    ticket = _criar(sessao, "Excluído por engano")
    ticket_service.excluir_ticket(sessao, ticket.id)

    restaurado = ticket_service.restaurar_ticket(sessao, ticket.id)

    assert restaurado.excluido_em is None
    assert [t.id for t in ticket_service.listar_tickets(sessao)] == [ticket.id]
    assert ticket_service.listar_excluidos(sessao) == []


def test_restaurar_volta_para_a_coluna_de_origem(sessao) -> None:
    ticket = _criar(sessao, "Estava em andamento")
    andamento = kanban_service.listar_colunas(sessao)[2]
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=andamento.id)
    ticket_service.excluir_ticket(sessao, ticket.id)

    restaurado = ticket_service.restaurar_ticket(sessao, ticket.id)

    assert restaurado.status_id == andamento.id


def test_restaurar_nao_colide_de_posicao_com_quem_ficou(sessao) -> None:
    """A posição antiga já é de outro card: o restaurado vai para o fim."""
    primeiro = _criar(sessao, "Primeiro")
    ticket_service.excluir_ticket(sessao, primeiro.id)
    # Com o primeiro fora, estes dois ocupam as posições de baixo.
    _criar(sessao, "Segundo")
    _criar(sessao, "Terceiro")

    restaurado = ticket_service.restaurar_ticket(sessao, primeiro.id)

    posicoes = [t.position for t in ticket_service.listar_tickets(sessao)]
    assert len(set(posicoes)) == 3
    assert restaurado.position == max(posicoes)


def test_restaurar_registra_no_historico(sessao) -> None:
    ticket = _criar(sessao, "Com histórico")
    ticket_service.excluir_ticket(sessao, ticket.id)

    restaurado = ticket_service.restaurar_ticket(sessao, ticket.id)

    acoes = [h.action for h in restaurado.historico]
    assert acoes[-1] == ticket_service.ACAO_RESTAURADO


def test_restaurar_card_que_esta_no_quadro_e_recusado(sessao) -> None:
    ticket = _criar(sessao, "Nunca foi excluído")

    with pytest.raises(OperacaoNaoPermitida):
        ticket_service.restaurar_ticket(sessao, ticket.id)


def test_restaurar_inexistente_avisa(sessao) -> None:
    with pytest.raises(RecursoNaoEncontrado):
        ticket_service.restaurar_ticket(sessao, 999)


def test_restaurar_nao_cria_duplicata_de_numero_de_obra(sessao) -> None:
    """Excluir, reimportar a planilha e restaurar daria dois cards com o mesmo Nº.

    O dedup da importação ignora a lixeira de propósito (um card excluído não
    pode travar a reimportação), então a demanda volta por lá. Restaurar a
    cópia antiga depois disso tem que ser recusado.
    """
    tabela = TabelaPlanilha(cabecalhos=["Titulo", "Ext"], linhas=[["Obra X", "OB-1"]])
    mapa = MapeamentoColunas(title="Titulo", external_id="Ext")
    importacao_service.executar(
        sessao, nome_arquivo="obras.csv", tabela=tabela, mapa=mapa
    )
    antigo = ticket_service.listar_tickets(sessao)[0]
    ticket_service.excluir_ticket(sessao, antigo.id)

    # A reimportação recria a demanda, porque a excluída não conta no dedup.
    importacao_service.executar(
        sessao, nome_arquivo="obras.csv", tabela=tabela, mapa=mapa
    )

    with pytest.raises(OperacaoNaoPermitida):
        ticket_service.restaurar_ticket(sessao, antigo.id)

    assert len(ticket_service.listar_tickets(sessao)) == 1


def test_restaurar_vale_quando_o_numero_nao_esta_no_quadro(sessao) -> None:
    """A guarda não pode impedir a restauração normal de um card com Nº."""
    tabela = TabelaPlanilha(cabecalhos=["Titulo", "Ext"], linhas=[["Obra Y", "OB-2"]])
    importacao_service.executar(
        sessao,
        nome_arquivo="obras.csv",
        tabela=tabela,
        mapa=MapeamentoColunas(title="Titulo", external_id="Ext"),
    )
    ticket = ticket_service.listar_tickets(sessao)[0]
    ticket_service.excluir_ticket(sessao, ticket.id)

    restaurado = ticket_service.restaurar_ticket(sessao, ticket.id)

    assert restaurado.excluido_em is None


def test_mover_depois_de_restaurar_nao_repete_posicao(sessao) -> None:
    """Restaurar abre um buraco nas posições; arrastar depois não pode colidir."""
    primeiro = _criar(sessao, "Primeiro")
    _criar(sessao, "Segundo")
    terceiro = _criar(sessao, "Terceiro")
    ticket_service.excluir_ticket(sessao, primeiro.id)
    ticket_service.restaurar_ticket(sessao, primeiro.id)

    # Arrasta o restaurado para o topo e o terceiro para o meio.
    ticket_service.mover_ticket(
        sessao, primeiro.id, coluna_id=primeiro.status_id, posicao=0
    )
    ticket_service.mover_ticket(
        sessao, terceiro.id, coluna_id=terceiro.status_id, posicao=1
    )

    posicoes = [t.position for t in ticket_service.listar_tickets(sessao)]
    assert len(set(posicoes)) == 3


# --- Apagar de vez ----------------------------------------------------------


def test_apagar_de_vez_remove_a_linha_e_o_historico(sessao) -> None:
    ticket = _criar(sessao, "Some para sempre")
    ticket_service.excluir_ticket(sessao, ticket.id)

    ticket_service.excluir_definitivo(sessao, ticket.id)

    assert _total_linhas(sessao) == 0
    # O histórico vai junto pelo cascade: nada de linha órfã.
    historico = sessao.scalar(select(func.count()).select_from(models.HistoricoTicket))
    assert historico == 0


def test_apagar_de_vez_exige_passar_pela_lixeira(sessao) -> None:
    """Apagar direto do quadro tiraria a chance de desfazer."""
    ticket = _criar(sessao, "Ainda no quadro")

    with pytest.raises(OperacaoNaoPermitida):
        ticket_service.excluir_definitivo(sessao, ticket.id)

    assert _total_linhas(sessao) == 1


def test_esvaziar_apaga_so_o_que_esta_na_lixeira(sessao) -> None:
    fica = _criar(sessao, "Fica no quadro")
    for titulo in ("Sai 1", "Sai 2", "Sai 3"):
        ticket_service.excluir_ticket(sessao, _criar(sessao, titulo).id)

    apagados = ticket_service.esvaziar_lixeira(sessao)

    assert apagados == 3
    assert [t.id for t in ticket_service.listar_tickets(sessao)] == [fica.id]
    assert _total_linhas(sessao) == 1


def test_esvaziar_lixeira_vazia_nao_falha(sessao) -> None:
    assert ticket_service.esvaziar_lixeira(sessao) == 0


# --- Rotas ------------------------------------------------------------------


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _criar_pela_rota(cliente, token: str, titulo: str) -> int:
    resposta = cliente.post("/api/tickets", json={"title": titulo}, headers=_auth(token))
    assert resposta.status_code == 201
    return resposta.json()["id"]


def test_rota_lixeira_exige_token(cliente) -> None:
    assert cliente.get("/api/lixeira").status_code == 401


def test_rota_lixeira_lista_com_coluna_e_data(cliente, token) -> None:
    ticket_id = _criar_pela_rota(cliente, token, "Excluído")
    cliente.delete(f"/api/tickets/{ticket_id}", headers=_auth(token))

    dados = cliente.get("/api/lixeira", headers=_auth(token)).json()

    assert dados["total"] == 1
    item = dados["itens"][0]
    assert item["title"] == "Excluído"
    assert item["coluna"] == "Backlog"
    assert item["excluido_em"] is not None


def test_rota_restaurar_tira_da_lixeira(cliente, token) -> None:
    ticket_id = _criar_pela_rota(cliente, token, "Volta")
    cliente.delete(f"/api/tickets/{ticket_id}", headers=_auth(token))

    resposta = cliente.post(f"/api/tickets/{ticket_id}/restaurar", headers=_auth(token))

    assert resposta.status_code == 200
    assert cliente.get("/api/lixeira", headers=_auth(token)).json()["total"] == 0


def test_rota_restaurar_card_do_quadro_responde_409(cliente, token) -> None:
    ticket_id = _criar_pela_rota(cliente, token, "No quadro")

    resposta = cliente.post(f"/api/tickets/{ticket_id}/restaurar", headers=_auth(token))

    assert resposta.status_code == 409


def test_rota_apagar_de_vez_e_esvaziar(cliente, token) -> None:
    primeiro = _criar_pela_rota(cliente, token, "Um")
    segundo = _criar_pela_rota(cliente, token, "Dois")
    for ticket_id in (primeiro, segundo):
        cliente.delete(f"/api/tickets/{ticket_id}", headers=_auth(token))

    apagado = cliente.delete(f"/api/lixeira/{primeiro}", headers=_auth(token))
    assert apagado.status_code == 200
    assert cliente.get("/api/lixeira", headers=_auth(token)).json()["total"] == 1

    esvaziado = cliente.delete("/api/lixeira", headers=_auth(token))
    assert esvaziado.json() == {"apagados": 1}
    assert cliente.get("/api/lixeira", headers=_auth(token)).json()["total"] == 0


def test_rota_apagar_card_do_quadro_responde_409(cliente, token) -> None:
    """A rota da lixeira não é um atalho para apagar o que está no quadro."""
    ticket_id = _criar_pela_rota(cliente, token, "No quadro")

    resposta = cliente.delete(f"/api/lixeira/{ticket_id}", headers=_auth(token))

    assert resposta.status_code == 409
