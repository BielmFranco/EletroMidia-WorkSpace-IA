"""Coluna de destino na importação: situação da planilha -> coluna do quadro.

Sem esse mapeamento todo card importado nasceria no Backlog, e um relatório de
5 mil linhas precisaria ser arrastado à mão.
"""

from __future__ import annotations

import base64

import pytest

from app.api import seguranca
from app.core.exceptions import DadosInvalidos
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.services import importacao_service, kanban_service, ticket_service


def _tabela(cabecalhos, linhas) -> TabelaPlanilha:
    return TabelaPlanilha(cabecalhos=cabecalhos, linhas=linhas)


def _colunas(sessao) -> dict[str, int]:
    return {c.name: c.id for c in kanban_service.listar_colunas(sessao)}


# --- Resolução da coluna de destino ----------------------------------------


def test_valor_igual_ao_nome_da_coluna_vai_para_ela(sessao) -> None:
    tabela = _tabela(["Titulo", "Situacao"], [["X", "Em andamento"]])
    mapa = MapeamentoColunas(title="Titulo", status="Situacao")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos[0].status_id == _colunas(sessao)["Em andamento"]
    assert previa.status_ignorados == {}


def test_acento_e_caixa_nao_impedem_o_casamento(sessao) -> None:
    """"CONCLUIDO" na planilha é a coluna "Concluído" do quadro."""
    tabela = _tabela(["Titulo", "Situacao"], [["X", "CONCLUIDO"]])
    mapa = MapeamentoColunas(title="Titulo", status="Situacao")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos[0].status_id == _colunas(sessao)["Concluído"]


def test_status_map_traduz_o_vocabulario_da_planilha(sessao) -> None:
    tabela = _tabela(
        ["Titulo", "Situacao"], [["Pronta", "Finalizada"], ["Mexendo", "Em obra"]]
    )
    mapa = MapeamentoColunas(
        title="Titulo",
        status="Situacao",
        status_map={"Finalizada": "Concluído", "Em obra": "Em andamento"},
    )

    previa = importacao_service.preparar(sessao, tabela, mapa)

    colunas = _colunas(sessao)
    assert previa.validos[0].status_id == colunas["Concluído"]
    assert previa.validos[1].status_id == colunas["Em andamento"]


def test_status_map_tambem_casa_sem_acento(sessao) -> None:
    """A chave vem da tela com a grafia da planilha; o acento não pode perdê-la."""
    tabela = _tabela(["Titulo", "Situacao"], [["X", "EM OBRA"]])
    mapa = MapeamentoColunas(
        title="Titulo", status="Situacao", status_map={"em obra": "Em revisão"}
    )

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos[0].status_id == _colunas(sessao)["Em revisão"]


def test_situacao_desconhecida_entra_na_primeira_coluna_e_e_contada(sessao) -> None:
    """A demanda é real: não pode ser recusada por causa do status."""
    tabela = _tabela(
        ["Titulo", "Situacao"],
        [["A", "Aguardando cliente"], ["B", "Aguardando cliente"], ["C", "Concluído"]],
    )
    mapa = MapeamentoColunas(title="Titulo", status="Situacao")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert len(previa.validos) == 3
    assert previa.rejeitados == []
    # Sem status_id, o ticket nasce na primeira coluna (Backlog).
    assert previa.validos[0].status_id is None
    assert dict(previa.status_ignorados) == {"Aguardando cliente": 2}


def test_celula_vazia_nao_conta_como_situacao_desconhecida(sessao) -> None:
    tabela = _tabela(["Titulo", "Situacao"], [["X", None], ["Y", ""]])
    mapa = MapeamentoColunas(title="Titulo", status="Situacao")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert len(previa.validos) == 2
    assert previa.status_ignorados == {}


def test_sem_coluna_de_status_nada_muda(sessao) -> None:
    tabela = _tabela(["Titulo", "Situacao"], [["X", "Concluído"]])
    mapa = MapeamentoColunas(title="Titulo")

    previa = importacao_service.preparar(sessao, tabela, mapa)

    assert previa.validos[0].status_id is None


# --- Gravação ---------------------------------------------------------------


