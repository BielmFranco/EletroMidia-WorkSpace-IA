"""O painel de abertura: visão geral, fluxo por período e resumo de um dia.

Mesma regra do resto do app: todo número sai do banco. Banco vazio devolve
zeros e listas vazias — a tela decide como mostrar o vazio.

"Dia" aqui é o dia do RELÓGIO DA MÁQUINA, não o dia em UTC. O banco grava os
instantes em UTC; um card criado às 22h em Recife cai no dia seguinte em UTC,
e o painel diria que ele foi criado amanhã. Por isso toda conta de dia passa
por `_dia_local`. O fuso é parâmetro para o teste poder fixá-lo.

Cards na lixeira ficam fora de todas as contas, exceto de "excluídas no dia".
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone, tzinfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import DadosInvalidos
from app.database.models import HistoricoTicket, Prioridade, Ticket
from app.services import dashboard_service, kanban_service

LIMITE_EVENTOS = 100

# Nome que a tela mostra para cada campo do histórico de edição.
ROTULO_CAMPO = {
    "title": "Título",
    "priority": "Prioridade",
    "assignee": "Empresa",
    "installer": "Instalador",
    "start_date": "Data de instalação",
    "end_date": "Fim do serviço",
    "due_date": "Data limite",
    "address": "Endereço",
    "point_code": "Cód. Ponto",
    "screens_count": "Telas",
    "category": "Categoria",
    "tower": "Torre",
    "state": "Estado",
    "description": "Descrição",
}


# --- Tempo ---------------------------------------------------------------------


def _fuso(fuso: tzinfo | None) -> tzinfo:
    """O fuso da máquina, quando nenhum é pedido."""
    return fuso or datetime.now().astimezone().tzinfo


def _dia_local(instante: datetime | None, fuso: tzinfo) -> date | None:
    """O dia, no relógio local, de um instante gravado em UTC.

    O SQLite devolve o instante sem fuso; ele foi gravado em UTC.
    """
    if instante is None:
        return None
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    return instante.astimezone(fuso).date()


def _hoje(hoje: date | None, fuso: tzinfo) -> date:
    return hoje or datetime.now(fuso).date()


def _limites_utc(dia: date, fuso: tzinfo) -> tuple[datetime, datetime]:
    """Meia-noite a meia-noite do dia local, em UTC sem fuso (como no banco)."""
    inicio = datetime.combine(dia, time.min, tzinfo=fuso).astimezone(timezone.utc)
    fim = inicio + timedelta(days=1)
    return inicio.replace(tzinfo=None), fim.replace(tzinfo=None)


def _uf_limpa(estado: str | None) -> str | None:
    if not estado or not estado.strip():
        return None
    return estado.strip().upper()


def _vivos(sessao: Session, estado: str | None = None) -> list[Ticket]:
    conds = [Ticket.excluido_em.is_(None)]
    uf = _uf_limpa(estado)
    if uf:
        conds.append(Ticket.state == uf)
    return list(sessao.scalars(select(Ticket).where(*conds)))


def _final_id(sessao: Session) -> int | None:
    colunas = kanban_service.listar_colunas(sessao)
    return colunas[-1].id if colunas else None


# --- Visão geral -----------------------------------------------------------------


def visao(
    sessao: Session,
    *,
    hoje: date | None = None,
    fuso: tzinfo | None = None,
    estado: str | None = None,
) -> dict:
    """Os indicadores do topo do painel e os alertas."""
    fuso = _fuso(fuso)
    hoje = _hoje(hoje, fuso)
    uf = _uf_limpa(estado)
    tickets = _vivos(sessao, uf)
    final = _final_id(sessao)

    abertos = [t for t in tickets if t.status_id != final]
    criados = [_dia_local(t.created_at, fuso) for t in tickets]
    concluidos = [_dia_local(t.completed_at, fuso) for t in tickets if t.status_id == final]

    segunda = hoje - timedelta(days=hoje.weekday())
    domingo = segunda + timedelta(days=6)
    com_data = [t for t in tickets if t.start_date is not None]

    criticas = [t for t in abertos if t.priority == Prioridade.CRITICA]
    vencidos = [t for t in abertos if t.due_date is not None and t.due_date < hoje]
    limite_7d = hoje + timedelta(days=7)
    vencendo_7d = [
        t for t in abertos if t.due_date is not None and hoje <= t.due_date <= limite_7d
    ]
    criticas_sem_instalador = [t for t in criticas if not (t.installer or "").strip()]

    por_prioridade = [
        {
            "prioridade": p.value,
            "total": sum(1 for t in abertos if t.priority == p),
        }
        for p in dashboard_service.ORDEM_PRIORIDADE
    ]

    alertas = []
    if vencidos:
        alertas.append(
            {
                "nivel": "risco",
                "texto": f"{len(vencidos)} obra(s) com prazo de contrato vencido e ainda em aberto.",
                "destino": "kanban",
            }
        )
    if vencendo_7d:
        alertas.append(
            {
                "nivel": "atencao",
                "texto": f"{len(vencendo_7d)} obra(s) com data limite nos próximos 7 dias.",
                "destino": "kanban",
            }
        )
    if criticas_sem_instalador:
        alertas.append(
            {
                "nivel": "risco",
                "texto": f"{len(criticas_sem_instalador)} demanda(s) crítica(s) sem instalador definido.",
                "destino": "kanban",
            }
        )
    sem_data = len(tickets) - len(com_data)
    if tickets and sem_data:
        alertas.append(
            {
                "nivel": "atencao",
                "texto": f"{sem_data} de {len(tickets)} obra(s) sem data de instalação — fora da agenda.",
                "destino": "agenda",
            }
        )

    return {
        "hoje": hoje.isoformat(),
        "total": len(tickets),
        "abertas": len(abertos),
        "concluidas": len(tickets) - len(abertos),
        "criticas_abertas": len(criticas),
        "criadas_7d": sum(1 for d in criados if d and hoje - timedelta(days=6) <= d <= hoje),
        "criadas_7d_antes": sum(
            1 for d in criados if d and hoje - timedelta(days=13) <= d <= hoje - timedelta(days=7)
        ),
        "concluidas_30d": sum(
            1 for d in concluidos if d and hoje - timedelta(days=29) <= d <= hoje
        ),
        "instalacoes_semana": sum(
            1 for t in com_data if t.start_date <= domingo and (t.end_date or t.start_date) >= segunda
        ),
        "semana": {"de": segunda.isoformat(), "ate": domingo.isoformat()},
        "com_data": len(com_data),
        "sem_data": sem_data,
        "prazo_vencido": len(vencidos),
        "prazo_7_dias": len(vencendo_7d),
        "colunas": len(kanban_service.listar_colunas(sessao)),
        "por_prioridade_abertas": por_prioridade,
        "por_coluna": dashboard_service._por_coluna(sessao, estado=uf),
        "por_empresa": dashboard_service._por_responsavel(sessao, estado=uf),
        "alertas": alertas,
        "estado": uf,
    }


# --- Resumo de um dia ---------------------------------------------------------------


def _detalhe(evento: HistoricoTicket, nomes_colunas: dict[int, str]) -> str:
    """O que mudou, em português, a partir da linha crua do histórico."""
    if evento.action == "movido":
        de = nomes_colunas.get(_inteiro(evento.old_value), evento.old_value or "?")
        para = nomes_colunas.get(_inteiro(evento.new_value), evento.new_value or "?")
        return f"{de} → {para}"
    if evento.action == "editado" and evento.new_value and "=" in evento.new_value:
        campo, _, novo = evento.new_value.partition("=")
        _, _, antigo = (evento.old_value or "").partition("=")
        rotulo = ROTULO_CAMPO.get(campo, campo)
        return f"{rotulo}: {_valor(antigo)} → {_valor(novo)}"
    return evento.new_value or ""


def _inteiro(texto: str | None) -> int | None:
    try:
        return int(texto) if texto is not None else None
    except ValueError:
        return None


def _valor(texto: str) -> str:
    """Valor de campo legível: vazio vira travessão, data ISO vira dd/mm/aaaa."""
    if texto in ("", "None"):
        return "—"
    try:
        return date.fromisoformat(texto).strftime("%d/%m/%Y")
    except ValueError:
        return texto


def dia(
    sessao: Session,
    data: date | None = None,
    *,
    fuso: tzinfo | None = None,
    estado: str | None = None,
) -> dict:
    """O que aconteceu num dia: o saldo de demandas, o histórico e as instalações."""
    fuso = _fuso(fuso)
    data = data or _hoje(None, fuso)
    uf = _uf_limpa(estado)
    tickets = _vivos(sessao, uf)
    final = _final_id(sessao)

    criados = [_dia_local(t.created_at, fuso) for t in tickets]
    concluidos = [
        _dia_local(t.completed_at, fuso) if t.status_id == final else None for t in tickets
    ]

    def abertas_ao_fim(ref: date) -> int:
        return sum(
            1 for c, f in zip(criados, concluidos) if c and c <= ref and (f is None or f > ref)
        )

    inicio_utc, fim_utc = _limites_utc(data, fuso)
    cond_excluidas = [Ticket.excluido_em >= inicio_utc, Ticket.excluido_em < fim_utc]
    cond_eventos = [HistoricoTicket.changed_at >= inicio_utc, HistoricoTicket.changed_at < fim_utc]
    if uf:
        cond_excluidas.append(Ticket.state == uf)
        cond_eventos.append(Ticket.state == uf)
    excluidas = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(*cond_excluidas)
    )

    nomes_colunas = {c.id: c.name for c in kanban_service.listar_colunas(sessao)}
    eventos = sessao.execute(
        select(HistoricoTicket, Ticket.title)
        .join(Ticket, Ticket.id == HistoricoTicket.ticket_id)
        .where(*cond_eventos)
        .order_by(HistoricoTicket.changed_at.desc(), HistoricoTicket.id.desc())
        .limit(LIMITE_EVENTOS)
    ).all()

    instalacoes = [
        {
            "id": t.id,
            "title": t.title,
            "installer": t.installer,
            "assignee": t.assignee,
            "coluna": nomes_colunas.get(t.status_id),
        }
        for t in sorted(tickets, key=lambda t: ((t.installer or "~"), t.title))
        if t.start_date and t.start_date <= data <= (t.end_date or t.start_date)
    ]

    return {
        "data": data.isoformat(),
        "abertas_inicio": abertas_ao_fim(data - timedelta(days=1)),
        "criadas": sum(1 for d in criados if d == data),
        "concluidas": sum(1 for d in concluidos if d == data),
        "excluidas": int(excluidas or 0),
        "abertas_fim": abertas_ao_fim(data),
        "eventos": [
            {
                "hora": _hora_local(evento.changed_at, fuso),
                "titulo": titulo,
                "acao": evento.action,
                "detalhe": _detalhe(evento, nomes_colunas),
                "origem": evento.source.value if hasattr(evento.source, "value") else str(evento.source),
            }
            for evento, titulo in eventos
        ],
        "instalacoes": instalacoes,
    }


def _hora_local(instante: datetime, fuso: tzinfo) -> str:
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    return instante.astimezone(fuso).strftime("%H:%M")
