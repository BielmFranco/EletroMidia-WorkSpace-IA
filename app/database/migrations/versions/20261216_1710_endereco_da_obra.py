"""endereco da obra

Adiciona a coluna `address` na tabela `tickets` para armazenar o endereço da
obra importado da planilha (ou editado no card) e exibi-lo na agenda semanal.
Coluna opcional — segura sobre banco com dados existentes.

Revision ID: a9e4c1b72d08
Revises: f1c8d3e29b41
Create Date: 2026-12-16 17:10:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a9e4c1b72d08"
down_revision = "f1c8d3e29b41"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("address", sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "address")
