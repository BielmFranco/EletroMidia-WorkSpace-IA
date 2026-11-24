#!/usr/bin/env python
"""Gera o instalador Windows (setup.exe) do AI Demand Manager com Inno Setup.

Fluxo:
    python build.py            # 1) gera dist\\AI Demand Manager\\ (PyInstaller)
    python build_installer.py  # 2) embrulha num instalador (Inno Setup)

O resultado fica em `dist\\AIDemandManager-Setup-*.exe`. Precisa do Inno Setup
instalado (o compilador ISCC.exe). Se não achar, mostra como instalar e para.
O instalador instala por usuário (sem admin) e não toca nos dados em
%LOCALAPPDATA% — ver installer.iss.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ISS = RAIZ / "installer.iss"
DIST_APP = RAIZ / "dist" / "AI Demand Manager"

# Locais padrão do compilador do Inno Setup quando não está no PATH. Inclui a
# instalação por usuário (winget --scope user), que fica em %LOCALAPPDATA%.
_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
CAMINHOS_ISCC = (
    r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    r"C:\Program Files\Inno Setup 6\ISCC.exe",
    str(Path(_LOCALAPPDATA) / "Programs" / "Inno Setup 6" / "ISCC.exe"),
)


def achar_iscc() -> str | None:
    no_path = shutil.which("iscc") or shutil.which("ISCC")
    if no_path:
        return no_path
    for caminho in CAMINHOS_ISCC:
        if Path(caminho).exists():
            return caminho
    return None


def main() -> int:
    if not DIST_APP.exists():
        print(
            f"Não achei {DIST_APP}.\n"
            "Rode primeiro:  python build.py",
            file=sys.stderr,
        )
        return 2

    iscc = achar_iscc()
    if iscc is None:
        print(
            "Inno Setup (ISCC.exe) não encontrado.\n"
            "Instale o compilador e rode de novo:\n"
            "  winget install --id JRSoftware.InnoSetup\n"
            "ou baixe em https://jrsoftware.org/isdl.php",
            file=sys.stderr,
        )
        return 3

    print(f"Compilando o instalador com: {iscc}", flush=True)
    return subprocess.call([iscc, str(ISS)], cwd=RAIZ)


if __name__ == "__main__":
    raise SystemExit(main())
