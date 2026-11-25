"""contagem de cards atualizados na importacao

Reimportar o relatório deixou de pular o que já existe: agora atualiza o card.
`records_count` continua sendo só o que foi criado, e os atualizados ganham
coluna própria para a tela não confundir os dois.

Revision ID: c3a8f5e01b62
Revises: 9b4e21d77c05
Create Date: 2026-11-25 17:45:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c3a8f5e01b62"
down_revision = "9b4e21d77c05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "imports",
        sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("imports", "updated_count")
