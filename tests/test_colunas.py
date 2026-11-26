"""Editar o quadro: criar, renomear, reordenar e excluir colunas.

Duas invariantes valem para todas elas: o quadro nunca fica sem coluna, e
nenhum card fica sem coluna. Os testes abaixo existem para defender as duas.
"""

from __future__ import annotations

import pytest

from app.api import seguranca
from app.core.exceptions import DadosInvalidos, OperacaoNaoPermitida
from app.database.migracao import COLUNAS_PADRAO
from app.schemas.ticket import TicketCriar
from app.services import kanban_service, ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _nomes(sessao) -> list[str]:
    return [c.name for c in kanban_service.listar_colunas(sessao)]


# --- Criar ------------------------------------------------------------------


def test_coluna_nova_entra_no_fim(sessao) -> None:
    coluna = kanban_service.criar_coluna(sessao, "Aguardando cliente")

    assert _nomes(sessao) == [*COLUNAS_PADRAO, "Aguardando cliente"]
    assert coluna.position == len(COLUNAS_PADRAO)


def test_coluna_do_fim_passa_a_ser_a_que_conclui(sessao) -> None:
    """Consequência real de criar no fim: o estado concluído muda de coluna."""
    kanban_service.criar_coluna(sessao, "Faturado")

    assert kanban_service.coluna_final(sessao).name == "Faturado"


def test_nome_repetido_e_recusado_mesmo_com_outra_caixa(sessao) -> None:
    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.criar_coluna(sessao, "backlog")


def test_espaco_solto_some_e_nome_vazio_cai(sessao) -> None:
    coluna = kanban_service.criar_coluna(sessao, "  Em   campo  ")
    assert coluna.name == "Em campo"

    with pytest.raises(DadosInvalidos):
        kanban_service.criar_coluna(sessao, "   ")


def test_limite_de_colunas_segura(sessao) -> None:
    for i in range(kanban_service.LIMITE_COLUNAS - len(COLUNAS_PADRAO)):
        kanban_service.criar_coluna(sessao, f"Extra {i}")

    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.criar_coluna(sessao, "Mais uma")


# --- Renomear ---------------------------------------------------------------


def test_renomear_nao_mexe_em_card(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))
    antes = ticket.status_id

    kanban_service.renomear_coluna(sessao, antes, "Entrada")

    assert ticket.status_id == antes
    assert _nomes(sessao)[0] == "Entrada"


def test_renomear_para_o_proprio_nome_passa(sessao) -> None:
    """A checagem de repetido não pode brigar com a própria coluna."""
    alvo = kanban_service.primeira_coluna(sessao)
    assert kanban_service.renomear_coluna(sessao, alvo.id, alvo.name).name == alvo.name


def test_renomear_para_nome_de_outra_cai(sessao) -> None:
    alvo = kanban_service.primeira_coluna(sessao)
    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.renomear_coluna(sessao, alvo.id, "Concluído")


# --- Reordenar --------------------------------------------------------------


def test_mover_coluna_renumera_todas(sessao) -> None:
    final = kanban_service.coluna_final(sessao)

    kanban_service.mover_coluna(sessao, final.id, 0)

    colunas = kanban_service.listar_colunas(sessao)
    assert colunas[0].name == "Concluído"
    assert [c.position for c in colunas] == list(range(len(colunas)))


def test_mover_para_posicao_fora_da_faixa_encosta_na_ponta(sessao) -> None:
    primeira = kanban_service.primeira_coluna(sessao)

    kanban_service.mover_coluna(sessao, primeira.id, 99)

    assert _nomes(sessao)[-1] == "Backlog"


# --- Excluir ----------------------------------------------------------------


def test_coluna_vazia_sai_sem_destino(sessao) -> None:
    alvo = kanban_service.listar_colunas(sessao)[1]
    nome = alvo.name

    assert kanban_service.excluir_coluna(sessao, alvo.id) == 0
    assert nome not in _nomes(sessao)


def test_coluna_com_card_exige_destino(sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))
    primeira = kanban_service.primeira_coluna(sessao)

    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.excluir_coluna(sessao, primeira.id)

    assert "Backlog" in _nomes(sessao)


