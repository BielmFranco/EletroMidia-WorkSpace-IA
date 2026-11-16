"""Servidor HTTP local em thread, com porta efêmera.

A porta é escolhida pelo sistema (`port=0`) e lida do socket já aberto. Porta
fixa colidiria com outro programa e seria um alvo previsível para qualquer
processo da máquina.
"""

from __future__ import annotations

import logging
import threading
import time

import uvicorn
from fastapi import FastAPI

from app.core.exceptions import ConfiguracaoInvalida

log = logging.getLogger(__name__)

HOST = "127.0.0.1"


class ServidorLocal:
    """Roda a API numa thread de fundo e expõe a porta efetivamente usada."""

    def __init__(self, app: FastAPI, *, host: str = HOST) -> None:
        config = uvicorn.Config(
            app,
            host=host,
            port=0,
            log_level="warning",
            access_log=False,
            # Sem log_config=None, o uvicorn instala os próprios handlers e o
            # formatter colorido dele faz `sys.stdout.isatty()`. Sob
            # pythonw.exe (e no executável empacotado) sys.stdout é None, o
            # que derruba a aplicação antes de o servidor subir. O log já está
            # configurado em app.core.logging; os loggers do uvicorn propagam
            # para lá.
            log_config=None,
        )
        self._servidor = uvicorn.Server(config)
        self._thread: threading.Thread | None = None
        self._porta: int | None = None

    @property
    def porta(self) -> int:
        if self._porta is None:
            raise ConfiguracaoInvalida("O servidor local ainda não foi iniciado.")
        return self._porta

    def _ler_porta(self) -> int | None:
        for servidor in getattr(self._servidor, "servers", []):
            for socket in servidor.sockets:
                return int(socket.getsockname()[1])
        return None

    def iniciar(self, *, timeout: float = 15.0) -> int:
        """Sobe o servidor e devolve a porta. Levanta se não subir a tempo."""
        self._thread = threading.Thread(
            target=self._servidor.run, name="aidm-http", daemon=True
        )
        self._thread.start()

        limite = time.monotonic() + timeout
        while time.monotonic() < limite:
            if self._servidor.started:
                porta = self._ler_porta()
                if porta:
                    self._porta = porta
                    log.info("Servidor local em http://%s:%s", HOST, porta)
                    return porta
            if not self._thread.is_alive():
                raise ConfiguracaoInvalida(
                    "O servidor local encerrou antes de aceitar conexões. "
                    "Veja o log da aplicação."
                )
            time.sleep(0.02)

        raise ConfiguracaoInvalida(
            f"O servidor local não respondeu em {timeout:.0f}s."
        )

    def parar(self, *, timeout: float = 5.0) -> None:
        """Pede encerramento e espera a thread sair. Seguro chamar duas vezes."""
        self._servidor.should_exit = True
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)
            if self._thread.is_alive():
                log.warning("Servidor local não encerrou em %.0fs.", timeout)
