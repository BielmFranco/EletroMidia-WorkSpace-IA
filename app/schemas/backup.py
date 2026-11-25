"""Entrada das rotas de cópia de segurança."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PedidoRestauracao(BaseModel):
    """Qual cópia restaurar.

    O nome é só um rótulo: o serviço o confronta com as cópias que realmente
    existem na pasta de backups antes de tocar em qualquer arquivo.
    """

    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=1, max_length=200)
