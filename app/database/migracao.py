"""Preparo do banco na abertura da aplicação.

O usuário nunca roda `alembic` à mão: a aplicação aplica as migrações
pendentes sozinha ao iniciar e semeia as colunas padrão do Kanban. É isto que
permite distribuir o app como um instalador de duplo-clique.
"""

from __future__ import annotations

import logging
from pathlib import Path

import sqlite3

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Configuracao
from app.core.exceptions import BancoIncompativel
from app.database import models
from app.database.connection import criar_engine, criar_fabrica_sessao

log = logging.getLogger(__name__)

# Ordem é a posição inicial das colunas no quadro.
COLUNAS_PADRAO = ["Backlog", "A fazer", "Em andamento", "Em revisão", "Concluído"]


def _pasta_migracoes() -> Path:
    """Pasta das migrações, resolvida tanto do fonte quanto empacotada.

    Fica ao lado deste módulo; sob PyInstaller, `__file__` aponta para dentro
    do pacote extraído, desde que a pasta seja incluída no build (Fase 9).
    """
    return Path(__file__).resolve().parent / "migrations"


def _config_alembic(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(_pasta_migracoes()))
    # env.py lê a URL de app.core.config; manter aqui também evita surpresa se
    # algum comando do Alembic consultar a configuração diretamente.
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


# --- Trava de compatibilidade ------------------------------------------------
#
# Em 27/11/2026 o app instalado (pacote de dois dias antes) abriu o banco de
# uma versão mais nova, leu-o como vazio, "criou" o quadro padrão e gravou
# isso por cima de páginas do banco de verdade. Os dados só não se perderam
# porque a gravação ficou no WAL e o programa foi finalizado à força.
#
# Esta verificação roda ANTES de qualquer coisa que grave — inclusive o
# backup de rotina — e recusa abrir nos dois casos que levam a isso. Ela lê o
# banco em modo somente leitura e imutável: olhar não pode mudar nada.

MENSAGEM_MAIS_NOVO = (
    "Este banco foi atualizado por uma versão mais nova do AI Demand Manager "
    "(revisão {rev}). Esta versão do programa é mais antiga e não vai abri-lo, "
    "para não estragar os dados. Abra a versão atual do aplicativo."
)

MENSAGEM_ILEGIVEL = (
    "O arquivo do banco existe e tem conteúdo ({tamanho} bytes), mas esta "
    "versão do programa não encontrou nele as tabelas do AI Demand Manager. "
    "O programa não vai abri-lo, para não gravar um quadro vazio por cima. "
    "Os dados estão em {arquivo}; as cópias de segurança ficam em {backups}."
)


def _revisoes_conhecidas() -> set[str]:
    """Todas as revisões que este programa sabe aplicar."""
    script = ScriptDirectory.from_config(_config_alembic("sqlite://"))
    return {rev.revision for rev in script.walk_revisions()}


def verificar_compatibilidade(config: Configuracao) -> None:
    """Recusa abrir um banco que este programa poderia estragar.

    Banco que ainda não existe (ou arquivo de 0 byte, que o SQLite cria antes
    da primeira gravação) é o caso normal da primeira abertura: passa.
    """
    arquivo = config.caminhos.banco
    if not arquivo.exists() or arquivo.stat().st_size == 0:
        return

    try:
        conexao = sqlite3.connect(f"{arquivo.as_uri()}?mode=ro&immutable=1", uri=True)
        try:
            tabelas = {
                linha[0]
                for linha in conexao.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            revisao = None
            if "alembic_version" in tabelas:
                linha = conexao.execute("SELECT version_num FROM alembic_version").fetchone()
                revisao = linha[0] if linha else None
        finally:
            conexao.close()
    except sqlite3.DatabaseError as erro:
        raise BancoIncompativel(
            MENSAGEM_ILEGIVEL.format(
                tamanho=arquivo.stat().st_size,
                arquivo=arquivo,
                backups=config.caminhos.backups,
            )
            + f" (SQLite: {erro})"
        ) from erro

    if revisao is None:
        # Arquivo com conteúdo e sem a tabela de versão: não é um banco que
        # este app criou. É a assinatura exata do incidente de 27/11.
        raise BancoIncompativel(
            MENSAGEM_ILEGIVEL.format(
                tamanho=arquivo.stat().st_size,
                arquivo=arquivo,
                backups=config.caminhos.backups,
            )
        )

    if revisao not in _revisoes_conhecidas():
        raise BancoIncompativel(MENSAGEM_MAIS_NOVO.format(rev=revisao))


def aplicar_migracoes(config: Configuracao) -> None:
    """Leva o banco até a última revisão. Idempotente: já atualizado, não faz nada."""
    log.info("Aplicando migrações do banco")
    command.upgrade(_config_alembic(config.url_banco), "head")


def semear_colunas(fabrica: sessionmaker[Session]) -> int:
    """Cria as 5 colunas padrão se o quadro estiver vazio.

    Devolve quantas colunas foram criadas. Só semeia num quadro vazio, para
    nunca recriar colunas que o usuário possa ter renomeado ou removido.
    """
    with fabrica() as sessao:
        total = sessao.scalar(select(func.count()).select_from(models.ColunaKanban))
        if total:
            return 0
        for posicao, nome in enumerate(COLUNAS_PADRAO):
            sessao.add(models.ColunaKanban(name=nome, position=posicao))
        sessao.commit()
        log.info("Quadro semeado com %d colunas padrão", len(COLUNAS_PADRAO))
        return len(COLUNAS_PADRAO)


def preparar_banco(config: Configuracao) -> sessionmaker[Session]:
    """Deixa o banco pronto para uso e devolve a fábrica de sessões da aplicação.

    Chamado uma vez, ao iniciar: verifica, migra, abre o engine e semeia. A
    verificação também é chamada antes, no `main`, para barrar até o backup;
    repetir aqui protege quem chamar `preparar_banco` direto.
    """
    verificar_compatibilidade(config)
    aplicar_migracoes(config)
    engine = criar_engine(config.url_banco)
    fabrica = criar_fabrica_sessao(engine)
    semear_colunas(fabrica)
    return fabrica
