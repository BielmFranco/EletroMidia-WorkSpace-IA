"""Métricas de tempo: quanto a demanda leva e quanto se conclui.

Depende de `completed_at`, que só existe quando um card entra na coluna final
(Concluído). Nada é inventado: tudo sai de tickets vivos (não excluídos) com
data de conclusão real. Sem nenhum concluído, os campos de lead time voltam
nulos e a tela mostra o estado vazio.
"""

from __future__ import annotations

import statistics

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Ticket


def _vivos():
    return Ticket.excluido_em.is_(None)


def _dias(inicio, fim) -> float:
    """Diferença em dias (fração) entre dois instantes do banco."""
    return (fim - inicio).total_seconds() / 86400


def _lead_time(sessao: Session) -> dict:
    """Estatísticas do tempo criado->concluído, sobre os tickets concluídos."""
    linhas = sessao.execute(
        select(Ticket.created_at, Ticket.completed_at).where(
            _vivos(), Ticket.completed_at.is_not(None)
        )
    ).all()
    dias = [_dias(criado, concluido) for criado, concluido in linhas]
    if not dias:
        return {
            "amostra": 0,
            "media_dias": None,
            "mediana_dias": None,
            "min_dias": None,
            "max_dias": None,
        }
    return {
        "amostra": len(dias),
        "media_dias": round(statistics.fmean(dias), 1),
        "mediana_dias": round(statistics.median(dias), 1),
        "min_dias": round(min(dias), 1),
        "max_dias": round(max(dias), 1),
    }


def _concluidos_por_dia(sessao: Session) -> list[dict]:
    """Quantas demandas foram concluídas em cada dia, na ordem do calendário."""
    dia = func.date(Ticket.completed_at)
    linhas = sessao.execute(
        select(dia.label("dia"), func.count())
        .where(_vivos(), Ticket.completed_at.is_not(None))
        .group_by("dia")
        .order_by("dia")
    ).all()
    return [{"dia": dia_, "total": int(total)} for dia_, total in linhas]


def resumo(sessao: Session) -> dict:
    """Indicadores de tempo da aba Analytics."""
    total = sessao.scalar(select(func.count()).select_from(Ticket).where(_vivos()))
    concluidos = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(_vivos(), Ticket.completed_at.is_not(None))
    )
    total = int(total or 0)
    concluidos = int(concluidos or 0)
    return {
        "total": total,
        "concluidos": concluidos,
        # Fração 0..1; a tela formata como porcentagem. Sem demandas, zero.
        "taxa_conclusao": round(concluidos / total, 3) if total else 0.0,
        "lead_time": _lead_time(sessao),
        "concluidos_por_dia": _concluidos_por_dia(sessao),
    }
