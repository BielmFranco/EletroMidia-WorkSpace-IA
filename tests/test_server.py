"""Rotas da API local e entrega da interface."""

from __future__ import annotations

from app.api import seguranca
from app.api.server import MARCADOR_TOKEN


def test_health_sem_token_e_recusado(cliente) -> None:
    assert cliente.get("/api/health").status_code == 401


def test_health_com_token_errado_e_recusado(cliente) -> None:
    resposta = cliente.get(
        "/api/health", headers={seguranca.CABECALHO: "token-errado"}
    )

    assert resposta.status_code == 401


def test_health_com_token_responde(cliente, token, config) -> None:
    resposta = cliente.get("/api/health", headers={seguranca.CABECALHO: token})

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["status"] == "ok"
    assert corpo["ia_habilitada"] is False
    assert corpo["pasta_dados"] == str(config.caminhos.raiz)


def test_pagina_inicial_sem_chave_e_recusada(cliente) -> None:
    assert cliente.get("/").status_code == 403


def test_pagina_inicial_com_chave_errada_e_recusada(cliente) -> None:
    assert cliente.get("/", params={"k": "chave-errada"}).status_code == 403


def test_pagina_inicial_entrega_o_html_com_o_token(cliente, token) -> None:
    resposta = cliente.get("/", params={seguranca.PARAMETRO_URL: token})

    assert resposta.status_code == 200
    assert token in resposta.text
    # O marcador tem de ser substituído, senão o JavaScript manda o literal.
    assert MARCADOR_TOKEN not in resposta.text


def test_resposta_traz_cabecalhos_de_seguranca(cliente, token) -> None:
    resposta = cliente.get("/", params={seguranca.PARAMETRO_URL: token})

    csp = resposta.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert resposta.headers["X-Content-Type-Options"] == "nosniff"


def test_assets_sao_servidos(cliente) -> None:
    assert cliente.get("/assets/css/app.css").status_code == 200
    assert cliente.get("/assets/js/app.js").status_code == 200


def test_documentacao_interativa_fica_fora_do_ar(cliente) -> None:
    """Sem /docs e sem openapi.json: nada descreve a API para quem sondar."""
    assert cliente.get("/docs").status_code == 404
    assert cliente.get("/openapi.json").status_code == 404
