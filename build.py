#!/usr/bin/env python
"""Empacota o AI Demand Manager num executável Windows com PyInstaller.

Gera `dist/AI Demand Manager/` (modo one-dir). O app resolve o frontend e as
migrações por `sys._MEIPASS`, então os dois são embutidos aqui. Os dados do
usuário vivem em `%LOCALAPPDATA%\\AI-Demand-Manager` e NUNCA são tocados pelo
build — empacotar não encosta neles.

A interface e compilada (Svelte + Vite) e o resultado fica versionado em
`frontend/dist`, para empacotar nao exigir Node. Se o fonte da interface for
mais novo que o build, este script para e manda rodar `npm run build` — sem
isso o instalador sairia com a tela antiga dentro, sem nenhum aviso.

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


def conferir_interface() -> str | None:
    """Devolve a razao para parar, ou None quando o build da interface serve.

    Nao roda `npm` sozinho: a maquina que empacota pode nao ter Node, e e por
    isso que o build vai versionado. Aqui so se confere que ele existe e que
    nao ficou para tras do fonte.
    """
    build = RAIZ / "frontend" / "dist" / "index.html"
    if not build.is_file():
        return (
            "A interface nao foi compilada: falta frontend/dist/index.html.\n"
            "Rode, dentro de frontend/: npm install && npm run build"
        )

    feito_em = build.stat().st_mtime
    fontes = [
        *(RAIZ / "frontend" / "src").rglob("*"),
        RAIZ / "frontend" / "index.html",
        RAIZ / "frontend" / "vite.config.js",
        RAIZ / "frontend" / "package.json",
    ]
    novos = [f for f in fontes if f.is_file() and f.stat().st_mtime > feito_em]
    if novos:
        exemplo = novos[0].relative_to(RAIZ)
        return (
            f"O fonte da interface mudou depois do ultimo build ({exemplo}).\n"
            "Rode, dentro de frontend/: npm run build"
        )
    return None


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
        _add_data("frontend/dist", "frontend"),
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
    problema = conferir_interface()
    if problema:
        print(problema, file=sys.stderr)
        return 1
    return construir(args.sem_ia)


if __name__ == "__main__":
    raise SystemExit(main())
