"""Preset de importação: reconhecer o formato e mapear sozinho."""

from __future__ import annotations

import base64

import pytest

from app.api import seguranca
from app.database.models import Prioridade
from app.importacao import normalizacao, presets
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
    "Ambiente",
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
    # "Estado" no relatório é a UF; o tipo de edificação vem de "Ambiente".
    # Confundir os dois punha PE/PR como categoria do card.
    assert mapa.state == "Estado"
    assert mapa.category == "Ambiente"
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
             "Edifícios Comerciais", "ATLAS SCHINDLER", "Stand-by", "Vencido"],
            ["14179", "7437", "Parque Cidade - Torre B", "Rua X", "DF",
             "Edifícios Comerciais", "THYSSEN GROUP", "Stand-by", "Vencido"],
        ],
    )

    importacao = importacao_service.executar(
        sessao, nome_arquivo="status.xlsx", tabela=tabela, mapa=mapa
    )

    assert importacao.records_count == 2
    tickets = {t.title: t for t in ticket_service.listar_tickets(sessao)}
    a = tickets["Parque Cidade - Torre A"]
    assert a.external_id == "14178"              # Nº Obra, dedup
    assert a.state == "DF"                       # Estado = UF
    assert a.category == "Edifícios Comerciais"  # Ambiente
    assert a.assignee == "ATLAS SCHINDLER"       # Manutenção dos Elevadores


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


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Vencido", Prioridade.CRITICA),
        ("Faltam menos de 15 dias", Prioridade.ALTA),
        ("Faltam menos de 30 dias", Prioridade.MEDIA),
        ("Faltam mais de 30 dias", Prioridade.BAIXA),
        ("qualquer coisa", None),  # fora do mapa -> None (usa padrão)
    ],
)
def test_prioridade_derivada(texto, esperado) -> None:
    assert normalizacao.prioridade_derivada(texto, presets.STATUS_OBRAS.priority_map) is esperado


def test_preset_traz_priority_map() -> None:
    _, mapa = presets.detectar(CAB_STATUS_OBRAS)

    assert mapa.priority == "Prazo em Dias"
    assert mapa.priority_map["vencido"] == "critica"


def test_importa_deriva_prioridade_do_prazo(sessao) -> None:
    _, mapa = presets.detectar(CAB_STATUS_OBRAS)
    tabela = TabelaPlanilha(
        cabecalhos=CAB_STATUS_OBRAS,
        linhas=[
            ["1", "10", "Torre A", "R", "DF", "Comercial", "ATLAS", "Stand-by", "Vencido"],
            ["2", "11", "Torre B", "R", "GO", "Comercial", "THYSSEN", "Stand-by", "Faltam menos de 15 dias"],
            ["3", "12", "Torre C", "R", "SP", "Comercial", "ONE", "Stand-by", "Faltam mais de 30 dias"],
            ["4", "13", "Torre D", "R", "RJ", "Comercial", "OTIS", "Stand-by", "sei la"],
        ],
    )

    importacao_service.executar(
        sessao, nome_arquivo="s.xlsx", tabela=tabela, mapa=mapa
    )

    por_titulo = {t.title: t for t in ticket_service.listar_tickets(sessao)}
    assert por_titulo["Torre A"].priority is Prioridade.CRITICA
    assert por_titulo["Torre B"].priority is Prioridade.ALTA
    assert por_titulo["Torre C"].priority is Prioridade.BAIXA
    # Valor fora do mapa cai no padrão, sem derrubar o card.
    assert por_titulo["Torre D"].priority is Prioridade.MEDIA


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
