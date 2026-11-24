#!/usr/bin/env python
"""Empacota o AI Demand Manager num executável Windows com PyInstaller.

Gera `dist/AI Demand Manager/` (modo one-dir). O app resolve o frontend e as
migrações por `sys._MEIPASS`, então os dois são embutidos aqui. Os dados do
usuário vivem em `%LOCALAPPDATA%\\AI-Demand-Manager` e NUNCA são tocados pelo
build — empacotar não encosta neles.

Uso:
    python build.py            # build completo (inclui o assistente Gemini)
    python build.py --sem-ia   # pula o google-genai (build menor, sem IA)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
NOME = "AI Demand Manager"


def _add_data(origem: str, destino: str) -> str:
    """Par origem;destino do --add-data (no Windows o separador é ';')."""
    return f"{RAIZ / origem};{destino}"


def construir(sem_ia: bool) -> int:
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        # Sem console: o app é uma janela. server/logging já tratam stdout None.
        "--windowed",
        "--name",
        NOME,
        # Frontend e migrações entram como dados; o código os acha via _MEIPASS.
        "--add-data",
        _add_data("frontend", "frontend"),
        "--add-data",
        _add_data("app/database/migrations", "app/database/migrations"),
        # pywebview + pythonnet (WebView2 via WinForms) precisam dos backends e
        # das DLLs do runtime .NET; collect-all garante que venham junto.
        "--collect-all",
        "webview",
        "--collect-all",
        "pythonnet",
        "--collect-all",
        "clr_loader",
        # uvicorn e alembic carregam módulos por nome em tempo de execução.
        "--collect-all",
        "uvicorn",
        "--collect-all",
        "alembic",
        "--hidden-import",
        "clr",
    ]
    if not sem_ia:
        # O assistente importa google-genai só quando ligado; mesmo assim o
        # pacote e seus metadados precisam estar embutidos para funcionar.
        args += [
            "--collect-all",
            "google.genai",
            "--copy-metadata",
            "google-genai",
        ]
    args.append(str(RAIZ / "app" / "main.py"))

    print("Executando:", " ".join(args), flush=True)
    return subprocess.call(args, cwd=RAIZ)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sem-ia",
        action="store_true",
        help="não embute o google-genai (build menor, assistente indisponível)",
    )
    args = parser.parse_args()
    return construir(args.sem_ia)


if __name__ == "__main__":
    raise SystemExit(main())
