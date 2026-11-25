"""Reimportar o relatório atualiza o card que já existe.

Regra de produto: a planilha manda nos campos que ela traz. O que foi escrito
só no app, numa coluna que o usuário não mapeou, não é tocado.
"""

from __future__ import annotations

from datetime import date

from app.database.models import OrigemAlteracao, Prioridade, StatusImportacao
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketEditar
from app.services import importacao_service, kanban_service, ticket_service


def _tabela(linhas, cabecalhos=None) -> TabelaPlanilha:
    return TabelaPlanilha(
        cabecalhos=cabecalhos or ["Ponto", "Ext", "Instalador", "Inicio"],
        linhas=linhas,
    )


MAPA = MapeamentoColunas(
    title="Ponto", external_id="Ext", installer="Instalador", start_date="Inicio"
)


def _importar(sessao, linhas, mapa=MAPA, cabecalhos=None):
    return importacao_service.executar(
        sessao,
        nome_arquivo="obras.xlsx",
        tabela=_tabela(linhas, cabecalhos),
        mapa=mapa,
    )


def _ticket(sessao):
    return ticket_service.listar_tickets(sessao)[0]


# --- Atualizar --------------------------------------------------------------


def test_reimportar_com_dado_novo_atualiza_o_card(sessao) -> None:
    _importar(sessao, [["Ibéria", "OB-1", "Alan", "16/11/2026"]])

    segunda = _importar(sessao, [["Ibéria", "OB-1", "Jose", "20/11/2026"]])

    assert segunda.records_count == 0
    assert segunda.updated_count == 1
    assert len(ticket_service.listar_tickets(sessao)) == 1
    ticket = _ticket(sessao)
    assert ticket.installer == "Jose"
    assert ticket.start_date == date(2026, 11, 20)


def test_reimportar_sem_mudanca_nao_mexe_em_nada(sessao) -> None:
    linhas = [["Ibéria", "OB-1", "Alan", "16/11/2026"]]
    _importar(sessao, linhas)

    segunda = _importar(sessao, linhas)

    assert segunda.records_count == 0
    assert segunda.updated_count == 0
    assert segunda.status is StatusImportacao.ERRO


def test_campo_fora_do_mapeamento_nao_e_tocado(sessao) -> None:
    """A descrição foi escrita no app e a planilha não traz essa coluna."""
    _importar(sessao, [["Ibéria", "OB-1", "Alan", "16/11/2026"]])
    ticket = _ticket(sessao)
    ticket_service.editar_ticket(
        sessao, ticket.id, TicketEditar(description="Combinado por telefone")
    )

    _importar(sessao, [["Ibéria", "OB-1", "Jose", "16/11/2026"]])

    atual = _ticket(sessao)
    assert atual.installer == "Jose"
    assert atual.description == "Combinado por telefone"


def test_atualizacao_entra_no_historico_como_importacao(sessao) -> None:
    _importar(sessao, [["Ibéria", "OB-1", "Alan", "16/11/2026"]])

    _importar(sessao, [["Ibéria", "OB-1", "Jose", "16/11/2026"]])

    historico = _ticket(sessao).historico
    assert historico[-1].source is OrigemAlteracao.IMPORTACAO
    assert historico[-1].action == ticket_service.ACAO_EDITADO


def test_titulo_mudado_na_planilha_atualiza_o_card(sessao) -> None:
    _importar(sessao, [["Nome antigo", "OB-1", "Alan", "16/11/2026"]])

    _importar(sessao, [["Nome NOVO", "OB-1", "Alan", "16/11/2026"]])

    assert _ticket(sessao).title == "Nome NOVO"


# --- Coluna -----------------------------------------------------------------


def test_situacao_nova_move_o_card_de_coluna(sessao) -> None:
    cabecalhos = ["Ponto", "Ext", "Situacao"]
    mapa = MapeamentoColunas(title="Ponto", external_id="Ext", status="Situacao")
    _importar(sessao, [["Obra", "OB-1", "A fazer"]], mapa, cabecalhos)
    colunas = {c.name: c.id for c in kanban_service.listar_colunas(sessao)}
    assert _ticket(sessao).status_id == colunas["A fazer"]

    segunda = _importar(sessao, [["Obra", "OB-1", "Em andamento"]], mapa, cabecalhos)

    assert segunda.updated_count == 1
    assert _ticket(sessao).status_id == colunas["Em andamento"]


def test_previa_avisa_quantos_mudam_de_coluna(sessao) -> None:
    cabecalhos = ["Ponto", "Ext", "Situacao"]
    mapa = MapeamentoColunas(title="Ponto", external_id="Ext", status="Situacao")
    _importar(sessao, [["Obra", "OB-1", "A fazer"]], mapa, cabecalhos)

    previa = importacao_service.preparar(
        sessao, _tabela([["Obra", "OB-1", "Em andamento"]], cabecalhos), mapa
    )

    assert len(previa.atualizados) == 1
    assert previa.atualizados[0].muda_coluna is True
    assert previa.atualizados[0].titulo == "Obra"


def test_card_excluido_nao_bloqueia_nem_e_atualizado(sessao) -> None:
    """Card na lixeira não conta: a obra volta como card novo."""
    _importar(sessao, [["Ibéria", "OB-1", "Alan", "16/11/2026"]])
    ticket_service.excluir_ticket(sessao, _ticket(sessao).id)

    segunda = _importar(sessao, [["Ibéria", "OB-1", "Alan", "16/11/2026"]])

    assert segunda.records_count == 1
    assert segunda.updated_count == 0


# --- Duplicata dentro do mesmo arquivo --------------------------------------


def test_mesma_obra_duas_vezes_no_arquivo_continua_duplicata(sessao) -> None:
    """Com duas linhas do mesmo Nº não dá para saber qual vale."""
    importacao = _importar(
        sessao,
        [
            ["Ibéria", "OB-1", "Alan", "16/11/2026"],
            ["Ibéria", "OB-1", "Jose", "17/11/2026"],
        ],
    )

    assert importacao.records_count == 1
    assert importacao.updated_count == 0
    assert len(ticket_service.listar_tickets(sessao)) == 1


def test_linha_sem_identificador_sempre_cria(sessao) -> None:
    """Sem Nº de obra não há como casar com o que já existe."""
    mapa = MapeamentoColunas(title="Ponto")
    cabecalhos = ["Ponto"]
    _importar(sessao, [["Sem numero"]], mapa, cabecalhos)
    _importar(sessao, [["Sem numero"]], mapa, cabecalhos)

    assert len(ticket_service.listar_tickets(sessao)) == 2


# --- Prioridade derivada ----------------------------------------------------


def test_prazo_que_mudou_atualiza_a_prioridade(sessao) -> None:
    cabecalhos = ["Ponto", "Ext", "Prazo"]
    mapa = MapeamentoColunas(
        title="Ponto",
        external_id="Ext",
        priority="Prazo",
        priority_map={"faltammaisde30dias": "baixa", "vencido": "critica"},
    )
    _importar(sessao, [["Obra", "OB-1", "Faltam mais de 30 dias"]], mapa, cabecalhos)
    assert _ticket(sessao).priority is Prioridade.BAIXA

    _importar(sessao, [["Obra", "OB-1", "Vencido"]], mapa, cabecalhos)

    assert _ticket(sessao).priority is Prioridade.CRITICA
