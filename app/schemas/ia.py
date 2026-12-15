"""Entrada do assistente de IA."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.ticket import _uf


class MensagemEntrada(BaseModel):
    """Uma mensagem do usuário para o assistente, numa conversa opcional."""

    model_config = ConfigDict(extra="forbid")

    texto: str
    conversa_id: int | None = None
    # Praça ativa no topo da interface (ex.: "PE", "RS", "PR"). None = todas.
    estado: str | None = None

    @field_validator("texto")
    @classmethod
    def _nao_vazio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("A mensagem não pode ser vazia.")
        return valor

    @field_validator("estado")
    @classmethod
    def _validar_estado(cls, valor: str | None) -> str | None:
        return _uf(valor)
