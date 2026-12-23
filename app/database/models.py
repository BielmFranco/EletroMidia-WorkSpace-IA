"""Modelos do banco (SQLAlchemy 2).

Decisões que valem para todas as tabelas:

- **id inteiro sequencial** (decisão do usuário, 15/11/2026). Simples e legível
  para um app local de um usuário; se um dia houver sincronização entre
  máquinas, vira migração.
- **Datas em UTC**, sempre com fuso. A conversão para Brasília acontece só na
  tela — o banco nunca guarda horário local, senão somar/comparar vira armadilha.
- **Enums armazenados pelo valor legível** (`"baixa"`, não um número), com
  CHECK no banco: valor fora da lista é recusado pelo próprio SQLite.
- **Exclusão de ticket é soft delete** (decisão do usuário): o registro ganha
  `excluido_em` e some das telas, mas continua no banco e é recuperável.
"""

from __future__ import annotations

import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def agora() -> datetime:
    """Instante atual em UTC, com fuso. Nunca horário local."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base declarativa de todos os modelos."""


# --- Enums -----------------------------------------------------------------
# str + Enum: o membro se compara como texto e serializa como o próprio valor.


class Prioridade(str, enum.Enum):
    BAIXA = "baixa"
    MEDIA = "media"
    ALTA = "alta"
    CRITICA = "critica"


class OrigemAlteracao(str, enum.Enum):
    """Quem fez a mudança registrada no histórico.

    `IA` só aparece depois de uma proposta aprovada pelo usuário (Fase 7) —
    é o que torna a autoria da IA auditável.
    """

    MANUAL = "manual"
    IA = "ia"
    IMPORTACAO = "importacao"


class StatusImportacao(str, enum.Enum):
    CONCLUIDA = "concluida"
    ERRO = "erro"
    PARCIAL = "parcial"


class PapelMensagem(str, enum.Enum):
    USUARIO = "user"
    ASSISTENTE = "assistant"
    SISTEMA = "system"


class StatusProposta(str, enum.Enum):
    PENDENTE = "pendente"
    APROVADA = "aprovada"
    REJEITADA = "rejeitada"
    EXPIRADA = "expirada"
    EXECUTADA = "executada"


class CadernoDiario(str, enum.Enum):
    """Os quatro cadernos temáticos da aba Diário."""

    ANOTACOES = "anotacoes"
    PAUTA = "pauta"
    LEMBRETES = "lembretes"
    PAINEL_GERAL = "painel_geral"


def _enum(tipo: type[enum.Enum]) -> Enum:
    """Coluna Enum guardada como texto do valor, com CHECK no banco.

    `native_enum=False` força VARCHAR + CHECK em vez de depender de um tipo
    ENUM nativo (que o SQLite não tem). `values_callable` grava o valor
    (`"baixa"`) e não o nome do membro (`"BAIXA"`).
    """
    return Enum(
        tipo,
        native_enum=False,
        validate_strings=True,
        values_callable=lambda e: [membro.value for membro in e],
    )


# --- Kanban ----------------------------------------------------------------


class ColunaKanban(Base):
    """Coluna do quadro. O status do ticket é esta linha, não um texto solto."""

    __tablename__ = "kanban_columns"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # A coluna de "instalação marcada": card que ganha data de instalação anda
    # para ela (ver ticket_service.encaminhar_para_instalacao). No máximo uma
    # coluna tem a marca. É campo, e não o nome, para renomear não desligar.
    marca_instalacao: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    __table_args__ = (UniqueConstraint("name", name="uq_coluna_nome"),)

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="status")


# --- Instaladores ----------------------------------------------------------


class Instalador(Base):
    """Instalador cadastrado: a equipe de campo que o card escolhe e a agenda lista.

    O card guarda o nome (`tickets.installer`), não um id — a importação traz
    texto, e tirar alguém do cadastro não pode apagar quem fez cada obra.
    """

    __tablename__ = "installers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )

    __table_args__ = (UniqueConstraint("name", name="uq_instalador_nome"),)


# --- Importações -----------------------------------------------------------


class Importacao(Base):
    """Um arquivo de planilha processado. Dá rastreabilidade ao ticket."""

    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )
    records_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Cards que já existiam e foram atualizados por esta importação. Separado
    # de `records_count` para a tela não confundir criado com atualizado.
    updated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[StatusImportacao] = mapped_column(
        _enum(StatusImportacao), nullable=False
    )

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="origem")


# --- Tickets ---------------------------------------------------------------


