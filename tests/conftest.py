"""Fixtures comuns.

Nenhum teste toca a pasta de dados real do usuário: `AIDM_DATA_DIR` aponta
para um diretório temporário em todos eles.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sqlalchemy.orm import Session, sessionmaker

from app.api import seguranca
from app.api.server import criar_app
from app.core import config as config_mod
from app.core.config import Configuracao
from app.database.migracao import preparar_banco


@pytest.fixture
def ambiente_limpo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isola a pasta de dados e zera as variáveis que a configuração lê."""
    dados = tmp_path / "dados"
    monkeypatch.setenv("AIDM_DATA_DIR", str(dados))
    monkeypatch.setenv("AIDM_LOG_LEVEL", "INFO")
    monkeypatch.setenv("AIDM_IA_HABILITADA", "false")
    monkeypatch.setenv("AIDM_GEMINI_API_KEY", "")
    monkeypatch.setenv("AIDM_GEMINI_MODELO", "")
    monkeypatch.setenv("AIDM_IA_MOTOR", "")
    monkeypatch.setenv("AIDM_IA_LOCAL_DIR", "")
    monkeypatch.setenv("AIDM_IA_LOCAL_MODELO", "")
    return dados


@pytest.fixture
def config(ambiente_limpo: Path) -> Configuracao:
    return config_mod.carregar()


@pytest.fixture
def token() -> str:
    return seguranca.gerar_token()


@pytest.fixture
def fabrica_sessao(config: Configuracao) -> sessionmaker[Session]:
    """Banco migrado e semeado num diretório temporário."""
    return preparar_banco(config)


@pytest.fixture
def sessao(fabrica_sessao: sessionmaker[Session]):
    """Uma sessão curta por teste."""
    with fabrica_sessao() as sessao:
        yield sessao


@pytest.fixture
def cliente(config: Configuracao, token: str, fabrica_sessao: sessionmaker[Session]):
    from fastapi.testclient import TestClient

    with TestClient(criar_app(config, token, fabrica_sessao)) as cliente:
        yield cliente
