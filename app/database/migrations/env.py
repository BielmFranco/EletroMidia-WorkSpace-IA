"""Ambiente de migração do Alembic.

A URL do banco vem de `app.core.config`, não do alembic.ini — assim a migração
usa exatamente o mesmo banco que a aplicação, inclusive sob `AIDM_DATA_DIR` nos
testes e em `%LOCALAPPDATA%` em produção.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import pool

from app.core import config as config_mod
from app.database import models
from app.database.connection import criar_engine

# `target_metadata` é o que o autogenerate compara com o banco.
target_metadata = models.Base.metadata


def _url() -> str:
    override = context.get_x_argument(as_dictionary=True).get("url")
    if override:
        return override
    # criar_pastas=False: migração não deve ter efeito colateral de criar
    # árvore de dados; a aplicação já cria as pastas ao iniciar.
    return config_mod.carregar(criar_pastas=False).url_banco


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = criar_engine(_url())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # batch mode: o SQLite quase não faz ALTER TABLE; o Alembic recria
            # a tabela por baixo. Sem isto, migração futura que altere coluna
            # falha no SQLite.
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()


# `pool` é importado só para deixar explícito que o engine da aplicação já
# define a estratégia de pool; o Alembic não cria outra aqui.
_ = pool
