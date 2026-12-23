"""Entrada e saída da importação, validadas na fronteira.

`MapeamentoColunas` diz qual coluna da planilha alimenta cada campo do ticket.
Só o título é obrigatório — é o único campo que o ticket não dispensa.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.ticket import _uf


class MapeamentoColunas(BaseModel):
    """De campo do ticket para o nome da coluna na planilha.

    O valor é o nome do cabeçalho na planilha; None (ou ausente) significa que
    aquele campo não vem da importação.
    """

    model_config = ConfigDict(extra="forbid")

    title: str
    description: str | None = None
    priority: str | None = None
    due_date: str | None = None
    assignee: str | None = None
    category: str | None = None
    external_id: str | None = None
    installer: str | None = None
    tower: str | None = None
    address: str | None = None
    point_code: str | None = None
    screens_count: str | None = None
    state: str | None = None
    # Período em que a equipe está na obra. Uma coluna só também serve: o
    # schema do ticket completa a outra ponta e o serviço vira de um dia.
    start_date: str | None = None
    end_date: str | None = None
    # Coluna da planilha que diz em que etapa a demanda está. Define a coluna do
    # Kanban onde o card nasce; sem ela, todo card nasce na primeira.
    status: str | None = None
    # Deriva a prioridade do texto da coluna `priority` por um mapa de valores
    # (ex.: {"vencido": "critica"}). Vem de um preset; vazio = parse direto.
    priority_map: dict[str, str] | None = None
    # De valor da coluna `status` para nome da coluna do Kanban
    # (ex.: {"Finalizada": "Concluído"}). Sem entrada no mapa, o próprio valor
    # da célula é procurado entre os nomes das colunas do quadro.
    status_map: dict[str, str] | None = None

    @field_validator("title")
    @classmethod
    def _titulo_mapeado(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("É obrigatório mapear a coluna do título.")
        return valor

    @field_validator(
        "description",
        "priority",
        "due_date",
        "assignee",
        "category",
        "external_id",
        "status",
        "installer",
        "tower",
        "address",
        "point_code",
        "screens_count",
        "state",
        "start_date",
        "end_date",
    )
    @classmethod
    def _opcionais(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    def colunas_usadas(self) -> list[str]:
        """Todos os cabeçalhos que o mapeamento referencia (sem repetição)."""
        campos = (
            self.title,
            self.description,
            self.priority,
            self.due_date,
            self.assignee,
            self.category,
            self.external_id,
            self.status,
            self.installer,
            self.tower,
            self.address,
            self.point_code,
            self.screens_count,
            self.state,
            self.start_date,
            self.end_date,
        )
        vistos: list[str] = []
        for coluna in campos:
            if coluna and coluna not in vistos:
                vistos.append(coluna)
        return vistos


class ArquivoRecebido(BaseModel):
    """Arquivo que o frontend envia: nome e conteúdo em base64.

    Base64 em vez de multipart para não depender de `python-multipart`: o
    arquivo é local e pequeno, e o corpo JSON mantém a rota simples.
    """

    model_config = ConfigDict(extra="forbid")

    nome: str
    conteudo_b64: str

    @field_validator("nome")
    @classmethod
    def _nome_nao_vazio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("O nome do arquivo é obrigatório.")
        return valor


class PedidoValores(ArquivoRecebido):
    """Arquivo mais o nome de uma coluna, para listar os valores distintos dela.

    A tela usa isso para montar o "de/para" entre as situações da planilha e as
    colunas do quadro.
    """

    coluna: str

    @field_validator("coluna")
    @classmethod
    def _coluna_nao_vazia(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Informe a coluna da planilha.")
        return valor


class PedidoImportacao(ArquivoRecebido):
    """Arquivo mais o mapeamento de colunas, para prévia e gravação."""

    mapa: MapeamentoColunas
    # Praça padrão aplicada apenas às linhas sem estado na planilha.
    estado_padrao: str | None = None

    @field_validator("estado_padrao")
    @classmethod
    def _validar_estado_padrao(cls, valor: str | None) -> str | None:
        return _uf(valor)
