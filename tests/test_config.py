"""Configuração e caminhos de dados."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core import config as config_mod
from app.core.config import Caminhos
from app.core.exceptions import ConfiguracaoInvalida


def test_override_define_a_raiz(ambiente_limpo: Path) -> None:
    assert config_mod.raiz_dados() == ambiente_limpo.resolve()


def test_sem_override_usa_localappdata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AIDM_DATA_DIR", "")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\fulano\AppData\Local")

    assert config_mod.raiz_dados() == Path(
        r"C:\Users\fulano\AppData\Local"
    ) / config_mod.NOME_APP


def test_criar_monta_todas_as_pastas(tmp_path: Path) -> None:
    caminhos = Caminhos(raiz=tmp_path / "dados")
    caminhos.criar()

    for pasta in (
        caminhos.database,
        caminhos.imports,
        caminhos.backups,
        caminhos.logs,
        caminhos.config,
        caminhos.webview2,
    ):
        assert pasta.is_dir()


def test_criar_e_idempotente(tmp_path: Path) -> None:
    caminhos = Caminhos(raiz=tmp_path / "dados")
    caminhos.criar()
    caminhos.criar()  # não pode levantar

    assert caminhos.raiz.is_dir()


def test_banco_fica_dentro_de_database(tmp_path: Path) -> None:
    caminhos = Caminhos(raiz=tmp_path)

    assert caminhos.banco.parent == caminhos.database
    assert caminhos.banco.name == "ai_demand.db"


def test_nivel_de_log_invalido_e_recusado(
    ambiente_limpo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIDM_LOG_LEVEL", "VERBOSO")

    with pytest.raises(ConfiguracaoInvalida):
        config_mod.carregar()


def test_ia_sem_chave_fica_desligada(
    ambiente_limpo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Falha fechada: habilitar sem chave não liga a IA."""
    monkeypatch.setenv("AIDM_IA_HABILITADA", "true")
    monkeypatch.setenv("AIDM_GEMINI_API_KEY", "")

    assert config_mod.carregar().ia_habilitada is False


def test_ia_liga_com_chave(
    ambiente_limpo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIDM_IA_HABILITADA", "true")
    monkeypatch.setenv("AIDM_GEMINI_API_KEY", "chave-de-teste")

    assert config_mod.carregar().ia_habilitada is True


def test_ia_desligada_por_padrao(ambiente_limpo: Path) -> None:
    assert config_mod.carregar().ia_habilitada is False


def test_url_do_banco_aponta_para_o_arquivo(ambiente_limpo: Path) -> None:
    config = config_mod.carregar()

    assert config.url_banco.startswith("sqlite:///")
    assert config.url_banco.endswith("ai_demand.db")