def test_executar_grava_o_card_na_coluna_da_situacao(sessao) -> None:
    tabela = _tabela(
        ["Titulo", "Situacao"], [["Andando", "Em andamento"], ["Pronta", "Concluído"]]
    )
    mapa = MapeamentoColunas(title="Titulo", status="Situacao")

    importacao_service.executar(
        sessao, nome_arquivo="obras.csv", tabela=tabela, mapa=mapa
    )

    colunas = _colunas(sessao)
    por_titulo = {t.title: t for t in ticket_service.listar_tickets(sessao)}
    assert por_titulo["Andando"].status_id == colunas["Em andamento"]
    assert por_titulo["Pronta"].status_id == colunas["Concluído"]
    # Entrar direto na coluna final marca a conclusão, como no card manual —
    # senão a demanda ficaria concluída sem data e fora do Analytics.
    assert por_titulo["Pronta"].completed_at is not None
    assert por_titulo["Andando"].completed_at is None


def test_cards_na_mesma_coluna_nao_disputam_posicao(sessao) -> None:
    tabela = _tabela(
        ["Titulo", "Situacao"],
        [["A", "Em andamento"], ["B", "Em andamento"], ["C", "Em andamento"]],
    )
    mapa = MapeamentoColunas(title="Titulo", status="Situacao")

    importacao_service.executar(sessao, nome_arquivo="x.csv", tabela=tabela, mapa=mapa)

    posicoes = sorted(t.position for t in ticket_service.listar_tickets(sessao))
    assert posicoes == [0, 1, 2]


# --- Valores distintos (o que a tela usa para montar o de/para) -------------


def test_valores_da_coluna_conta_e_ordena_por_frequencia() -> None:
    tabela = _tabela(
        ["Situacao"], [["Em obra"], ["Finalizada"], ["Em obra"], ["EM OBRA"], [None]]
    )

    valores, distintos = importacao_service.valores_da_coluna(tabela, "Situacao")

    # "EM OBRA" e "Em obra" são o mesmo valor; fica a primeira grafia vista.
    assert valores == [("Em obra", 3), ("Finalizada", 1)]
    assert distintos == 2


def test_valores_da_coluna_recusa_coluna_que_nao_existe() -> None:
    with pytest.raises(DadosInvalidos):
        importacao_service.valores_da_coluna(_tabela(["A"], [["x"]]), "Situacao")


def test_valores_da_coluna_corta_no_limite() -> None:
    tabela = _tabela(["Situacao"], [[f"valor {i}"] for i in range(10)])

    valores, distintos = importacao_service.valores_da_coluna(
        tabela, "Situacao", limite=3
    )

    assert len(valores) == 3
    # O total continua dizendo a verdade: a tela avisa que cortou.
    assert distintos == 10


# --- Rotas ------------------------------------------------------------------


CSV = "Titulo,Situacao\nUma,Em obra\nOutra,Concluído\n"


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _corpo(**extra) -> dict:
    conteudo = base64.b64encode(CSV.encode("utf-8")).decode("ascii")
    return {"nome": "obras.csv", "conteudo_b64": conteudo, **extra}


def test_rota_valores_exige_token(cliente) -> None:
    resposta = cliente.post("/api/importacoes/valores", json=_corpo(coluna="Situacao"))
    assert resposta.status_code == 401


def test_rota_valores_devolve_situacoes_e_colunas(cliente, token) -> None:
    resposta = cliente.post(
        "/api/importacoes/valores", json=_corpo(coluna="Situacao"), headers=_auth(token)
    )

    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["valores"] == [
        {"valor": "Em obra", "linhas": 1},
        {"valor": "Concluído", "linhas": 1},
    ]
    assert dados["distintos"] == 2
    # A tela precisa das colunas do quadro para montar os selects.
    assert "Concluído" in dados["colunas_kanban"]


def test_rota_valores_recusa_coluna_inexistente(cliente, token) -> None:
    resposta = cliente.post(
        "/api/importacoes/valores", json=_corpo(coluna="NaoExiste"), headers=_auth(token)
    )
    assert resposta.status_code == 400


def test_rota_previa_avisa_situacao_sem_coluna(cliente, token) -> None:
    corpo = _corpo(mapa={"title": "Titulo", "status": "Situacao"})

    resposta = cliente.post("/api/importacoes/previa", json=corpo, headers=_auth(token))

    assert resposta.status_code == 200
    assert resposta.json()["status_ignorados"] == [{"valor": "Em obra", "linhas": 1}]
