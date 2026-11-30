"""Ponto de entrada do AI Demand Manager.

Sobe a API local e abre a janela desktop. Com `--servidor`, fica só a API e
imprime a URL — é assim que se desenvolve a interface no navegador, sem o
WebView2 no meio.
"""

from __future__ import annotations

import argparse
import logging
import sys

from app import __version__
from app.api import seguranca
from app.api.server import criar_app
from app.core import config as config_mod
from app.core import logging as log_mod
from app.core.exceptions import AIDMError, BancoIncompativel
from app.database.migracao import preparar_banco, verificar_compatibilidade
from app.services import backup_service
from app.servidor import HOST, ServidorLocal

log = logging.getLogger(__name__)

TITULO = "Eletromidia Workspace"
LARGURA = 1440
ALTURA = 900
MINIMO = (1120, 720)


def _argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ai-demand-manager", description=__doc__)
    parser.add_argument(
        "--servidor",
        action="store_true",
        help="roda apenas a API local, sem abrir a janela (desenvolvimento)",
    )
    parser.add_argument("--versao", action="version", version=__version__)
    return parser.parse_args(argv)


def _avisar_na_tela(texto: str) -> None:
    """Caixa de mensagem do Windows, para quando a janela do app nem chega a abrir.

    O instalador roda sem console: sem isto, o duplo-clique simplesmente não
    faria nada e ninguém saberia por quê. Fora do Windows, só o log e o stderr.
    """
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x10)  # ícone de erro
    except Exception:  # noqa: BLE001 — aviso é ajuda, não pode derrubar nada
        log.debug("Não foi possível mostrar a caixa de mensagem", exc_info=True)


def main(argv: list[str] | None = None) -> int:
    args = _argumentos(argv)

    try:
        config = config_mod.carregar()
    except AIDMError as erro:
        print(f"Erro de configuração: {erro}", file=sys.stderr)
        return 2

    arquivo_log = log_mod.configurar(config.caminhos.logs, config.nivel_log)
    log.info("%s %s iniciando", TITULO, __version__)
    log.info("Dados em %s", config.caminhos.raiz)
    log.info("Log em %s", arquivo_log)
    if config.ia_motor == "local":
        log.info("Consultor com modelo local: nenhum dado sai desta máquina.")
    elif config.ia_motor == "gemini":
        log.info("Consultor com Gemini: as perguntas vão para a API do Google.")
    else:
        log.info("IA desligada: nenhum dado sai desta máquina.")

    token = seguranca.gerar_token()

    # Antes de qualquer gravação, inclusive o backup de rotina: um programa
    # mais antigo que o banco não pode encostar nele. Ver migracao.py.
    try:
        verificar_compatibilidade(config)
    except BancoIncompativel as erro:
        log.error("Banco recusado: %s", erro)
        print(f"Erro ao iniciar: {erro}", file=sys.stderr)
        if not args.servidor:
            _avisar_na_tela(str(erro))
        return 1

    # Backup antes da migração, de propósito: se uma migração der errado, a
    # cópia do estado anterior já existe. Proteção não é requisito — falhar
    # aqui não pode impedir o app de abrir, só fica registrado no log.
    try:
        copia = backup_service.automatico(config)
        if copia is not None:
            log.info("Backup de rotina: %s", copia.name)
    except Exception:
        log.exception("Falha no backup de rotina; o app segue sem ele")

    try:
        # Migra o banco e semeia as colunas antes de a interface subir, para
        # que nenhuma tela abra sobre um banco inexistente ou desatualizado.
        fabrica_sessao = preparar_banco(config)
        app = criar_app(config, token, fabrica_sessao)
        servidor = ServidorLocal(app)
        porta = servidor.iniciar()
    except AIDMError as erro:
        log.error("Falha ao iniciar: %s", erro)
        print(f"Erro ao iniciar: {erro}", file=sys.stderr)
        return 1
    except Exception as erro:  # falha de banco não pode subir silenciosa
        log.exception("Falha inesperada ao iniciar")
        print(f"Erro ao iniciar: {erro}", file=sys.stderr)
        return 1

    url = f"http://{HOST}:{porta}/?{seguranca.PARAMETRO_URL}={token}"

    try:
        if args.servidor:
            print(f"API local em {url}")
            print("Ctrl+C encerra.")
            try:
                servidor._thread.join()  # noqa: SLF001 — modo de desenvolvimento
            except KeyboardInterrupt:
                print()
            return 0

        import webview  # importado aqui para que os testes não exijam WebView2

        webview.create_window(
            TITULO,
            url,
            width=LARGURA,
            height=ALTURA,
            min_size=MINIMO,
        )
        # private_mode=False + storage_path fixo: ver Caminhos.webview2.
        webview.start(
            private_mode=False,
            storage_path=str(config.caminhos.webview2),
        )
        return 0
    finally:
        servidor.parar()
        log.info("%s encerrado", TITULO)


if __name__ == "__main__":
    raise SystemExit(main())
