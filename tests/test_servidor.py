"""Servidor local: porta efêmera, subida e encerramento de verdade."""

from __future__ import annotations

import httpx
import pytest

from app.api import seguranca
from app.api.server import criar_app
from app.servidor import HOST, ServidorLocal
from app.core.exceptions import ConfiguracaoInvalida


@pytest.fixture
def servidor(config, token, fabrica_sessao):
    servidor = ServidorLocal(criar_app(config, token, fabrica_sessao))
    try:
        yield servidor
    finally:
        servidor.parar()


def test_porta_antes_de_iniciar_levanta(servidor) -> None:
    with pytest.raises(ConfiguracaoInvalida):
        _ = servidor.porta


def test_sobe_em_porta_efemera_e_responde(servidor, token) -> None:
    porta = servidor.iniciar()

    assert porta > 0
    assert servidor.porta == porta

    resposta = httpx.get(
        f"http://{HOST}:{porta}/api/health",
        headers={seguranca.CABECALHO: token},
        timeout=5,
    )
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "ok"


def test_escuta_apenas_no_loopback(servidor) -> None:
    """Porta aberta para a rede exporia as demandas na LAN."""
    servidor.iniciar()
    socket = servidor._servidor.servers[0].sockets[0]  # noqa: SLF001

    assert socket.getsockname()[0] == "127.0.0.1"


def test_parar_e_seguro_duas_vezes(servidor) -> None:
    servidor.iniciar()
    servidor.parar()
    servidor.parar()


def test_sobe_sem_console(
    config, token, fabrica_sessao, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sob pythonw.exe, sys.stdout e sys.stderr são None.

    O formatter colorido do uvicorn chama `sys.stdout.isatty()` ao montar a
    configuração de log dele, o que derrubava a aplicação antes de o servidor
    subir — com a janela já aberta e em branco, sem nada no log.
    """
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)

    servidor = ServidorLocal(criar_app(config, token, fabrica_sessao))
    try:
        assert servidor.iniciar() > 0
    finally:
        servidor.parar()
