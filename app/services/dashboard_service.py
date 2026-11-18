"""Agregados do dashboard, calculados do banco.

Nenhum número é inventado: tudo sai de contagem real sobre os tickets vivos
(não excluídos). Banco vazio devolve zeros — a tela decide mostrar o estado
vazio. As listas por prioridade e por coluna incluem as categorias com zero,
para o gráfico ter sempre o mesmo eixo.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import models
from app.database.models import Prioridade, Ticket

SEM_RESPONSAVEL = "Sem responsável"
LIMITE_RESPONSAVEIS = 10

# Da mais severa para a menos: é a ordem em que o gráfico de prioridade aparece.
ORDEM_PRIORIDADE = (
    Prioridade.CRITICA,
    Prioridade.ALTA,
    Prioridade.MEDIA,
    Prioridade.BAIXA,
)


def _vivos():
    return Ticket.excluido_em.is_(None)


def _por_prioridade(sessao: Session) -> list[dict]:
    contagem: dict[str, int] = {}
    linhas = sessao.execute(
        select(Ticket.priority, func.count()).where(_vivos()).group_by(Ticket.priority)
    ).all()
    for prioridade, total in linhas:
        chave = prioridade.value if hasattr(prioridade, "value") else str(prioridade)
        contagem[chave] = int(total)
    return [
        {"prioridade": p.value, "total": contagem.get(p.value, 0)}
        for p in ORDEM_PRIORIDADE
    ]


def _por_coluna(sessao: Session) -> list[dict]:
    colunas = sessao.scalars(
        select(models.ColunaKanban).order_by(models.ColunaKanban.position)
    ).all()
    contagem = dict(
        sessao.execute(
            select(Ticket.status_id, func.count())
            .where(_vivos())
            .group_by(Ticket.status_id)
        ).all()
    )
    return [{"coluna": c.name, "total": int(contagem.get(c.id, 0))} for c in colunas]


def _por_responsavel(sessao: Session) -> list[dict]:
    rotulo = func.coalesce(Ticket.assignee, SEM_RESPONSAVEL)
    linhas = sessao.execute(
        select(rotulo.label("resp"), func.count())
        .where(_vivos())
        .group_by("resp")
        .order_by(func.count().desc(), rotulo)
        .limit(LIMITE_RESPONSAVEIS)
    ).all()
    return [{"responsavel": resp, "total": int(total)} for resp, total in linhas]


def _por_dia(sessao: Session) -> list[dict]:
    dia = func.date(Ticket.created_at)
    linhas = sessao.execute(
        select(dia.label("dia"), func.count())
        .where(_vivos())
        .group_by("dia")
        .order_by("dia")
    ).all()
    return [{"dia": dia_, "total": int(total)} for dia_, total in linhas]


def resumo(sessao: Session) -> dict:
    """Todos os indicadores numa consulta de abertura do dashboard."""
    total = sessao.scalar(select(func.count()).select_from(Ticket).where(_vivos()))
    return {
        "total": int(total or 0),
        "por_prioridade": _por_prioridade(sessao),
        "por_coluna": _por_coluna(sessao),
        "por_responsavel": _por_responsavel(sessao),
        "por_dia": _por_dia(sessao),
    }
