"""Ferramentas de leitura que o modelo pode chamar. Nenhuma altera o banco.

Cada função recebe uma sessão e devolve dados já em JSON. As declarações
(`DECLARACOES`) descrevem as ferramentas para o modelo no formato de
function-calling. `FERRAMENTAS` liga o nome ao código.

Só leitura: é o que garante que, nesta fase, o assistente não muda nada.
"""

from __future__ import annotations

from typing import Callable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models import ColunaKanban, Prioridade, Ticket
from app.services import dashboard_service

LIMITE_BUSCA = 50


def resumo_demandas(sessao: Session) -> dict:
    """Resumo numérico: total, por prioridade, por coluna, por responsável, por dia."""
    return dashboard_service.resumo(sessao)


def listar_colunas(sessao: Session) -> list[dict]:
    """Colunas do quadro com a contagem de demandas em cada uma."""
    return dashboard_service.resumo(sessao)["por_coluna"]


def buscar_demandas(
    sessao: Session,
    *,
    busca: str | None = None,
    prioridade: str | None = None,
    limite: int = 10,
) -> list[dict]:
    """Busca demandas por texto e/ou prioridade. Devolve no máximo `limite`."""
    filtros = [Ticket.excluido_em.is_(None)]
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        filtros.append(
            or_(
                Ticket.title.ilike(termo),
                Ticket.assignee.ilike(termo),
                Ticket.category.ilike(termo),
                Ticket.external_id.ilike(termo),
            )
        )
    if prioridade:
        try:
            filtros.append(Ticket.priority == Prioridade(prioridade))
        except ValueError:
            pass  # prioridade inválida: ignora o filtro

    try:
        teto = max(1, min(int(limite), LIMITE_BUSCA))
    except (TypeError, ValueError):
        teto = 10

    nomes = {c.id: c.name for c in sessao.scalars(select(ColunaKanban))}
    tickets = sessao.scalars(
        select(Ticket).where(*filtros).order_by(Ticket.position, Ticket.id).limit(teto)
    ).all()
    return [
        {
            "id": t.id,
            "titulo": t.title,
            "prioridade": t.priority.value,
            "responsavel": t.assignee,
            "categoria": t.category,
            "coluna": nomes.get(t.status_id),
            "prazo": t.due_date.isoformat() if t.due_date else None,
            "numero": t.external_id,
        }
        for t in tickets
    ]


# Ligação nome -> função. Só leitura.
FERRAMENTAS: dict[str, Callable[..., object]] = {
    "resumo_demandas": resumo_demandas,
    "listar_colunas": listar_colunas,
    "buscar_demandas": buscar_demandas,
}

# Descrição das ferramentas para o modelo (function-calling).
DECLARACOES: list[dict] = [
    {
        "name": "resumo_demandas",
        "description": (
            "Resumo numérico de todas as demandas: total, contagem por prioridade, "
            "por coluna do quadro, por responsável e por dia de criação."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "listar_colunas",
        "description": "Lista as colunas do quadro com a contagem de demandas em cada.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "buscar_demandas",
        "description": (
            "Busca demandas por texto (título, responsável, número, categoria/estado) "
            "e/ou por prioridade. Use para responder sobre demandas específicas."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "busca": {
                    "type": "string",
                    "description": "Texto a procurar no título, responsável, número ou categoria.",
                },
                "prioridade": {
                    "type": "string",
                    "enum": ["baixa", "media", "alta", "critica"],
                },
                "limite": {
                    "type": "integer",
                    "description": "Máximo de demandas a devolver (até 50).",
                },
            },
        },
    },
]
