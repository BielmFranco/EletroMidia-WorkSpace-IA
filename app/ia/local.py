"""Motor local: um modelo aberto rodando nesta máquina pelo llama.cpp.

Nada sai do computador. O app liga o `llama-server.exe` do pacote local como
processo filho, só no 127.0.0.1, numa porta livre e com uma chave própria por
execução — o mesmo cuidado da API do app: ficar no loopback não basta, outro
programa da máquina alcançaria a porta.

O pacote não vem no instalador (são gigabytes). Ele mora em
`%LOCALAPPDATA%\\AI-Demand-Manager\\ia-local\\`:

    ia-local\\llama\\llama-server.exe   (zip "win-cpu-x64" do llama.cpp)
    ia-local\\modelos\\*.gguf            (um ou mais modelos)

Com mais de um modelo, o app escolhe o maior que cabe na memória livre: num
PC de 8 GB com muita coisa aberta, o de 4B não cabe e o de 2B entra.

O servidor só sobe na primeira pergunta (ou quando a tela do Consultor abre e
pede para aquecer) e morre junto com o app: o processo entra num Job Object do
Windows que o encerra mesmo se o app cair sem passar pelo `atexit`.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.core.config import Configuracao
from app.core.exceptions import ConfiguracaoInvalida
from app.ia.modelo import INSTRUCAO, ChamadaFerramenta, RespostaModelo

log = logging.getLogger(__name__)

# Janela de contexto. As consultas devolvem pouco texto (a busca é limitada a
# 10 demandas); 8k cobre a conversa e não estoura a memória num PC de 8 GB.
CONTEXTO = 8192
# Primeira carga do modelo do disco para a memória, só com o processador.
ESPERA_SUBIR = 180
# Uma resposta. Modelo pequeno no processador leva segundos, não minutos;
# passar disso é travamento.
ESPERA_RESPOSTA = 240
# Folga além do tamanho do arquivo: cache de contexto (8k) e o próprio servidor.
# Medição real do Qwen3.5-4B (2,7 GB) chegou a 4,97 GB de pico (~2,2 GB acima
# do arquivo); 2,4 GB de folga evita escolher o 4B num PC de 8 GB apertado.
FOLGA_MEMORIA = 2400 * 1024 * 1024


def memoria_livre() -> int | None:
    """Memória física disponível agora, em bytes. None se não der para saber."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    estado = MEMORYSTATUSEX()
    estado.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)):
        return None
    return int(estado.ullAvailPhys)


def escolher_modelo(
    pasta_modelos: Path, *, pedido: str | None = None, livre: int | None = None
) -> Path:
    """O .gguf que vai rodar.

    Pedido explícito vale se existir. Senão, o maior que cabe na memória livre
    (tamanho do arquivo + folga); se nenhum couber, o menor — melhor lento que
    nenhum. Sem saber a memória livre, o maior.
    """
    modelos = sorted(pasta_modelos.glob("*.gguf"), key=lambda m: m.stat().st_size)
    if not modelos:
        raise ConfiguracaoInvalida(f"Nenhum modelo .gguf em {pasta_modelos}.")
    if pedido:
        escolhido = pasta_modelos / pedido
        if not escolhido.is_file():
            raise ConfiguracaoInvalida(
                f"Modelo pedido não encontrado: {pedido}. "
                f"Disponíveis: {', '.join(m.name for m in modelos)}."
            )
        return escolhido
    if livre is None:
        return modelos[-1]
    cabem = [m for m in modelos if m.stat().st_size + FOLGA_MEMORIA <= livre]
    return cabem[-1] if cabem else modelos[0]


def nome_amigavel(arquivo: Path) -> str:
    """"Qwen3.5-4B-Q4_K_M.gguf" → "Qwen3.5-4B": o que a tela mostra."""
    nome = arquivo.stem
    for sufixo in ("-Q4_K_M", "-Q4_K_S", "-Q5_K_M", "-Q8_0", "-Q6_K", "-Q4_0"):
        if nome.upper().endswith(sufixo.upper()):
            return nome[: -len(sufixo)]
    return nome


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _prender_ao_app(processo: subprocess.Popen) -> None:
    """Põe o processo num Job Object que o mata quando o app termina.

    Sem isto, um app encerrado pelo Gerenciador de Tarefas deixaria o
    llama-server vivo, segurando gigabytes de memória até reiniciar o PC.
    Melhor esforço: falhar aqui só deixa o `atexit` como única garantia.
    """
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return

        class BASIC(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
            )]

        class EXTENDED(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC),
                ("IoInfo", IO),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        KILL_ON_JOB_CLOSE = 0x2000
        info = EXTENDED()
        info.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)
        ):
            return
        # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        handle = kernel32.OpenProcess(0x0100 | 0x0001, False, processo.pid)
        if handle:
            kernel32.AssignProcessToJobObject(job, handle)
            kernel32.CloseHandle(handle)
        # O handle do job fica aberto de propósito até o app terminar: é o
        # fechamento dele (pelo Windows, na saída do processo) que mata o filho.
    except Exception:  # pragma: no cover - depende do Windows
        log.warning("Não foi possível prender o servidor local ao app", exc_info=True)


