"""entradas do diario

Adiciona a tabela `diario_entradas` para os quatro cadernos da aba Diário
(Anotações do dia, Pauta de reunião, Importante / Lembretes e Painel Geral).
Tabela nova não recria nenhuma existente — segura sobre banco com dados.

Revision ID: f1c8d3e29b41
Revises: e4b9c2d17a35
Create Date: 2026-12-15 21:15:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f1c8d3e29b41"
down_revision = "e4b9c2d17a35"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "diario_entradas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("caderno", sa.String(32), nullable=False),
        sa.Column("data_referencia", sa.Date(), nullable=True),
        sa.Column("titulo", sa.String(200), nullable=True),
        sa.Column("conteudo", sa.Text(), nullable=False),
        sa.Column("detalhes_json", sa.Text(), nullable=True),
        sa.Column(
            "prioritario",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "concluido",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("state", sa.String(2), nullable=True),
        sa.Column("resposta_ia", sa.Text(), nullable=True),
        sa.Column("ia_motor", sa.String(32), nullable=True),
        sa.Column("ia_modelo", sa.String(80), nullable=True),
        sa.Column("ia_erro", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_diario_entradas_caderno", "diario_entradas", ["caderno"])
    op.create_index("ix_diario_entradas_data", "diario_entradas", ["data_referencia"])
    op.create_index("ix_diario_entradas_state", "diario_entradas", ["state"])


def downgrade() -> None:
    op.drop_index("ix_diario_entradas_state", table_name="diario_entradas")
    op.drop_index("ix_diario_entradas_data", table_name="diario_entradas")
    op.drop_index("ix_diario_entradas_caderno", table_name="diario_entradas")
    op.drop_table("diario_entradas")
