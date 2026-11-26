"""Data escrita no título da obra: "Residencial Horizonte - 11/12/2026".

A planilha de rota não tem coluna de data — a data da obra é digitada no nome
dela. Sem ler dali, o quadro enche e a agenda continua vazia, que é
exatamente o que acontecia. Não é dado inventado: o valor está à vista no
título do card, e preencher gera histórico como qualquer edição.
"""

from __future__ import annotations

from datetime import date

from app.api import seguranca
from app.database import models
from app.importacao.leitor import TabelaPlanilha
from app.importacao.normalizacao import data_do_titulo
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar
from app.services import importacao_service, ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


# --- Leitura do texto -------------------------------------------------------


def test_le_a_data_do_fim_do_titulo() -> None:
    assert data_do_titulo("Residencial Horizonte Home - 11/12/2026") == date(
        2026, 12, 11
    )


def test_aceita_traco_e_ano_de_dois_digitos() -> None:
    assert data_do_titulo("Edifício Aurora 05-08-2025") == date(2025, 8, 5)
    assert data_do_titulo("Obra 1/3/26") == date(2026, 3, 1)


def test_dia_e_mes_nessa_ordem() -> None:
    """Brasileiro: 11/12 é 11 de dezembro, não 12 de novembro."""
    assert data_do_titulo("Obra 11/12/2026").month == 12


def test_titulo_sem_data_devolve_nada() -> None:
    """Não achar data é o caso normal, não erro: por isso None, não exceção."""
    assert data_do_titulo("Edifício Central") is None


def test_combinacao_impossivel_e_descartada() -> None:
    assert data_do_titulo("Obra 32/13/2026") is None


def test_numero_com_barra_que_nao_e_data_nao_vira_data() -> None:
    assert data_do_titulo("Bloco 10/20 unidades") is None


def test_fica_com_a_ultima_data_do_titulo() -> None:
    """O começo do nome pode ter número com barra; a data vem no fim."""
    assert data_do_titulo("Lote 3/4 - Torre A - 09/02/2026") == date(2026, 2, 9)


# --- Importação -------------------------------------------------------------


def _importar(sessao, linhas, cabecalhos=("Obra",), mapa=None):
    return importacao_service.executar(
        sessao,
        nome_arquivo="rota.csv",
        tabela=TabelaPlanilha(cabecalhos=list(cabecalhos), linhas=linhas),
        mapa=mapa or MapeamentoColunas(title="Obra"),
    )


def test_importacao_sem_coluna_de_data_usa_a_do_titulo(sessao) -> None:
    _importar(sessao, [["Residencial Horizonte - 11/12/2026"]])

    ticket = ticket_service.listar_tickets(sessao)[0]
    assert ticket.start_date == date(2026, 12, 11)
    assert ticket.end_date == date(2026, 12, 11)


def test_coluna_de_data_mandada_pela_planilha_vence_o_titulo(sessao) -> None:
    """Coluna mapeada é dado explícito; texto livre é leitura. A coluna manda."""
    _importar(
        sessao,
        [["Obra - 11/12/2026", "05/01/2027"]],
        cabecalhos=("Obra", "Inicio"),
        mapa=MapeamentoColunas(title="Obra", start_date="Inicio"),
    )

    assert ticket_service.listar_tickets(sessao)[0].start_date == date(2027, 1, 5)


def test_titulo_sem_data_segue_sem_periodo(sessao) -> None:
    _importar(sessao, [["Edifício Central"]])

    assert ticket_service.listar_tickets(sessao)[0].start_date is None


# --- Preencher o que já está no quadro --------------------------------------


def _sem_data(sessao, titulo):
    return ticket_service.criar_ticket(sessao, TicketCriar(title=titulo))


def test_conta_so_quem_ganharia_data(sessao) -> None:
    _sem_data(sessao, "Residencial Horizonte - 11/12/2026")
    _sem_data(sessao, "Edifício Central")

    assert ticket_service.contar_datas_no_titulo(sessao) == 1


def test_preencher_grava_o_periodo_do_titulo(sessao) -> None:
    alvo = _sem_data(sessao, "Residencial Horizonte - 11/12/2026")

    assert ticket_service.preencher_datas_do_titulo(sessao) == 1
    assert alvo.start_date == date(2026, 12, 11)
    assert alvo.end_date == date(2026, 12, 11)


def test_preencher_nao_toca_em_quem_ja_tem_data(sessao) -> None:
    alvo = ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Obra - 11/12/2026",
            start_date=date(2027, 1, 5),
            end_date=date(2027, 1, 5),
        ),
    )

    assert ticket_service.preencher_datas_do_titulo(sessao) == 0
    assert alvo.start_date == date(2027, 1, 5)


def test_cada_card_preenchido_deixa_historico(sessao) -> None:
    """Alteração em lote não pode abrir buraco na trilha de auditoria."""
    alvo = _sem_data(sessao, "Obra - 11/12/2026")

    ticket_service.preencher_datas_do_titulo(sessao)

    acoes = [h.action for h in alvo.historico]
    assert acoes == [ticket_service.ACAO_CRIADO, ticket_service.ACAO_EDITADO]
    assert "lido do título" in alvo.historico[-1].new_value


def test_card_na_lixeira_nao_e_mexido(sessao) -> None:
    alvo = _sem_data(sessao, "Obra - 11/12/2026")
    ticket_service.excluir_ticket(sessao, alvo.id)

    assert ticket_service.contar_datas_no_titulo(sessao) == 0
    assert ticket_service.preencher_datas_do_titulo(sessao) == 0


def test_rodar_de_novo_nao_faz_nada(sessao) -> None:
    _sem_data(sessao, "Obra - 11/12/2026")
    ticket_service.preencher_datas_do_titulo(sessao)

    assert ticket_service.preencher_datas_do_titulo(sessao) == 0


# --- Rotas ------------------------------------------------------------------


def test_rotas_exigem_token(cliente) -> None:
    assert cliente.get("/api/agenda/datas-no-titulo").status_code == 401
    assert cliente.post("/api/agenda/datas-no-titulo").status_code == 401


def test_rota_conta_e_depois_preenche(cliente, token, sessao) -> None:
    _sem_data(sessao, "Residencial Horizonte - 11/12/2026")

    antes = cliente.get("/api/agenda/datas-no-titulo", headers=_auth(token)).json()
    assert antes == {"cards": 1}

    feito = cliente.post("/api/agenda/datas-no-titulo", headers=_auth(token)).json()
    assert feito == {"preenchidos": 1}

    depois = cliente.get("/api/agenda/datas-no-titulo", headers=_auth(token)).json()
    assert depois == {"cards": 0}


def test_obra_preenchida_entra_na_agenda_da_semana(cliente, token, sessao) -> None:
    """O fim da linha: o que motivou tudo isso é a obra aparecer na agenda."""
    _sem_data(sessao, "Residencial Horizonte - 09/12/2026")
    cliente.post("/api/agenda/datas-no-titulo", headers=_auth(token))

    corpo = cliente.get(
        "/api/agenda/semana?de=2026-12-09", headers=_auth(token)
    ).json()

    obras = [
        obra["title"]
        for linha in corpo["linhas"]
        for celula in linha["celulas"]
        for obra in celula["obras"]
    ]
    assert obras == ["Residencial Horizonte - 09/12/2026"]
