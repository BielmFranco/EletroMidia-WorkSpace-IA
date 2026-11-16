"""Aplicação FastAPI servida em 127.0.0.1.

A interface é HTML/CSS/JS servido daqui. A página inicial só é entregue a
quem apresenta o token da sessão na URL, e as rotas `/api/*` exigem o mesmo
token no cabeçalho.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app import __version__
from app.api import seguranca
from app.core.config import Configuracao
from app.core.exceptions import ConfiguracaoInvalida
from app.database import models

log = logging.getLogger(__name__)

MARCADOR_TOKEN = "__API_TOKEN__"

# Nada de CDN: a aplicação precisa abrir sem internet. A política abaixo
# recusa qualquer origem externa e falha alto se alguém esquecer disso.
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)


def raiz_frontend() -> Path:
    """Pasta do frontend, tanto rodando do código quanto empacotado."""
    base_empacotada = getattr(sys, "_MEIPASS", None)
    if base_empacotada:
        return Path(base_empacotada) / "frontend"
    return Path(__file__).resolve().parents[2] / "frontend"


def criar_app(
    config: Configuracao,
    token: str,
    fabrica_sessao: sessionmaker[Session],
) -> FastAPI:
    """Monta a aplicação. `token` é o segredo desta execução."""
    frontend = raiz_frontend()
    index = frontend / "index.html"
    if not index.is_file():
        raise ConfiguracaoInvalida(f"Frontend não encontrado em {frontend}.")

    exigir_token = seguranca.criar_dependencia(token)

    app = FastAPI(
        title="AI Demand Manager",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    # A fábrica de sessões fica no estado do app; as rotas das próximas fases
    # abrem uma sessão curta por requisição a partir dela.
    app.state.fabrica_sessao = fabrica_sessao

    @app.middleware("http")
    async def cabecalhos_de_seguranca(request, call_next):
        resposta = await call_next(request)
        resposta.headers["Content-Security-Policy"] = CSP
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["Referrer-Policy"] = "no-referrer"
        return resposta

    api = APIRouter(prefix="/api", dependencies=[Depends(exigir_token)])

    @api.get("/health")
    async def health() -> dict:
        """Estado da aplicação. É o que a interface consulta ao abrir.

        Conta as colunas do Kanban: uma consulta real ao banco confirma, de
        ponta a ponta, que a migração e a semeadura funcionaram.
        """
        with fabrica_sessao() as sessao:
            colunas = sessao.scalar(
                select(func.count()).select_from(models.ColunaKanban)
            )
        return {
            "status": "ok",
            "versao": __version__,
            "ia_habilitada": config.ia_habilitada,
            "pasta_dados": str(config.caminhos.raiz),
            "colunas_kanban": colunas,
        }

    app.include_router(api)

    @app.get("/", response_class=HTMLResponse)
    async def pagina_inicial(k: str | None = Query(default=None)) -> HTMLResponse:
        if not seguranca.confere(token, k):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Abra a aplicação pelo atalho do AI Demand Manager.",
            )
        # O token entra na página num <meta>; o JavaScript o lê de lá e o envia
        # no cabeçalho de cada chamada.
        html = index.read_text(encoding="utf-8").replace(MARCADOR_TOKEN, token)
        return HTMLResponse(html)

    app.mount("/assets", StaticFiles(directory=frontend), name="assets")

    log.info("Aplicação montada. Frontend em %s", frontend)
    return app