class ServidorLlama:
    """O processo `llama-server.exe`: sobe sob demanda, uma vez só."""

    def __init__(self, pasta: Path, modelo: Path) -> None:
        self.executavel = pasta / "llama" / "llama-server.exe"
        self.modelo = modelo
        self.chave = secrets.token_urlsafe(24)
        self.porta: int | None = None
        self._processo: subprocess.Popen | None = None
        self._trava = threading.Lock()
        self._pronto = False
        atexit.register(self.parar)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.porta}"

    @property
    def pronto(self) -> bool:
        return self._pronto and self._processo is not None and self._processo.poll() is None

    def garantir(self) -> None:
        """Sobe o servidor se ainda não estiver no ar e espera ficar pronto."""
        with self._trava:
            if self.pronto:
                return
            if not self.executavel.is_file():
                raise ConfiguracaoInvalida(
                    f"Servidor do modelo local não encontrado em {self.executavel}."
                )
            self._parar_sem_trava()
            self.porta = _porta_livre()
            argumentos = [
                str(self.executavel),
                "-m", str(self.modelo),
                "--host", "127.0.0.1",
                "--port", str(self.porta),
                "--api-key", self.chave,
                "-c", str(CONTEXTO),
                # Modelo de chat com o template do próprio GGUF: é o que faz a
                # chamada de ferramentas funcionar no llama-server.
                "--jinja",
                "--no-webui",
                # Um usuário, um atendimento: com vários, o servidor espalha os
                # pedidos e pode não reaproveitar as instruções já lidas.
                "-np", "1",
            ]
            log.info("Subindo o modelo local %s", self.modelo.name)
            self._processo = subprocess.Popen(
                argumentos,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                cwd=str(self.executavel.parent),
            )
            _prender_ao_app(self._processo)

            limite = time.monotonic() + ESPERA_SUBIR
            while time.monotonic() < limite:
                if self._processo.poll() is not None:
                    raise ConfiguracaoInvalida(
                        "O modelo local não conseguiu iniciar. Pode faltar memória "
                        "ou o antivírus pode ter bloqueado o llama-server.exe."
                    )
                if self._saudavel():
                    self._pronto = True
                    log.info("Modelo local pronto na porta %s", self.porta)
                    return
                time.sleep(0.5)
            self._parar_sem_trava()
            raise ConfiguracaoInvalida("O modelo local demorou demais para carregar.")

    def _saudavel(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=2) as r:
                return r.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def parar(self) -> None:
        with self._trava:
            self._parar_sem_trava()

    def _parar_sem_trava(self) -> None:
        self._pronto = False
        processo, self._processo = self._processo, None
        if processo is not None and processo.poll() is None:
            processo.terminate()
            try:
                processo.wait(timeout=5)
            except subprocess.TimeoutExpired:
                processo.kill()


def para_mensagens(historico: list[dict]) -> list[dict]:
    """Histórico do loop (formato próprio) → mensagens no formato OpenAI.

    O loop não guarda id de chamada; aqui eles são gerados em ordem: cada
    resultado de ferramenta responde à próxima chamada pendente do turno.
    """
    mensagens: list[dict] = [{"role": "system", "content": INSTRUCAO}]
    pendentes: list[str] = []
    contador = 0
    for item in historico:
        papel = item["papel"]
        if papel == "usuario":
            mensagens.append({"role": "user", "content": item["texto"]})
        elif papel == "assistente" and item.get("chamadas"):
            chamadas = []
            pendentes = []
            for c in item["chamadas"]:
                contador += 1
                ident = f"chamada_{contador}"
                pendentes.append(ident)
                chamadas.append(
                    {
                        "id": ident,
                        "type": "function",
                        "function": {
                            "name": c["nome"],
                            "arguments": json.dumps(c["argumentos"] or {}, ensure_ascii=False),
                        },
                    }
                )
            mensagens.append({"role": "assistant", "content": None, "tool_calls": chamadas})
        elif papel == "assistente":
            mensagens.append({"role": "assistant", "content": item.get("texto") or ""})
        elif papel == "ferramenta":
            ident = pendentes.pop(0) if pendentes else f"chamada_{contador}"
            mensagens.append(
                {
                    "role": "tool",
                    "tool_call_id": ident,
                    "content": json.dumps(item.get("resultado_modelo", item["resultado"]), ensure_ascii=False, default=str),
                }
            )
    return mensagens


