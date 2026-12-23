"""Entrada validada para criar e editar tickets.

A validação mora aqui, antes do serviço: título vazio, prioridade fora da
lista ou data impossível são recusados na fronteira, não no banco.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.database.models import Prioridade


def _limpar(valor: str | None) -> str | None:
    """Tira espaços das pontas e trata string vazia como ausência."""
    if valor is None:
        return None
    valor = valor.strip()
    return valor or None


def _uf(valor: str | None) -> str | None:
    """Normaliza a UF: duas letras maiúsculas. Valor fora disso é recusado.

    A planilha escreve "PE", "pr", " SP "; o filtro precisa de uma forma só,
    senão "PE" e "pe" viram dois estados diferentes na lista.
    """
    valor = _limpar(valor)
    if valor is None:
        return None
    valor = valor.upper()
    if len(valor) != 2 or not valor.isalpha():
        raise ValueError(f"Estado inválido: {valor!r}. Use a sigla, como PE ou SP.")
    return valor


def _ajustar_periodo(dados):
    """Normaliza o par início/fim do serviço antes de qualquer consulta.

    Uma data sozinha vira os dois extremos: um serviço de um dia. Guardar as
    duas pontas sempre preenchidas deixa a agenda e o filtro de período como
    uma comparação simples, sem tratar `None` em cada consulta.

    Fim antes do início é recusado aqui, na fronteira, e não no banco.
    """
    if dados.start_date is None and dados.end_date is not None:
        dados.start_date = dados.end_date
    elif dados.end_date is None and dados.start_date is not None:
        dados.end_date = dados.start_date
    elif dados.start_date is not None and dados.end_date is not None:
        if dados.end_date < dados.start_date:
            raise ValueError(
                "O fim do serviço não pode ser anterior ao início."
            )
    return dados


class TicketCriar(BaseModel):
    """Campos para criar um ticket. Só o título é obrigatório."""

    model_config = ConfigDict(extra="forbid")

    title: str
    description: str | None = None
    priority: Prioridade = Prioridade.MEDIA
    due_date: date | None = None
    assignee: str | None = None
    category: str | None = None
    installer: str | None = None
    tower: str | None = None
    address: str | None = None
    point_code: str | None = None
    screens_count: int | None = None
    state: str | None = None
    # Período do serviço. Ver `_periodo_coerente`: uma data só vale por um dia.
    start_date: date | None = None
    end_date: date | None = None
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

    @field_validator(
        "description",
        "assignee",
        "category",
        "external_id",
        "installer",
        "tower",
        "address",
        "point_code",
    )
    @classmethod
    def _opcionais(cls, valor: str | None) -> str | None:
        return _limpar(valor)

    @field_validator("state")
    @classmethod
    def _estado(cls, valor: str | None) -> str | None:
        return _uf(valor)

    @model_validator(mode="after")
    def _periodo_coerente(self) -> "TicketCriar":
        return _ajustar_periodo(self)


class PedidoExclusaoLote(BaseModel):
    """O que mandar para a lixeira de uma vez. Dois modos, um por vez.

    `ids` é a escolha explícita: o usuário marcou estes cards na tela e são
    exatamente estes que somem.

    `esperado` é o modo "tudo que bate no filtro", para quando o conjunto é
    grande demais para marcar a mão. O número é quantos a tela mostrou no
    momento da confirmação, e a rota recusa se não bater — ninguém deve
    excluir um conjunto diferente do que leu.
    """

    model_config = ConfigDict(extra="forbid")

    ids: list[int] | None = None
    esperado: int | None = None

    @model_validator(mode="after")
    def _um_modo_so(self) -> "PedidoExclusaoLote":
        if (self.ids is None) == (self.esperado is None):
            raise ValueError("Informe os cards escolhidos ou o total do filtro.")
        if self.ids is not None and not self.ids:
            raise ValueError("Nenhum card foi escolhido.")
        if self.esperado is not None and self.esperado < 0:
            raise ValueError("O total do filtro não pode ser negativo.")
        return self


class PedidoMoverLote(BaseModel):
    """Cards marcados na tela e a coluna para onde todos vão."""

    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(min_length=1, max_length=2000)
    coluna_id: int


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
    installer: str | None = None
    tower: str | None = None
    address: str | None = None
    point_code: str | None = None
    screens_count: int | None = None
    state: str | None = None
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("title")
    @classmethod
    def _titulo_nao_vazio(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            raise ValueError("O título do ticket não pode ser vazio.")
        return valor

    @field_validator("description", "assignee", "category", "installer", "tower", "address", "point_code")
    @classmethod
    def _opcionais(cls, valor: str | None) -> str | None:
        return _limpar(valor)

    @field_validator("state")
    @classmethod
    def _estado(cls, valor: str | None) -> str | None:
        return _uf(valor)

    @model_validator(mode="after")
    def _periodo_coerente(self) -> "TicketEditar":
        return _ajustar_periodo(self)
