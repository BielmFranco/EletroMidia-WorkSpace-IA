"""instalador, torre e periodo do servico

Quatro colunas novas em `tickets`, todas anuláveis e sem default: banco já
existente continua abrindo e os cards antigos ficam com os campos vazios, que
é a verdade — a planilha de onde vieram não trazia esses dados.

`start_date`/`end_date` são o período em que a equipe está na obra, e não têm
relação com `due_date`, que é prazo de contrato.

Revision ID: 7c1f3b9a2d84
Revises: 65af74720ce5
Create Date: 2026-11-25 14:20:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "7c1f3b9a2d84"
down_revision = "65af74720ce5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("installer", sa.String(length=160), nullable=True))
    op.add_column("tickets", sa.Column("tower", sa.String(length=120), nullable=True))
    op.add_column("tickets", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("tickets", sa.Column("end_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "end_date")
    op.drop_column("tickets", "start_date")
    op.drop_column("tickets", "tower")
    op.drop_column("tickets", "installer")