def ler_resposta(corpo: dict) -> RespostaModelo:
    """Resposta do llama-server → RespostaModelo. Argumento malformado vira {}.

    O texto do modelo é dado não confiável: argumentos que não são JSON de
    objeto são descartados, e quem valida o resto é a própria ferramenta.
    """
    escolhas = corpo.get("choices") or []
    if not escolhas:
        return RespostaModelo(texto=None)
    mensagem = escolhas[0].get("message") or {}
    chamadas: list[ChamadaFerramenta] = []
    for c in mensagem.get("tool_calls") or []:
        funcao = c.get("function") or {}
        nome = funcao.get("name")
        if not nome:
            continue
        bruto = funcao.get("arguments")
        try:
            argumentos = json.loads(bruto) if isinstance(bruto, str) and bruto.strip() else (bruto or {})
        except json.JSONDecodeError:
            argumentos = {}
        if not isinstance(argumentos, dict):
            argumentos = {}
        chamadas.append(ChamadaFerramenta(nome, argumentos))
    texto = mensagem.get("content")
    return RespostaModelo(texto=texto.strip() if isinstance(texto, str) and texto.strip() else None, chamadas=chamadas)


class ModeloLocal:
    """Adaptador do llama-server para o protocolo `ModeloIA`."""

    def __init__(self, config: Configuracao) -> None:
        self._config = config
        self._servidor: ServidorLlama | None = None
        self._instrucoes_lidas = False

    @property
    def pasta(self) -> Path:
        return self._config.ia_local_dir or self._config.caminhos.ia_local

    def _obter_servidor(self) -> ServidorLlama:
        if self._servidor is None:
            modelo = escolher_modelo(
                self.pasta / "modelos",
                pedido=self._config.ia_local_modelo,
                livre=memoria_livre(),
            )
            self._servidor = ServidorLlama(self.pasta, modelo)
        return self._servidor

    def descricao(self) -> str | None:
        """Nome do modelo que vai rodar (ou já roda), para a tela."""
        try:
            return nome_amigavel(self._obter_servidor().modelo)
        except ConfiguracaoInvalida:
            return None

    def aquecer(self) -> None:
        """Sobe o servidor em segundo plano, para a primeira pergunta não esperar."""

        def subir() -> None:
            try:
                self._obter_servidor().garantir()
                self._ler_instrucoes()
            except Exception:
                log.warning("Aquecimento do modelo local falhou", exc_info=True)

        threading.Thread(target=subir, name="aquecer-modelo-local", daemon=True).start()

    def _ler_instrucoes(self) -> None:
        """Faz o modelo ler as instruções e as ferramentas antes da 1ª pergunta.

        Medido no PC de casa: a primeira pergunta gastava 29 dos 31 s lendo
        esse começo (≈1.500 tokens), que é igual em toda pergunta; as seguintes
        reaproveitavam a leitura e saíam em ~3 s. Um pedido de uma palavra ao
        carregar deixa essa leitura guardada, e a primeira pergunta de verdade
        já sai no tempo das outras.
        """
        from app.ia import ferramentas  # aqui: evita importar serviços no topo

        self._pedir([{"papel": "usuario", "texto": "oi"}], ferramentas.DECLARACOES, max_tokens=1)
        self._instrucoes_lidas = True

    def pronto(self) -> bool:
        return self._servidor is not None and self._servidor.pronto and self._instrucoes_lidas

    def gerar(self, historico: list[dict], declaracoes: list[dict]) -> RespostaModelo:
        return ler_resposta(self._pedir(historico, declaracoes))

    def responder_texto(
        self, sistema: str, usuario: str, *, max_tokens: int = 350
    ) -> str:
        """Chamada direta de texto sem tools (usada pelo cruzamento do Diário)."""
        servidor = self._obter_servidor()
        servidor.garantir()
        corpo = {
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": usuario},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        pedido = urllib.request.Request(
            f"{servidor.url}/v1/chat/completions",
            data=json.dumps(corpo, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {servidor.chave}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(pedido, timeout=ESPERA_RESPOSTA) as r:
                dados = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            log.warning("Modelo local recusou o pedido do Diário: HTTP %s", erro.code)
            raise RuntimeError("O modelo local recusou o pedido.") from erro
        return ler_resposta(dados).texto or ""

    def _pedir(self, historico: list[dict], declaracoes: list[dict], *, max_tokens: int | None = None) -> dict:
        servidor = self._obter_servidor()
        servidor.garantir()
        corpo = {
            "messages": para_mensagens(historico),
            "tools": [{"type": "function", "function": d} for d in declaracoes],
            "temperature": 0.2,
            # Qwen3.5 "pensa" antes de responder por padrão. No processador
            # isso multiplica o tempo; as consultas aqui são diretas.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if max_tokens is not None:
            corpo["max_tokens"] = max_tokens
        pedido = urllib.request.Request(
            f"{servidor.url}/v1/chat/completions",
            data=json.dumps(corpo, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {servidor.chave}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(pedido, timeout=ESPERA_RESPOSTA) as r:
                dados = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            log.warning("Modelo local recusou o pedido: HTTP %s", erro.code)
            raise RuntimeError("O modelo local recusou o pedido.") from erro
        return dados
