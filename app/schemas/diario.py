"""Contratos de entrada e validação da aba Diário."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.database.models import CadernoDiario
from app.schemas.ticket import _limpar, _uf


class DetalhesPauta(BaseModel):
    """Campos estruturados do caderno Pauta de reunião."""

    model_config = ConfigDict(extra="forbid")

    topicos: str | None = None
    decisoes: str | None = None
    pendencias: str | None = None

    @field_validator("topicos", "decisoes", "pendencias")
    @classmethod
    def _limpar_campos(cls, valor: str | None) -> str | None:
        return _limpar(valor)


class EntradaDiarioCriar(BaseModel):
    """Payload para criar registro em um dos quatro cadernos do Diário."""

    model_config = ConfigDict(extra="forbid")

    caderno: CadernoDiario
    data_referencia: date | None = None
    titulo: str | None = None
    conteudo: str = ""
    detalhes: DetalhesPauta | None = None
    prioritario: bool = False
    concluido: bool = False
    state: str | None = None
    # Parâmetros opcionais para o cruzamento no Painel Geral.
    gerar_cruzamento: bool = True
    dias_contexto: int = Field(default=7, ge=1, le=30)

    @field_validator("titulo")
    @classmethod
    def _limpar_titulo(cls, valor: str | None) -> str | None:
        limpo = _limpar(valor)
        if limpo and len(limpo) > 200:
            raise ValueError("O título pode ter no máximo 200 caracteres.")
        return limpo

    @field_validator("state")
    @classmethod
    def _validar_estado(cls, valor: str | None) -> str | None:
        return _uf(valor)

    @model_validator(mode="after")
    def _conteudo_ou_pauta(self) -> "EntradaDiarioCriar":
        self.conteudo = (self.conteudo or "").strip()
        if self.caderno is CadernoDiario.PAUTA:
            tem_pauta = bool(
                self.detalhes
                and (
                    self.detalhes.topicos
                    or self.detalhes.decisoes
                    or self.detalhes.pendencias
                )
            )
            if not self.conteudo and not tem_pauta and not self.titulo:
                raise ValueError("Preencha o assunto ou os tópicos da pauta.")
        elif not self.conteudo:
            raise ValueError("Escreva uma anotação antes de salvar.")
        return self


class EntradaDiarioEditar(BaseModel):
    """Campos editáveis de uma entrada do Diário."""

    model_config = ConfigDict(extra="forbid")

    data_referencia: date | None = None
    titulo: str | None = None
    conteudo: str | None = None
    detalhes: DetalhesPauta | None = None
    prioritario: bool | None = None
    concluido: bool | None = None
    state: str | None = None

    @field_validator("titulo")
    @classmethod
    def _limpar_titulo(cls, valor: str | None) -> str | None:
        limpo = _limpar(valor)
        if limpo and len(limpo) > 200:
            raise ValueError("O título pode ter no máximo 200 caracteres.")
        return limpo

    @field_validator("conteudo")
    @classmethod
    def _limpar_conteudo(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return valor.strip()

    @field_validator("state")
    @classmethod
    def _validar_estado(cls, valor: str | None) -> str | None:
        return _uf(valor)
