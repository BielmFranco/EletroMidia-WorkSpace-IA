"""Configuração e caminhos de dados.

Os dados do usuário (banco, planilhas importadas, backups e logs) vivem fora
da pasta da aplicação, em %LOCALAPPDATA%. Isso é o que permite reinstalar ou
atualizar o executável sem apagar nada do que o usuário já tem.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from app.core.exceptions import ConfiguracaoInvalida

NOME_APP = "AI-Demand-Manager"

_NIVEIS_LOG = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


@dataclass(frozen=True)
class Caminhos:
    """Pastas de dados do usuário, todas sob uma raiz única."""

    raiz: Path

    @property
    def database(self) -> Path:
        return self.raiz / "database"

    @property
    def imports(self) -> Path:
        return self.raiz / "imports"

    @property
    def backups(self) -> Path:
        return self.raiz / "backups"

    @property
    def logs(self) -> Path:
        return self.raiz / "logs"

    @property
    def config(self) -> Path:
        return self.raiz / "config"

    @property
    def webview2(self) -> Path:
        """Perfil do navegador embutido.

        Sem caminho fixo, o pywebview cria um perfil descartável em %TEMP% a
        cada execução e tenta apagá-lo ao sair: inicialização mais lenta, lixo
        acumulado quando o app não encerra limpo e, com perfis concorrentes,
        o WebView2 chega a abortar a inicialização e a janela abre em branco.
        """
        return self.raiz / "webview2"

    @property
    def banco(self) -> Path:
        return self.database / "ai_demand.db"

    def criar(self) -> None:
        """Cria as pastas que ainda não existem. Idempotente."""
        for pasta in (
            self.raiz,
            self.database,
            self.imports,
            self.backups,
            self.logs,
            self.config,
            self.webview2,
        ):
            try:
                pasta.mkdir(parents=True, exist_ok=True)
            except OSError as erro:
                raise ConfiguracaoInvalida(
                    f"Não foi possível criar a pasta de dados {pasta}: {erro.strerror}"
                ) from erro


@dataclass(frozen=True)
class Configuracao:
    """Opções lidas do ambiente, já validadas."""

    caminhos: Caminhos
    nivel_log: str
    ia_habilitada: bool
    gemini_api_key: str | None
    gemini_modelo: str | None

    @property
    def url_banco(self) -> str:
        return f"sqlite:///{self.caminhos.banco}"


def raiz_dados() -> Path:
    """Raiz dos dados do usuário.

    `AIDM_DATA_DIR` existe para desenvolvimento e testes; em uso normal fica
    vazia e o destino é %LOCALAPPDATA%.
    """
    override = os.getenv("AIDM_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()

    local_appdata = os.getenv("LOCALAPPDATA", "").strip()
    if local_appdata:
        return Path(local_appdata) / NOME_APP

    # Fora do Windows (ou com LOCALAPPDATA ausente) o home resolve o caso.
    return Path.home() / f".{NOME_APP.lower()}"


def _booleano(valor: str | None, *, padrao: bool = False) -> bool:
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


def carregar(*, criar_pastas: bool = True) -> Configuracao:
    """Lê o ambiente (incluindo um .env ao lado do projeto) e monta a configuração."""
    load_dotenv(override=False)

    caminhos = Caminhos(raiz=raiz_dados())
    if criar_pastas:
        caminhos.criar()

    nivel = os.getenv("AIDM_LOG_LEVEL", "INFO").strip().upper() or "INFO"
    if nivel not in _NIVEIS_LOG:
        raise ConfiguracaoInvalida(
            f"AIDM_LOG_LEVEL inválido: {nivel!r}. Use um de {sorted(_NIVEIS_LOG)}."
        )

    ia_habilitada = _booleano(os.getenv("AIDM_IA_HABILITADA"), padrao=False)
    chave = os.getenv("AIDM_GEMINI_API_KEY", "").strip() or None
    modelo = os.getenv("AIDM_GEMINI_MODELO", "").strip() or None

    # Falha fechada: sem chave não há IA, mesmo que a variável diga o contrário.
    if ia_habilitada and not chave:
        ia_habilitada = False

    return Configuracao(
        caminhos=caminhos,
        nivel_log=nivel,
        ia_habilitada=ia_habilitada,
        gemini_api_key=chave,
        gemini_modelo=modelo,
    )
