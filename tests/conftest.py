"""Fixtures comuns.

Nenhum teste toca a pasta de dados real do usuário: `AIDM_DATA_DIR` aponta
para um diretório temporário em todos eles.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.api import seguranca
from app.api.server import criar_app
from app.core import config as config_mod
from app.core.config import Configuracao


@pytest.fixture
def ambiente_limpo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isola a pasta de dados e zera as variáveis que a configuração lê."""
    dados = tmp_path / "dados"
    monkeypatch.setenv("AIDM_DATA_DIR", str(dados))
    monkeypatch.setenv("AIDM_LOG_LEVEL", "INFO")
    monkeypatch.setenv("AIDM_IA_HABILITADA", "false")
    monkeypatch.setenv("AIDM_GEMINI_API_KEY", "")
    monkeypatch.setenv("AIDM_GEMINI_MODELO", "")
    return dados


@pytest.fixture
def config(ambiente_limpo: Path) -> Configuracao:
    return config_mod.carregar()


@pytest.fixture
def token() -> str:
    return seguranca.gerar_token()


@pytest.fixture
def cliente(config: Configuracao, token: str):
    from fastapi.testclient import TestClient

    with TestClient(criar_app(config, token)) as cliente:
        yield cliente
