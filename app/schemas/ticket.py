"""Entrada validada para criar e editar tickets.

A validação mora aqui, antes do serviço: título vazio, prioridade fora da
lista ou data impossível são recusados na fronteira, não no banco.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, field_validator

from app.database.models import Prioridade


def _limpar(valor: str | None) -> str | None:
    """Tira espaços das pontas e trata string vazia como ausência."""
    if valor is None:
        return None
    valor = valor.strip()
    return valor or None


class TicketCriar(BaseModel):
    """Campos para criar um ticket. Só o título é obrigatório."""

    model_config = ConfigDict(extra="forbid")

    title: str
    description: str | None = None
    priority: Prioridade = Prioridade.MEDIA
    due_date: date | None = None
    assignee: str | None = None
    category: str | None = None
    # Sem status, o ticket nasce na primeira coluna (Backlog).
    status_id: int | None = None
    # Preenchidos só pela importação (Fase 3).
    source_import_id: int | None = None
    external_id: str | None = None

    @field_validator("title")
    @classmethod
    def _titulo_nao_vazio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("O título do ticket não pode ser vazio.")
        return valor

    @field_validator("description", "assignee", "category", "external_id")
    @classmethod
    def _opcionais(cls, valor: str | None) -> str | None:
        return _limpar(valor)


class TicketMover(BaseModel):
    """Destino de um arrasto no Kanban: coluna e índice onde soltar."""

    model_config = ConfigDict(extra="forbid")

    coluna_id: int
    # Índice 0-based na coluna destino; ausente joga o card no fim.
    posicao: int | None = None


class TicketEditar(BaseModel):
    """Campos editáveis. Só o que for enviado é alterado (`exclude_unset`)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    description: str | None = None
    priority: Prioridade | None = None
    due_date: date | None = None
    assignee: str | None = None
    category: str | None = None

    @field_validator("title")
    @classmethod
    def _titulo_nao_vazio(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            raise ValueError("O título do ticket não pode ser vazio.")
        return valor

    @field_validator("description", "assignee", "category")
    @classmethod
    def _opcionais(cls, valor: str | None) -> str | None:
        return _limpar(valor)