def test_cards_vao_para_o_destino_sem_colidir_de_posicao(sessao) -> None:
    origem = kanban_service.primeira_coluna(sessao)
    destino = kanban_service.listar_colunas(sessao)[1]
    for i in range(2):
        ticket_service.criar_ticket(sessao, TicketCriar(title=f"Origem {i}"))
    ticket_service.criar_ticket(
        sessao, TicketCriar(title="Destino", status_id=destino.id)
    )

    movidos = kanban_service.excluir_coluna(sessao, origem.id, destino.id)

    assert movidos == 2
    posicoes = [
        t.position
        for t in ticket_service.listar_tickets(sessao)
        if t.status_id == destino.id
    ]
    assert sorted(posicoes) == [0, 1, 2]


def test_card_da_lixeira_vai_junto_e_ainda_restaura(sessao) -> None:
    """Sem isto, restaurar apontaria para uma coluna que não existe mais."""
    origem = kanban_service.primeira_coluna(sessao)
    destino = kanban_service.listar_colunas(sessao)[1]
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Fora"))
    ticket_service.excluir_ticket(sessao, ticket.id)

    assert kanban_service.excluir_coluna(sessao, origem.id, destino.id) == 1

    voltou = ticket_service.restaurar_ticket(sessao, ticket.id)
    assert voltou.status_id == destino.id


def test_ultima_coluna_do_quadro_nao_sai(sessao) -> None:
    colunas = kanban_service.listar_colunas(sessao)
    sobrevivente = colunas[0].id
    for coluna in colunas[1:]:
        kanban_service.excluir_coluna(sessao, coluna.id)

    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.excluir_coluna(sessao, sobrevivente)


def test_destino_igual_a_origem_cai(sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))
    primeira = kanban_service.primeira_coluna(sessao)

    with pytest.raises(OperacaoNaoPermitida):
        kanban_service.excluir_coluna(sessao, primeira.id, primeira.id)


# --- Rotas ------------------------------------------------------------------


def test_rotas_exigem_token(cliente) -> None:
    assert cliente.get("/api/colunas").status_code == 401
    assert cliente.post("/api/colunas", json={"nome": "X"}).status_code == 401
    assert cliente.delete("/api/colunas/1").status_code == 401


def test_rota_lista_com_a_contagem_que_inclui_a_lixeira(cliente, token, sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))
    ticket_service.excluir_ticket(sessao, ticket.id)

    itens = cliente.get("/api/colunas", headers=_auth(token)).json()["itens"]

    assert [i["name"] for i in itens] == COLUNAS_PADRAO
    assert itens[0]["cards"] == 1  # está na lixeira, mas ainda aponta para cá


def test_rota_cria_renomeia_e_reordena(cliente, token, sessao) -> None:
    criada = cliente.post(
        "/api/colunas", json={"nome": "Faturado"}, headers=_auth(token)
    )
    assert criada.status_code == 201
    coluna_id = criada.json()["id"]

    renomeada = cliente.patch(
        f"/api/colunas/{coluna_id}", json={"nome": "Faturamento"}, headers=_auth(token)
    )
    assert renomeada.status_code == 200

    movida = cliente.post(
        f"/api/colunas/{coluna_id}/mover", json={"posicao": 0}, headers=_auth(token)
    )
    assert movida.status_code == 200
    assert _nomes(sessao)[0] == "Faturamento"


def test_rota_recusa_nome_repetido_com_409(cliente, token) -> None:
    resposta = cliente.post(
        "/api/colunas", json={"nome": "Concluído"}, headers=_auth(token)
    )

    assert resposta.status_code == 409
    assert "Concluído" in resposta.json()["detail"]


def test_rota_de_excluir_diz_quantos_cards_travam(cliente, token, sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))
    primeira = kanban_service.primeira_coluna(sessao)

    resposta = cliente.delete(f"/api/colunas/{primeira.id}", headers=_auth(token))

    assert resposta.status_code == 409
    assert "1 card(s)" in resposta.json()["detail"]


def test_rota_exclui_com_destino_e_o_quadro_segue_inteiro(
    cliente, token, sessao
) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra"))
    primeira = kanban_service.primeira_coluna(sessao)
    destino = kanban_service.listar_colunas(sessao)[1]

    resposta = cliente.delete(
        f"/api/colunas/{primeira.id}?destino={destino.id}", headers=_auth(token)
    )

    assert resposta.status_code == 200
    assert resposta.json()["movidos"] == 1
    quadro = cliente.get("/api/kanban", headers=_auth(token)).json()["colunas"]
    assert [c["name"] for c in quadro] == COLUNAS_PADRAO[1:]
    assert quadro[0]["total"] == 1
