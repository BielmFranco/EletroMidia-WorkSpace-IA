"""estado (UF) da obra

A operação atravessa estados (PE, PR, RS, RJ, MG, DF, SP...) e saber onde a
obra fica é um eixo de consulta próprio. Antes a UF vinha parar na categoria do
card, que é o tipo de edificação — dois dados diferentes no mesmo lugar.

Revision ID: 9b4e21d77c05
Revises: 7c1f3b9a2d84
Create Date: 2026-11-25 17:10:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "9b4e21d77c05"
down_revision = "7c1f3b9a2d84"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("state", sa.String(length=2), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "state")
