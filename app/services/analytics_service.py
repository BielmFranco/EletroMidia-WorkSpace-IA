"""Métricas de tempo: quanto a demanda leva e quanto se conclui.

Depende de `completed_at`, que só existe quando um card entra na coluna final
(Concluído). Nada é inventado: tudo sai de tickets vivos (não excluídos) com
data de conclusão real. Sem nenhum concluído, os campos de lead time voltam
nulos e a tela mostra o estado vazio.

O lead time conta do **início do serviço** até a conclusão. Quando a planilha
não informa o início, cai em `created_at` — o momento em que a demanda entrou
no sistema. A diferença importa: um relatório com trezentas obras antigas
importado hoje tem trezentos `created_at` de hoje, e medir por eles diria que
tudo levou zero dia.
"""

from __future__ import annotations

import statistics
from datetime import datetime, time, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Ticket


def _vivos():
    return Ticket.excluido_em.is_(None)


def _utc(valor: datetime) -> datetime:
    """Garante fuso no instante lido do banco.

    O SQLite não guarda fuso: `DateTime(timezone=True)` grava o UTC certo mas
    devolve um datetime sem `tzinfo`. Enquanto os dois lados da conta vinham do
    banco isso não aparecia; comparar com uma data da planilha (que montamos
    com fuso) estourava com "can't subtract offset-naive and offset-aware".
    """
    return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)


def _dias(inicio, fim) -> float:
    """Diferença em dias (fração) entre dois instantes do banco."""
    return (_utc(fim) - _utc(inicio)).total_seconds() / 86400


def _vazio(extra: dict | None = None) -> dict:
    base = {
        "amostra": 0,
        "media_dias": None,
        "mediana_dias": None,
        "min_dias": None,
        "max_dias": None,
        "com_data_do_servico": 0,
        "inconsistentes": 0,
    }
    base.update(extra or {})
    return base


def _lead_time(sessao: Session) -> dict:
    """Tempo do início do serviço até a conclusão, sobre os tickets concluídos."""
    linhas = sessao.execute(
        select(Ticket.created_at, Ticket.completed_at, Ticket.start_date).where(
            _vivos(), Ticket.completed_at.is_not(None)
        )
    ).all()

    dias: list[float] = []
    com_data = 0
    inconsistentes = 0
    for criado, concluido, inicio_servico in linhas:
        if inicio_servico is not None:
            inicio = datetime.combine(inicio_servico, time(0, 0), tzinfo=timezone.utc)
            com_data += 1
        else:
            inicio = criado
        valor = _dias(inicio, concluido)
        if valor < 0:
            # A planilha diz que o serviço começou depois de concluído. Não dá
            # para inventar qual data está certa; fica fora da média e é
            # contado, para o número não sumir em silêncio.
            inconsistentes += 1
            continue
        dias.append(valor)

    if not dias:
        return _vazio({"inconsistentes": inconsistentes, "com_data_do_servico": com_data})
    return {
        "amostra": len(dias),
        "media_dias": round(statistics.fmean(dias), 1),
        "mediana_dias": round(statistics.median(dias), 1),
        "min_dias": round(min(dias), 1),
        "max_dias": round(max(dias), 1),
        # Quantos usaram a data real do serviço em vez da data de importação.
        "com_data_do_servico": com_data,
        "inconsistentes": inconsistentes,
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
