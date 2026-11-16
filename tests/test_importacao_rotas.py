"""Rotas de importação: análise, prévia e gravação, todas sob token."""

from __future__ import annotations

import base64

from app.api import seguranca


def _b64(texto: str) -> str:
    return base64.b64encode(texto.encode("utf-8")).decode("ascii")


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


CSV = "Titulo,Prioridade,Ext\nTrocar lampada,alta,ID-1\nRevisar contrato,media,ID-2\n"


def test_rotas_exigem_token(cliente) -> None:
    corpo = {"nome": "x.csv", "conteudo_b64": _b64(CSV)}
    assert cliente.post("/api/importacoes/analise", json=corpo).status_code == 401


def test_analise_devolve_cabecalhos(cliente, token) -> None:
    corpo = {"nome": "demandas.csv", "conteudo_b64": _b64(CSV)}

    resposta = cliente.post("/api/importacoes/analise", json=corpo, headers=_auth(token))

    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["cabecalhos"] == ["Titulo", "Prioridade", "Ext"]
    assert dados["total_linhas"] == 2
    assert len(dados["amostra"]) == 2


def test_previa_nao_grava(cliente, token) -> None:
    corpo = {
        "nome": "demandas.csv",
        "conteudo_b64": _b64(CSV),
        "mapa": {"title": "Titulo", "priority": "Prioridade", "external_id": "Ext"},
    }

    resposta = cliente.post("/api/importacoes/previa", json=corpo, headers=_auth(token))

    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["validos"] == 2
    assert dados["status"] == "concluida"

    # Confirma que a prévia não gravou: o health começa com 0 tickets e segue
    # sem rota de listagem, então repetir a prévia dá o mesmo resultado.
    repetida = cliente.post("/api/importacoes/previa", json=corpo, headers=_auth(token))
    assert repetida.json()["validos"] == 2


def test_importar_grava_e_depois_vira_duplicata(cliente, token) -> None:
    corpo = {
        "nome": "demandas.csv",
        "conteudo_b64": _b64(CSV),
        "mapa": {"title": "Titulo", "priority": "Prioridade", "external_id": "Ext"},
    }

    primeira = cliente.post("/api/importacoes", json=corpo, headers=_auth(token))
    assert primeira.status_code == 201
    assert primeira.json()["criados"] == 2
    assert primeira.json()["status"] == "concluida"

    # Reimportar o mesmo arquivo não duplica: tudo vira duplicata.
    segunda = cliente.post("/api/importacoes", json=corpo, headers=_auth(token))
    assert segunda.status_code == 201
    assert segunda.json()["criados"] == 0
    assert segunda.json()["status"] == "erro"


def test_arquivo_invalido_vira_400(cliente, token) -> None:
    corpo = {"nome": "x.pdf", "conteudo_b64": _b64("qualquer")}

    resposta = cliente.post("/api/importacoes/analise", json=corpo, headers=_auth(token))

    assert resposta.status_code == 400


def test_mapa_para_coluna_inexistente_vira_400(cliente, token) -> None:
    corpo = {
        "nome": "demandas.csv",
        "conteudo_b64": _b64(CSV),
        "mapa": {"title": "Titulo", "assignee": "NaoExiste"},
    }

    resposta = cliente.post("/api/importacoes/previa", json=corpo, headers=_auth(token))

    assert resposta.status_code == 400
