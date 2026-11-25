"""Serviço de importação: prévia sem gravar, gravação transacional, dedup."""

from __future__ import annotations

import pytest

from app.core.exceptions import DadosInvalidos
from app.database.models import OrigemAlteracao, Prioridade, StatusImportacao
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.services import importacao_service, ticket_service


def _tabela(cabecalhos, linhas) -> TabelaPlanilha:
    return TabelaPlanilha(cabecalhos=cabecalhos, linhas=linhas)


MAPA_SIMPLES = MapeamentoColunas(title="Titulo")


# --- Prévia (sem gravar) ---------------------------------------------------


def test_previa_nao_grava_nada(sessao) -> None:
    tabela = _tabela(["Titulo"], [["Uma demanda"]])

    previa = importacao_service.preparar(sessao, tabela, MAPA_SIMPLES)

    assert len(previa.validos) == 1
    # Nada no banco: a prévia é só leitura.
    assert ticket_service.listar_tickets(sessao) == []


def test_previa_classifica_valido_invalido_duplicado(sessao) -> None:
    # Grava antes um ticket com external_id X, para a duplicata bater.
    importacao_service.executar(
        sessao,
        nome_arquivo="base.csv",
        tabela=_tabela(["Titulo", "Ext"], [["Ja existe", "X"]]),
        mapa=MapeamentoColunas(title="Titulo", external_id="Ext"),
    )

    tabela = _tabela(
        ["Titulo", "Prio", "Ext"],
        [
            ["Boa", "alta", "A"],      # válida
            ["", "alta", "B"],          # título vazio -> rejeitada
            ["Repetida", "alta", "X"],  # external_id já existe -> duplicada
        ],
    )
    mapa = MapeamentoColunas(title="Titulo", priority="Prio", external_id="Ext")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert [t.title for t in previa.validos] == ["Boa"]
    assert [r.linha for r in previa.rejeitados] == [2]
    # A linha 3 traz o mesmo Nº de uma obra que já está no quadro, com título
    # diferente: reimportar atualiza o card em vez de ignorar a linha.
    assert previa.duplicados == []
    assert [a.linha for a in previa.atualizados] == [3]
    # O card antigo nasceu sem prioridade mapeada (média); a linha diz "alta".
    assert previa.atualizados[0].campos == ("title", "priority")
    assert previa.total == 3
    assert previa.status() is StatusImportacao.PARCIAL


def test_titulo_vazio_rejeita_com_mensagem_em_portugues(sessao) -> None:
    tabela = _tabela(["Titulo"], [[""]])

    previa = importacao_service.preparar(sessao, tabela, MAPA_SIMPLES)

    assert previa.validos == []
    assert len(previa.rejeitados) == 1
    assert "título" in previa.rejeitados[0].motivo.lower()


def test_prioridade_do_texto_normaliza(sessao) -> None:
    tabela = _tabela(["Titulo", "Prio"], [["X", "Média"]])
    mapa = MapeamentoColunas(title="Titulo", priority="Prio")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos[0].priority is Prioridade.MEDIA


def test_prioridade_desconhecida_rejeita(sessao) -> None:
    tabela = _tabela(["Titulo", "Prio"], [["X", "importantíssima"]])
    mapa = MapeamentoColunas(title="Titulo", priority="Prio")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos == []
    assert len(previa.rejeitados) == 1


def test_data_brasileira_e_iso(sessao) -> None:
    tabela = _tabela(
        ["Titulo", "Prazo"], [["BR", "16/11/2026"], ["ISO", "2026-11-16"]]
    )
    mapa = MapeamentoColunas(title="Titulo", due_date="Prazo")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos[0].due_date.isoformat() == "2026-11-16"
    assert previa.validos[1].due_date.isoformat() == "2026-11-16"


def test_data_invalida_rejeita(sessao) -> None:
    tabela = _tabela(["Titulo", "Prazo"], [["X", "32/13/2026"]])
    mapa = MapeamentoColunas(title="Titulo", due_date="Prazo")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos == []
    assert len(previa.rejeitados) == 1


def test_mapeamento_para_coluna_inexistente_falha(sessao) -> None:
    tabela = _tabela(["Titulo"], [["X"]])
    mapa = MapeamentoColunas(title="Titulo", assignee="NaoExiste")

    with pytest.raises(DadosInvalidos):
        importacao_service.preparar(sessao, tabela, mapa)


# --- Gravação (transacional) ----------------------------------------------


def test_executar_grava_validos_com_origem_importacao(sessao) -> None:
    tabela = _tabela(["Titulo"], [["Primeira"], ["Segunda"]])

    importacao = importacao_service.executar(
        sessao, nome_arquivo="demandas.csv", tabela=tabela, mapa=MAPA_SIMPLES
    )

    assert importacao.id is not None
    assert importacao.records_count == 2
    assert importacao.status is StatusImportacao.CONCLUIDA

    tickets = ticket_service.listar_tickets(sessao)
    assert {t.title for t in tickets} == {"Primeira", "Segunda"}
    for t in tickets:
        assert t.source_import_id == importacao.id
        assert t.historico[0].source is OrigemAlteracao.IMPORTACAO


def test_executar_so_conta_validos(sessao) -> None:
    tabela = _tabela(["Titulo"], [["Boa"], [""]])  # 1 válida, 1 vazia

    importacao = importacao_service.executar(
        sessao, nome_arquivo="x.csv", tabela=tabela, mapa=MAPA_SIMPLES
    )

    assert importacao.records_count == 1
    assert importacao.status is StatusImportacao.PARCIAL
    assert len(ticket_service.listar_tickets(sessao)) == 1


def test_reimportar_mesmo_arquivo_nao_duplica(sessao) -> None:
    tabela = _tabela(["Titulo", "Ext"], [["Demanda", "ID-1"]])
    mapa = MapeamentoColunas(title="Titulo", external_id="Ext")

    importacao_service.executar(sessao, nome_arquivo="a.csv", tabela=tabela, mapa=mapa)
    segunda = importacao_service.executar(
        sessao, nome_arquivo="a.csv", tabela=tabela, mapa=mapa
    )

    # Nada mudou na planilha: nada a criar e nada a atualizar.
    assert segunda.records_count == 0
    assert segunda.updated_count == 0
    assert segunda.status is StatusImportacao.ERRO
    assert len(ticket_service.listar_tickets(sessao)) == 1


def test_duplicata_dentro_do_mesmo_arquivo(sessao) -> None:
    tabela = _tabela(
        ["Titulo", "Ext"], [["Uma", "ID-1"], ["Outra", "ID-1"]]
    )
    mapa = MapeamentoColunas(title="Titulo", external_id="Ext")

    importacao = importacao_service.executar(
        sessao, nome_arquivo="a.csv", tabela=tabela, mapa=mapa
    )

    assert importacao.records_count == 1
    assert len(ticket_service.listar_tickets(sessao)) == 1


def test_nada_valido_gera_status_erro(sessao) -> None:
    tabela = _tabela(["Titulo"], [[""]])

    importacao = importacao_service.executar(
        sessao, nome_arquivo="x.csv", tabela=tabela, mapa=MAPA_SIMPLES
    )

    assert importacao.status is StatusImportacao.ERRO
    assert importacao.records_count == 0
