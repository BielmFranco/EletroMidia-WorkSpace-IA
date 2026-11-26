"""Excluir em lote: mandar para a lixeira tudo que bate no filtro.

Age sobre o filtro, não sobre cards marcados à mão. Com milhares de cards,
"selecionar todos" marcaria só os que a tela mostra — e o resto escaparia sem
ninguém perceber.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select

from app.api import seguranca
from app.database import models
from app.database.models import OrigemAlteracao
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar
from app.services import importacao_service, ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _criar(sessao, titulo, **campos):
    return ticket_service.criar_ticket(sessao, TicketCriar(title=titulo, **campos))


def _excluir(cliente, token, esperado, consulta=""):
    """Modo filtro: manda tudo que bate, confirmando o total."""
    return cliente.post(
        f"/api/tickets/excluir-em-lote{consulta}",
        json={"esperado": esperado},
        headers=_auth(token),
    )


def _excluir_ids(cliente, token, ids):
    """Modo seleção: manda exatamente os cards marcados na tela."""
    return cliente.post(
        "/api/tickets/excluir-em-lote", json={"ids": ids}, headers=_auth(token)
    )


# --- Serviço ----------------------------------------------------------------


def test_sem_condicao_manda_o_quadro_inteiro(sessao) -> None:
    """"Limpar o quadro" é caso de uso real, e continua reversível."""
    for i in range(3):
        _criar(sessao, f"Card {i}")

    total = ticket_service.excluir_em_lote(sessao, [])

    assert total == 3
    assert ticket_service.listar_tickets(sessao) == []
    assert ticket_service.contar_excluidos(sessao) == 3


def test_condicao_limita_ao_que_bate(sessao) -> None:
    _criar(sessao, "Do Alan", installer="Alan")
    _criar(sessao, "Do Jose", installer="Jose")

    total = ticket_service.excluir_em_lote(sessao, [models.Ticket.installer == "Alan"])

    assert total == 1
    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["Do Jose"]


def test_cada_card_ganha_sua_linha_de_historico(sessao) -> None:
    """A trilha de auditoria não pode ter buraco só porque foi coletivo."""
    for i in range(4):
        _criar(sessao, f"Card {i}")
    antes = sessao.scalar(select(func.count()).select_from(models.HistoricoTicket))

    ticket_service.excluir_em_lote(sessao, [])

    depois = sessao.scalar(select(func.count()).select_from(models.HistoricoTicket))
    assert depois - antes == 4
    ultimas = sessao.scalars(
        select(models.HistoricoTicket)
        .where(models.HistoricoTicket.action == ticket_service.ACAO_EXCLUIDO)
    ).all()
    assert len(ultimas) == 4
    assert all(h.source is OrigemAlteracao.MANUAL for h in ultimas)


def test_card_ja_na_lixeira_nao_e_contado_de_novo(sessao) -> None:
    ticket = _criar(sessao, "Já fora")
    ticket_service.excluir_ticket(sessao, ticket.id)
    _criar(sessao, "No quadro")

    assert ticket_service.excluir_em_lote(sessao, []) == 1


def test_quadro_vazio_devolve_zero(sessao) -> None:
    assert ticket_service.excluir_em_lote(sessao, []) == 0


def test_excluidos_em_lote_voltam_pela_lixeira(sessao) -> None:
    """O que justifica a operação ser aceitável: ela tem volta."""
    alvo = _criar(sessao, "Vai e volta")
    ticket_service.excluir_em_lote(sessao, [])

    ticket_service.restaurar_ticket(sessao, alvo.id)

    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["Vai e volta"]


# --- Rota e a guarda da contagem -------------------------------------------


def test_rota_exige_token(cliente) -> None:
    assert cliente.post("/api/tickets/excluir-em-lote", json={"esperado": 0}).status_code == 401


def test_rota_exclui_o_que_o_filtro_seleciona(cliente, token, sessao) -> None:
    _criar(sessao, "Do Alan", installer="Alan")
    _criar(sessao, "Do Jose", installer="Jose")

    resposta = _excluir(cliente, token, 1, "?instalador=Alan")

    assert resposta.status_code == 200
    assert resposta.json() == {"excluidos": 1}
    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["Do Jose"]


def test_rota_recusa_quando_a_contagem_nao_bate(cliente, token, sessao) -> None:
    """Ninguém deve excluir um conjunto diferente do que viu na tela."""
    for i in range(5):
        _criar(sessao, f"Card {i}")

    resposta = _excluir(cliente, token, 3)

    assert resposta.status_code == 409
    assert "5" in resposta.json()["detail"]
    assert len(ticket_service.listar_tickets(sessao)) == 5


def test_rota_respeita_o_filtro_de_periodo(cliente, token, sessao) -> None:
    _criar(sessao, "Na semana", start_date=date(2026, 11, 16), end_date=date(2026, 11, 20))
    _criar(sessao, "Fora", start_date=date(2026, 12, 1))

    resposta = _excluir(cliente, token, 1, "?de=2026-11-18&ate=2026-11-18")

    assert resposta.status_code == 200
    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["Fora"]


# --- Desfazer uma importação inteira ---------------------------------------


def _importar(sessao, nome, linhas):
    return importacao_service.executar(
        sessao,
        nome_arquivo=nome,
        tabela=TabelaPlanilha(cabecalhos=["T", "Ext"], linhas=linhas),
        mapa=MapeamentoColunas(title="T", external_id="Ext"),
    )


def test_filtro_por_importacao_desfaz_o_arquivo_inteiro(cliente, token, sessao) -> None:
    primeira = _importar(sessao, "a.csv", [["A1", "OB-1"], ["A2", "OB-2"]])
    _importar(sessao, "b.csv", [["B1", "OB-3"]])

    resposta = _excluir(cliente, token, 2, f"?importacao={primeira.id}")

    assert resposta.status_code == 200
    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["B1"]


def test_rota_lista_importacoes_com_quantos_ainda_estao_no_quadro(
    cliente, token, sessao
) -> None:
    importacao = _importar(sessao, "a.csv", [["A1", "OB-1"], ["A2", "OB-2"]])
    ticket_service.excluir_ticket(sessao, ticket_service.listar_tickets(sessao)[0].id)

    itens = cliente.get("/api/importacoes", headers=_auth(token)).json()["itens"]

    assert len(itens) == 1
    assert itens[0]["id"] == importacao.id
    assert itens[0]["arquivo"] == "a.csv"
    assert itens[0]["criados"] == 2
    # Um foi para a lixeira: só um ainda some se o lote rodar.
    assert itens[0]["no_quadro"] == 1


# --- Seleção card a card ----------------------------------------------------


def test_exclui_exatamente_os_cards_marcados(cliente, token, sessao) -> None:
    alvo1 = _criar(sessao, "Marcado 1")
    _criar(sessao, "Fica")
    alvo2 = _criar(sessao, "Marcado 2")

    resposta = _excluir_ids(cliente, token, [alvo1.id, alvo2.id])

    assert resposta.status_code == 200
    assert resposta.json() == {"excluidos": 2}
    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["Fica"]


def test_selecao_ignora_o_filtro_da_query(cliente, token, sessao) -> None:
    """Marquei estes cards; o filtro na tela não pode mudar o que some."""
    alvo = _criar(sessao, "Do Jose", installer="Jose")
    _criar(sessao, "Do Alan", installer="Alan")

    resposta = cliente.post(
        "/api/tickets/excluir-em-lote?instalador=Alan",
        json={"ids": [alvo.id]},
        headers=_auth(token),
    )

    assert resposta.status_code == 200
    assert [t.title for t in ticket_service.listar_tickets(sessao)] == ["Do Alan"]


def test_id_que_nao_existe_nao_derruba_a_operacao(cliente, token, sessao) -> None:
    alvo = _criar(sessao, "Existe")

    resposta = _excluir_ids(cliente, token, [alvo.id, 9999])

    assert resposta.status_code == 200
    assert resposta.json() == {"excluidos": 1}


def test_card_ja_na_lixeira_nao_conta_de_novo(cliente, token, sessao) -> None:
    alvo = _criar(sessao, "Já fora")
    ticket_service.excluir_ticket(sessao, alvo.id)

    resposta = _excluir_ids(cliente, token, [alvo.id])

    assert resposta.json() == {"excluidos": 0}


def test_corpo_precisa_escolher_um_modo(cliente, token) -> None:
    """Ou os ids marcados, ou o total do filtro. Nunca os dois, nunca nenhum."""
    for corpo in ({}, {"ids": [1], "esperado": 1}, {"ids": []}):
        resposta = cliente.post(
            "/api/tickets/excluir-em-lote", json=corpo, headers=_auth(token)
        )
        assert resposta.status_code == 422, corpo


def test_selecionados_voltam_pela_lixeira(cliente, token, sessao) -> None:
    """Pelo mesmo caminho da tela: excluir em lote e restaurar pela lixeira."""
    alvo = _criar(sessao, "Volta")
    _excluir_ids(cliente, token, [alvo.id])
    assert cliente.get("/api/lixeira", headers=_auth(token)).json()["total"] == 1

    resposta = cliente.post(
        f"/api/tickets/{alvo.id}/restaurar", headers=_auth(token)
    )

    assert resposta.status_code == 200
    assert cliente.get("/api/lixeira", headers=_auth(token)).json()["total"] == 0
