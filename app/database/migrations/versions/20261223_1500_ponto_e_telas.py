"""codigo do ponto e quantidade de telas da obra

Adiciona `point_code` (Cód. Ponto usado no descritivo da NF) e `screens_count`
(quantidade de telas/elevadores) em `tickets`. Colunas opcionais — seguras
sobre banco com dados existentes.

Revision ID: c4d7e8f12a93
Revises: a9e4c1b72d08
Create Date: 2026-12-23 15:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c4d7e8f12a93"
down_revision = "a9e4c1b72d08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("point_code", sa.String(40), nullable=True))
    op.add_column("tickets", sa.Column("screens_count", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "screens_count")
    op.drop_column("tickets", "point_code")
