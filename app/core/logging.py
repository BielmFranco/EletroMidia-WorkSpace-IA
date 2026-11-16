"""Log local em arquivo rotativo.

O console do Windows erra acentos no stdout; o arquivo é gravado em UTF-8 e
é ele que vale na hora de investigar um problema.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FORMATO = "%(asctime)s %(levelname)-8s %(name)s | %(message)s"
_MAX_BYTES = 2 * 1024 * 1024
_BACKUPS = 5

_configurado = False


def configurar(pasta_logs: Path, nivel: str = "INFO") -> Path:
    """Liga o log da aplicação e devolve o arquivo em uso. Idempotente."""
    global _configurado

    arquivo = pasta_logs / "app.log"
    if _configurado:
        return arquivo

    raiz = logging.getLogger()
    raiz.setLevel(nivel)

    arquivo_handler = RotatingFileHandler(
        arquivo, maxBytes=_MAX_BYTES, backupCount=_BACKUPS, encoding="utf-8"
    )
    arquivo_handler.setFormatter(logging.Formatter(_FORMATO))
    raiz.addHandler(arquivo_handler)

    # Sob pythonw.exe — e no executável empacotado sem console — sys.stderr é
    # None. Um StreamHandler apontado para None quebra na primeira emissão e
    # derruba a aplicação inteira. Sem console, o arquivo já é o canal de log.
    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter(_FORMATO))
        raiz.addHandler(console)

    _configurado = True
    return arquivo
