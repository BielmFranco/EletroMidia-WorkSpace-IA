"""instaladores cadastrados

A equipe de campo é fixa e pequena (hoje, duas). Até aqui o instalador era
texto livre no card, e a lista de opções saía só do que já estava digitado
nos cards — com o banco sem nenhum instalador ainda, não havia o que
escolher. Esta tabela guarda quem a operação cadastrou, para o card escolher
de uma lista e a agenda mostrar a linha de cada um mesmo numa semana vazia.

O card continua guardando o NOME do instalador (`tickets.installer`), não um
id: a importação traz texto, e remover alguém do cadastro não pode apagar o
histórico de quem fez cada obra.

Tabela nova não recria nenhuma existente — nada aqui esbarra em chave
estrangeira de banco com dados (ver tests/test_migracao_com_dados.py).

Revision ID: e4b9c2d17a35
Revises: d7e2a91c4f08
Create Date: 2026-11-27 09:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e4b9c2d17a35"
down_revision = "d7e2a91c4f08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "installers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", name="uq_instalador_nome"),
    )


def downgrade() -> None:
    op.drop_table("installers")
