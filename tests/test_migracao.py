"""Migração automática e semeadura das colunas."""

from __future__ import annotations

from sqlalchemy import func, inspect, select, text

from app.database import models
from app.database.migracao import COLUNAS_PADRAO, semear_colunas


def test_migracao_cria_as_sete_tabelas(fabrica_sessao) -> None:
    with fabrica_sessao() as sessao:
        tabelas = set(inspect(sessao.get_bind()).get_table_names())

    esperadas = {
        "tickets",
        "ticket_history",
        "kanban_columns",
        "imports",
        "ai_conversations",
        "ai_messages",
        "ai_action_proposals",
    }
    assert esperadas <= tabelas


def test_semeia_cinco_colunas_na_ordem(fabrica_sessao) -> None:
    with fabrica_sessao() as sessao:
        colunas = list(
            sessao.scalars(
                select(models.ColunaKanban).order_by(models.ColunaKanban.position)
            )
        )
    assert [c.name for c in colunas] == COLUNAS_PADRAO
    assert [c.position for c in colunas] == [0, 1, 2, 3, 4]


def test_semeadura_nao_duplica(fabrica_sessao) -> None:
    """Rodar de novo num quadro que já tem colunas não cria nada."""
    criadas = semear_colunas(fabrica_sessao)
    assert criadas == 0

    with fabrica_sessao() as sessao:
        total = sessao.scalar(select(func.count()).select_from(models.ColunaKanban))
    assert total == len(COLUNAS_PADRAO)


def test_foreign_keys_ligada(sessao) -> None:
    """Sem este pragma, toda a integridade referencial seria decorativa."""
    assert sessao.scalar(text("PRAGMA foreign_keys")) == 1


def test_journal_em_wal(sessao) -> None:
    assert str(sessao.scalar(text("PRAGMA journal_mode"))).lower() == "wal"
