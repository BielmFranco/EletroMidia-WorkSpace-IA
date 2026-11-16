"""Configuração do log.

O caso que importa aqui é o da aplicação rodando sem console (`pythonw.exe`,
e o executável empacotado da Fase 9): ali `sys.stderr` é None.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from app.core import logging as log_mod


@pytest.fixture
def log_reiniciavel(monkeypatch: pytest.MonkeyPatch):
    """Permite reconfigurar o log e devolve o logger raiz como estava."""
    raiz = logging.getLogger()
    handlers_originais = list(raiz.handlers)
    nivel_original = raiz.level

    monkeypatch.setattr(log_mod, "_configurado", False)
    raiz.handlers = []
    try:
        yield raiz
    finally:
        for handler in raiz.handlers:
            handler.close()
        raiz.handlers = handlers_originais
        raiz.setLevel(nivel_original)


def test_sem_stderr_nao_instala_handler_de_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, log_reiniciavel
) -> None:
    monkeypatch.setattr("sys.stderr", None)

    log_mod.configurar(tmp_path, "INFO")

    console = [
        h
        for h in log_reiniciavel.handlers
        if type(h) is logging.StreamHandler  # noqa: E721 — o de arquivo herda dele
    ]
    assert console == []


def test_sem_stderr_o_log_continua_gravando_em_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, log_reiniciavel
) -> None:
    """Era aqui que a aplicação morria: emitir sem console derrubava tudo."""
    monkeypatch.setattr("sys.stderr", None)
    arquivo = log_mod.configurar(tmp_path, "INFO")

    logging.getLogger("teste").info("mensagem sem console")

    for handler in log_reiniciavel.handlers:
        handler.flush()
    assert "mensagem sem console" in arquivo.read_text(encoding="utf-8")


def test_com_stderr_instala_console(
    tmp_path: Path, log_reiniciavel
) -> None:
    log_mod.configurar(tmp_path, "INFO")

    console = [
        h
        for h in log_reiniciavel.handlers
        if type(h) is logging.StreamHandler  # noqa: E721
    ]
    assert len(console) == 1


def test_devolve_o_caminho_do_arquivo(tmp_path: Path, log_reiniciavel) -> None:
    arquivo = log_mod.configurar(tmp_path, "INFO")

    assert arquivo == tmp_path / "app.log"
    assert arquivo.is_file()
