"""Entrada validada para editar as colunas do quadro.

O nome chega do teclado do usuário: a forma (vazio, tamanho, espaço solto)
é recusada aqui; a regra de negócio (nome repetido, limite de colunas) fica
no serviço, que é quem enxerga o quadro inteiro.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.services.kanban_service import TAMANHO_NOME


class ColunaNome(BaseModel):
    """Nome de coluna, para criar ou renomear."""

    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=1, max_length=TAMANHO_NOME)


class ColunaMover(BaseModel):
    """Índice de destino da coluna no quadro, contando do zero."""

    model_config = ConfigDict(extra="forbid")

    posicao: int = Field(ge=0)