class Ticket(Base):
    """A demanda. Centro do sistema."""

    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Status é FK: renomear a coluna no Kanban não deixa o ticket órfão.
    status_id: Mapped[int] = mapped_column(
        ForeignKey("kanban_columns.id", ondelete="RESTRICT"), nullable=False
    )
    priority: Mapped[Prioridade] = mapped_column(
        _enum(Prioridade), default=Prioridade.MEDIA, nullable=False
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # A empresa de elevadores responsável pela obra (OTIS, VITALTEC...). Na tela
    # aparece como "Empresa"; o nome da coluna ficou do tempo em que o campo
    # ainda não tinha dono definido.
    assignee: Mapped[str | None] = mapped_column(String(160), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Quem executa o serviço, e a torre ou bloco dentro do empreendimento.
    # Instalador é pessoa; `assignee` é empresa. São eixos diferentes de
    # consulta, e juntá-los inviabilizaria a agenda.
    installer: Mapped[str | None] = mapped_column(String(160), nullable=True)
    tower: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    point_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    screens_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # UF da obra. Campo próprio porque a operação atravessa estados e isso é um
    # eixo de consulta ("o que está em PE?"), não a categoria do card.
    state: Mapped[str | None] = mapped_column(String(2), nullable=True)

    # Período do serviço: os dias em que a equipe está na obra. Nada a ver com
    # `due_date`, que é prazo de contrato. Uma obra ocupa TODOS os dias entre
    # as duas datas — é por isso que são duas colunas e não uma.
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Rastreabilidade da importação de origem.
    source_import_id: Mapped[int | None] = mapped_column(
        ForeignKey("imports.id", ondelete="SET NULL"), nullable=True
    )
    # Identificador do registro na planilha de origem: evita reimportar duplicado.
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Ordem do card dentro da coluna.
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, onupdate=agora, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Soft delete: preenchido esconde o ticket das telas, sem apagá-lo.
    excluido_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    status: Mapped["ColunaKanban"] = relationship(back_populates="tickets")
    origem: Mapped["Importacao | None"] = relationship(back_populates="tickets")
    historico: Mapped[list["HistoricoTicket"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="HistoricoTicket.changed_at",
    )

    __table_args__ = (
        # external_id só é único dentro da mesma importação.
        UniqueConstraint(
            "source_import_id", "external_id", name="uq_ticket_origem_externo"
        ),
    )


class HistoricoTicket(Base):
    """Toda alteração de um ticket, com quem a fez. Nunca é editado."""

    __tablename__ = "ticket_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[OrigemAlteracao] = mapped_column(
        _enum(OrigemAlteracao), nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )

    ticket: Mapped["Ticket"] = relationship(back_populates="historico")


# --- IA (criadas vazias agora; usadas nas fases 6 e 7) ---------------------


class ConversaIA(Base):
    __tablename__ = "ai_conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )

    mensagens: Mapped[list["MensagemIA"]] = relationship(
        back_populates="conversa", cascade="all, delete-orphan"
    )


class MensagemIA(Base):
    __tablename__ = "ai_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[PapelMensagem] = mapped_column(_enum(PapelMensagem), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )

    conversa: Mapped["ConversaIA"] = relationship(back_populates="mensagens")


class PropostaAcaoIA(Base):
    """Alteração que a IA preparou e aguarda aprovação do usuário (Fase 7).

    `payload` é o JSON da ação. `expires_at` e `status` existem para impedir
    execução de proposta velha ou já aplicada.
    """

    __tablename__ = "ai_action_proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[StatusProposta] = mapped_column(
        _enum(StatusProposta), default=StatusProposta.PENDENTE, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    executed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


# --- Diário -----------------------------------------------------------------


class EntradaDiario(Base):
    """Registro de um dos quatro cadernos do Diário.

    No Painel Geral, `resposta_ia` guarda o cruzamento automático gerado a
    partir do contexto de Kanban/Agenda + entradas recentes dos outros três
    cadernos, mantendo o histórico completo de anotação → leitura → evolução.
    """

    __tablename__ = "diario_entradas"

    id: Mapped[int] = mapped_column(primary_key=True)
    caderno: Mapped[CadernoDiario] = mapped_column(
        _enum(CadernoDiario), nullable=False, index=True
    )
    data_referencia: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    titulo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    conteudo: Mapped[str] = mapped_column(Text, nullable=False)
    # JSON estruturado para Pauta de reunião (tópicos, decisões, pendências).
    detalhes_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    prioritario: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    concluido: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    state: Mapped[str | None] = mapped_column(String(2), nullable=True, index=True)
    resposta_ia: Mapped[str | None] = mapped_column(Text, nullable=True)
    ia_motor: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ia_modelo: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ia_erro: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora, onupdate=agora, nullable=False
    )
