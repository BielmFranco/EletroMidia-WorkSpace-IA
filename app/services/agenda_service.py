"""Agenda de um instalador: em que dias ele está em obra.

O que este módulo responde: **em quais dias do período existe obra registrada**
para aquele instalador. O que ele não responde, e nenhuma tela deve sugerir:
se o instalador está livre. O sistema não conhece férias, atestado, folga,
feriado, deslocamento entre obras nem serviço combinado fora da planilha. Um
dia sem obra cadastrada pode ser um dia cheio na vida real — por isso o vazio
se chama "sem obra registrada", e nunca "livre".

Uma obra ocupa **todos** os dias entre `start_date` e `end_date`. Agrupar pela
data de início mostraria o instalador parado em dias nos quais ele está dentro
da obra, e esse erro passa despercebido porque a resposta parece plausível.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import DadosInvalidos
from app.database.models import Ticket

# Teto do período consultado. Um ano inteiro renderia centenas de dias na tela
# sem que ninguém planeje tão longe; o limite evita payload e DOM enormes.
MAX_DIAS = 180

# Período padrão quando a tela não manda nada.
JANELA_PADRAO = 30


def _vivos():
    return Ticket.excluido_em.is_(None)


def instaladores(sessao: Session) -> list[dict]:
    """Instaladores que aparecem em alguma obra, com quantas obras cada um tem.

    Sai do banco, não de lista fixa: instalador que nunca foi importado não
    aparece na tela.
    """
    consulta = (
        select(Ticket.installer, func.count())
        .where(_vivos(), Ticket.installer.is_not(None), Ticket.installer != "")
        .group_by(Ticket.installer)
        .order_by(func.count().desc(), Ticket.installer)
    )
    return [{"nome": nome, "obras": total} for nome, total in sessao.execute(consulta)]


def _periodo(de: date | None, ate: date | None) -> tuple[date, date]:
    """Resolve o período pedido, com padrão e teto."""
    if de is None:
        de = date.today()
    if ate is None:
        ate = de + timedelta(days=JANELA_PADRAO - 1)
    if ate < de:
        raise DadosInvalidos("A data final não pode ser anterior à inicial.")
    if (ate - de).days + 1 > MAX_DIAS:
        raise DadosInvalidos(f"O período não pode passar de {MAX_DIAS} dias.")
    return de, ate


def _obra_json(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "title": ticket.title,
        "tower": ticket.tower,
        "assignee": ticket.assignee,
        "external_id": ticket.external_id,
        "start_date": ticket.start_date.isoformat() if ticket.start_date else None,
        "end_date": ticket.end_date.isoformat() if ticket.end_date else None,
    }


def agenda(
    sessao: Session,
    *,
    instalador: str,
    de: date | None = None,
    ate: date | None = None,
) -> dict:
    """Dia a dia do instalador no período, com as obras de cada dia."""
    instalador = instalador.strip()
    if not instalador:
        raise DadosInvalidos("Escolha um instalador.")
    de, ate = _periodo(de, ate)

    # Interseção, não "começa dentro": uma obra de 16/11 a 27/11 tem que
    # aparecer numa consulta do dia 20, e `start_date BETWEEN de AND ate` a
    # deixaria de fora.
    consulta = select(Ticket).where(
        _vivos(),
        Ticket.installer == instalador,
        Ticket.start_date.is_not(None),
        Ticket.end_date.is_not(None),
        Ticket.start_date <= ate,
        Ticket.end_date >= de,
    )
    obras = list(sessao.scalars(consulta))

    dias = []
    atual = de
    while atual <= ate:
        do_dia = [o for o in obras if o.start_date <= atual <= o.end_date]
        dias.append(
            {
                "data": atual.isoformat(),
                "fim_de_semana": atual.weekday() >= 5,
                "obras": [_obra_json(o) for o in do_dia],
            }
        )
        atual += timedelta(days=1)

    # Obras do instalador que não entram em dia nenhum. Sem esse número a
    # agenda parece mais vazia do que é.
    sem_data = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            _vivos(),
            Ticket.installer == instalador,
            Ticket.start_date.is_(None),
        )
    )

    return {
        "instalador": instalador,
        "de": de.isoformat(),
        "ate": ate.isoformat(),
        "dias": dias,
        "obras_no_periodo": len(obras),
        "dias_com_obra": sum(1 for d in dias if d["obras"]),
        "sem_data": int(sem_data or 0),
    }
