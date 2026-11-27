"""coluna que recebe as obras com data de instalação

Uma coluna do quadro pode ser marcada como a de "instalação marcada": todo
card que ganha data de instalação anda para ela. A marca é um campo da
coluna, e não o nome dela, para que renomear a coluna não desligue a regra.

Por que `ADD COLUMN` direto e não `batch_alter_table`: o modo batch recria a
tabela (copia, apaga a original, renomeia), e apagar `kanban_columns` com
cards apontando para ela é barrado pela chave estrangeira. Num banco vazio de
teste isso passa; no banco de verdade, com cards, falha. O SQLite acrescenta
coluna com valor padrão constante sem recriar nada.

A primeira versão desta migração usava o batch e deixou para trás, em quem a
rodou, a tabela de trabalho `_alembic_tmp_kanban_columns` — uma cópia das
colunas, sem nenhum card. Ela é removida aqui; sem isso, a tabela ficaria
para sempre no banco sem ninguém saber de onde veio.

Revision ID: d7e2a91c4f08
Revises: c3a8f5e01b62
Create Date: 2026-11-26 23:10:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "d7e2a91c4f08"
down_revision = "c3a8f5e01b62"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS _alembic_tmp_kanban_columns")
    op.add_column(
        "kanban_columns",
        sa.Column(
            "marca_instalacao",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    # DROP COLUMN nativo (SQLite 3.35+), também sem recriar a tabela.
    op.execute("ALTER TABLE kanban_columns DROP COLUMN marca_instalacao")
