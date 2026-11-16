"""Preparo do banco na abertura da aplicação.

O usuário nunca roda `alembic` à mão: a aplicação aplica as migrações
pendentes sozinha ao iniciar e semeia as colunas padrão do Kanban. É isto que
permite distribuir o app como um instalador de duplo-clique.
"""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Configuracao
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

    Chamado uma vez, ao iniciar: migra, abre o engine da aplicação e semeia.
    """
    aplicar_migracoes(config)
    engine = criar_engine(config.url_banco)
    fabrica = criar_fabrica_sessao(engine)
    semear_colunas(fabrica)
    return fabrica
