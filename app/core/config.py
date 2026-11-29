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

    @property
    def ia_local(self) -> Path:
        """Pacote do modelo local: `llama/llama-server.exe` e `modelos/*.gguf`.

        Fica com os dados, não com o programa: são gigabytes que não podem ir
        no instalador nem sumir quando o app é atualizado. Não é criada aqui —
        a pasta só existe quando alguém copia o pacote para ela.
        """
        return self.raiz / "ia-local"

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


MOTORES_IA = ("desligado", "local", "gemini")


@dataclass(frozen=True)
class Configuracao:
    """Opções lidas do ambiente, já validadas."""

    caminhos: Caminhos
    nivel_log: str
    ia_habilitada: bool
    gemini_api_key: str | None
    gemini_modelo: str | None
    # Quem responde no Consultor: "local" (llama.cpp nesta máquina, nada sai
    # daqui), "gemini" (API do Google) ou "desligado".
    ia_motor: str = "desligado"
    # Pasta do pacote local e, opcionalmente, o arquivo .gguf escolhido à mão.
    ia_local_dir: Path | None = None
    ia_local_modelo: str | None = None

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

    chave = os.getenv("AIDM_GEMINI_API_KEY", "").strip() or None
    modelo = os.getenv("AIDM_GEMINI_MODELO", "").strip() or None
    local_dir_txt = os.getenv("AIDM_IA_LOCAL_DIR", "").strip()
    local_dir = (
        Path(local_dir_txt).expanduser().resolve() if local_dir_txt else caminhos.ia_local
    )
    local_modelo = os.getenv("AIDM_IA_LOCAL_MODELO", "").strip() or None

    motor = escolher_motor(
        pedido=os.getenv("AIDM_IA_MOTOR"),
        gemini_ligado=_booleano(os.getenv("AIDM_IA_HABILITADA"), padrao=False),
        chave=chave,
        local_pronto=pacote_local_pronto(local_dir),
    )

    return Configuracao(
        caminhos=caminhos,
        nivel_log=nivel,
        ia_habilitada=motor != "desligado",
        gemini_api_key=chave,
        gemini_modelo=modelo,
        ia_motor=motor,
        ia_local_dir=local_dir,
        ia_local_modelo=local_modelo,
    )


def pacote_local_pronto(pasta: Path) -> bool:
    """O pacote local está completo: o servidor e pelo menos um modelo."""
    try:
        return (pasta / "llama" / "llama-server.exe").is_file() and any(
            (pasta / "modelos").glob("*.gguf")
        )
    except OSError:
        return False


def escolher_motor(
    *, pedido: str | None, gemini_ligado: bool, chave: str | None, local_pronto: bool
) -> str:
    """Decide quem responde no Consultor. Falha fechada em todos os caminhos.

    - Pedido explícito (`AIDM_IA_MOTOR`) vale, mas só se o motor puder rodar:
      "gemini" sem chave e "local" sem o pacote viram "desligado".
    - Sem pedido: o jeito antigo (`AIDM_IA_HABILITADA=true` + chave) continua
      ligando o Gemini; senão, o pacote local presente liga o local — ele não
      manda nada para fora, então ligar sozinho não quebra a regra 1.
    - O Gemini nunca entra como reserva automática do local: trocar de motor
      sem o usuário saber mandaria dados para fora calado.
    """
    pedido = (pedido or "").strip().lower()
    if pedido:
        if pedido not in MOTORES_IA:
            raise ConfiguracaoInvalida(
                f"AIDM_IA_MOTOR inválido: {pedido!r}. Use um de {list(MOTORES_IA)}."
            )
        if pedido == "gemini":
            return "gemini" if chave else "desligado"
        if pedido == "local":
            return "local" if local_pronto else "desligado"
        return "desligado"

    if gemini_ligado and chave:
        return "gemini"
    if local_pronto:
        return "local"
    return "desligado"
