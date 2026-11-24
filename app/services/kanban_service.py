"""Operações sobre as colunas do quadro."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import RecursoNaoEncontrado
from app.database import models


def listar_colunas(sessao: Session) -> list[models.ColunaKanban]:
    """Colunas na ordem do quadro."""
    return list(
        sessao.scalars(
            select(models.ColunaKanban).order_by(models.ColunaKanban.position)
        )
    )


def primeira_coluna(sessao: Session) -> models.ColunaKanban:
    """Coluna de menor posição. É onde um ticket sem status definido nasce."""
    coluna = sessao.scalars(
        select(models.ColunaKanban).order_by(models.ColunaKanban.position).limit(1)
    ).first()
    if coluna is None:
        # Só acontece se a semeadura não rodou — falha clara, não silenciosa.
        raise RecursoNaoEncontrado("Nenhuma coluna existe no quadro.")
    return coluna


def coluna_final(sessao: Session) -> models.ColunaKanban:
    """Coluna de maior posição: o estado terminal do quadro ("Concluído").

    Identifica o concluído pela posição, não pelo nome: renomear a última
    coluna não quebra a marcação de conclusão.
    """
    coluna = sessao.scalars(
        select(models.ColunaKanban)
        .order_by(models.ColunaKanban.position.desc())
        .limit(1)
    ).first()
    if coluna is None:
        raise RecursoNaoEncontrado("Nenhuma coluna existe no quadro.")
    return coluna


def obter_coluna(sessao: Session, coluna_id: int) -> models.ColunaKanban:
    coluna = sessao.get(models.ColunaKanban, coluna_id)
    if coluna is None:
        raise RecursoNaoEncontrado(f"Coluna {coluna_id} não existe.")
    return coluna
