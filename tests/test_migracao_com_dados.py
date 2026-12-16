"""Migração rodando sobre um banco que JÁ TEM dados.

Os outros testes migram um banco vazio, e foi assim que uma migração passou
em toda a suíte e quebrou na primeira abertura de um banco de verdade: ela
recriava `kanban_columns`, e a chave estrangeira dos cards barrou o
`DROP TABLE`. Banco vazio não tem card apontando para coluna nenhuma.

Este arquivo leva o banco até a revisão anterior, põe card dentro e só então
migra até o fim — o caminho que a máquina do usuário faz ao atualizar.
"""

from __future__ import annotations

from alembic import command
from sqlalchemy import create_engine, inspect, text

from app.database.migracao import _config_alembic, aplicar_migracoes

ANTES_DA_INSTALACAO = "c3a8f5e01b62"


def _banco_na_revisao_anterior(config):
    # `config` já criou as pastas (dentro do tmp do teste, nunca em
    # %LOCALAPPDATA%: o conftest isola AIDM_DATA_DIR).
    command.upgrade(_config_alembic(config.url_banco), ANTES_DA_INSTALACAO)
    motor = create_engine(config.url_banco)
    with motor.begin() as conexao:
        conexao.execute(
            text("INSERT INTO kanban_columns (id, name, position) VALUES (1, 'Backlog', 0)")
        )
        conexao.execute(
            text(
                "INSERT INTO tickets (title, status_id, priority, position, created_at, updated_at) "
                "VALUES ('Obra com card dentro', 1, 'media', 0, '2026-11-26', '2026-11-26')"
            )
        )
    return motor


def test_migra_ate_o_fim_com_card_dentro(config) -> None:
    motor = _banco_na_revisao_anterior(config)

    aplicar_migracoes(config)

    with motor.connect() as conexao:
        tabelas = set(inspect(conexao).get_table_names())
        assert "diario_entradas" in tabelas
        colunas = {c["name"] for c in inspect(conexao).get_columns("kanban_columns")}
        assert "marca_instalacao" in colunas
        assert conexao.scalar(text("SELECT count(*) FROM tickets")) == 1
        assert conexao.scalar(text("SELECT marca_instalacao FROM kanban_columns")) == 0


def test_limpa_a_tabela_que_a_primeira_versao_deixou(config) -> None:
    """Quem rodou a versão quebrada ficou com `_alembic_tmp_kanban_columns`."""
    motor = _banco_na_revisao_anterior(config)
    with motor.begin() as conexao:
        conexao.execute(
            text("CREATE TABLE _alembic_tmp_kanban_columns (id INTEGER, name TEXT)")
        )

    aplicar_migracoes(config)

    with motor.connect() as conexao:
        assert "_alembic_tmp_kanban_columns" not in inspect(conexao).get_table_names()
