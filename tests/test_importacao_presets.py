"""Preset de importação: reconhecer o formato e mapear sozinho."""

from __future__ import annotations

import base64

from app.api import seguranca
from app.importacao import presets
from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.services import importacao_service, ticket_service

# Cabeçalhos no formato do relatório Status Obras (com extras que são ignorados).
CAB_STATUS_OBRAS = [
    "N° Obra",
    "Cod. Ponto",
    "Ponto",
    "Endereço",
    "Estado",
    "Manutenção dos Elevadores",
    "Status",
    "Prazo em Dias",
]


def test_reconhece_status_obras() -> None:
    resultado = presets.detectar(CAB_STATUS_OBRAS)

    assert resultado is not None
    nome, mapa = resultado
    assert nome == "Status Obras (Eletromidia)"
    assert mapa.title == "Ponto"
    assert mapa.external_id == "N° Obra"
    assert mapa.category == "Estado"
    assert mapa.assignee == "Manutenção dos Elevadores"


def test_deteccao_tolera_acento_e_variacao() -> None:
    # "Nº" (ordinal) e caixa diferente ainda batem.
    cab = ["Nº obra", "PONTO", "estado", "manutencao dos elevadores"]

    resultado = presets.detectar(cab)

    assert resultado is not None
    _, mapa = resultado
    assert mapa.title == "PONTO"
    assert mapa.external_id == "Nº obra"


def test_nao_reconhece_quando_falta_coluna() -> None:
    # Sem "Manutenção dos Elevadores" não é o formato esperado.
    cab = ["N° Obra", "Ponto", "Estado", "Outra"]

    assert presets.detectar(cab) is None


def test_planilha_generica_nao_bate() -> None:
    assert presets.detectar(["Titulo", "Prioridade", "Resp"]) is None


def test_importa_pelo_preset_cria_cards_peneirados(sessao) -> None:
    _, mapa = presets.detectar(CAB_STATUS_OBRAS)
    tabela = TabelaPlanilha(
        cabecalhos=CAB_STATUS_OBRAS,
        linhas=[
            ["14178", "7436", "Parque Cidade - Torre A", "Rua X", "DF",
             "ATLAS SCHINDLER", "Stand-by", "Vencido"],
            ["14179", "7437", "Parque Cidade - Torre B", "Rua X", "DF",
             "THYSSEN GROUP", "Stand-by", "Vencido"],
        ],
    )

    importacao = importacao_service.executar(
        sessao, nome_arquivo="status.xlsx", tabela=tabela, mapa=mapa
    )

    assert importacao.records_count == 2
    tickets = {t.title: t for t in ticket_service.listar_tickets(sessao)}
    a = tickets["Parque Cidade - Torre A"]
    assert a.external_id == "14178"      # Nº Obra, dedup
    assert a.category == "DF"            # Estado
    assert a.assignee == "ATLAS SCHINDLER"  # Manutenção dos Elevadores


def test_analise_devolve_preset(cliente, token) -> None:
    csv = "N° Obra,Ponto,Estado,Manutenção dos Elevadores\n1,Torre A,DF,ATLAS\n"
    corpo = {
        "nome": "status.csv",
        "conteudo_b64": base64.b64encode(csv.encode("utf-8")).decode("ascii"),
    }

    resposta = cliente.post(
        "/api/importacoes/analise",
        json=corpo,
        headers={seguranca.CABECALHO: token},
    )

    assert resposta.status_code == 200
    preset = resposta.json()["preset"]
    assert preset is not None
    assert preset["nome"] == "Status Obras (Eletromidia)"
    assert preset["mapa"]["title"] == "Ponto"


def test_analise_sem_preset_devolve_none(cliente, token) -> None:
    csv = "Titulo,Prioridade\nA,alta\n"
    corpo = {
        "nome": "qualquer.csv",
        "conteudo_b64": base64.b64encode(csv.encode("utf-8")).decode("ascii"),
    }

    resposta = cliente.post(
        "/api/importacoes/analise",
        json=corpo,
        headers={seguranca.CABECALHO: token},
    )

    assert resposta.json()["preset"] is None
