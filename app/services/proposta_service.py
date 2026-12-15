"""Propostas de alteração que o Consultor prepara e o usuário aprova.

Regra do projeto: o modelo nunca executa. Ele só chama `preparar_mover_card`,
que grava uma proposta pendente — nenhum card anda. Quem move é `aprovar`,
chamado pela rota que o clique em "Aprovar" aciona, e que confere tudo de novo
no backend: proposta pendente, dentro do prazo, card vivo e ainda na coluna de
onde a proposta disse que ele sairia. Se o quadro mudou entre a proposta e o
clique, nada anda e o usuário vê o porquê.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OperacaoNaoPermitida, RecursoNaoEncontrado
from app.database.models import (
    ColunaKanban,
    OrigemAlteracao,
    PropostaAcaoIA,
    StatusProposta,
    Ticket,
    agora,
)
from app.services import ticket_service

ACAO_MOVER = "mover_card"
# Proposta velha não executa: o quadro pode ter mudado de lá para cá.
VALIDADE = timedelta(minutes=30)
MAX_CANDIDATOS = 5


def _normal(texto: str | None) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[\"'“”‘’]", " ", sem_acento).lower().split())


def _achar_coluna(sessao: Session, nome: str) -> tuple[ColunaKanban | None, list[str]]:
    colunas = list(sessao.scalars(select(ColunaKanban).order_by(ColunaKanban.position)))
    alvo = _normal(nome)
    alvo = re.sub(r"^(a |na |coluna |a coluna |na coluna )", "", alvo)
    exatas = [c for c in colunas if _normal(c.name) == alvo]
    if exatas:
        return exatas[0], []
    parciais = [c for c in colunas if alvo and (alvo in _normal(c.name) or _normal(c.name) in alvo)]
    if len(parciais) == 1:
        return parciais[0], []
    return None, [c.name for c in colunas]


def _achar_card(
    sessao: Session,
    termo: str,
    colunas: list[ColunaKanban],
    *,
    estado: str | None = None,
) -> tuple[Ticket | None, list[str]]:
    """Número exato, título exato ou um único título que contém o termo.

    "X em Backlog" sem aspas chega inteiro como nome do card; se não achar,
    tenta de novo sem o "em <coluna>" do fim.
    """
    conds = [Ticket.excluido_em.is_(None)]
    if estado and estado.strip():
        conds.append(Ticket.state == estado.strip().upper())
    vivos = list(sessao.scalars(select(Ticket).where(*conds)))
    tentativas = [_normal(termo)]
    nomes_colunas = "|".join(re.escape(_normal(c.name)) for c in colunas)
    if nomes_colunas:
        sem_origem = re.sub(rf"\s+(?:em|na|no|da|do|de)\s+(?:coluna\s+)?(?:{nomes_colunas})$", "", tentativas[0])
        if sem_origem != tentativas[0]:
            tentativas.append(sem_origem)

    for alvo in tentativas:
        if not alvo:
            continue
        por_numero = [t for t in vivos if t.external_id and _normal(t.external_id) == alvo]
        if len(por_numero) == 1:
            return por_numero[0], []
        exatos = [t for t in vivos if _normal(t.title) == alvo]
        if len(exatos) == 1:
            return exatos[0], []
        if len(exatos) > 1:
            return None, [f"{t.title} (nº {t.external_id or t.id})" for t in exatos[:MAX_CANDIDATOS]]
        parciais = [t for t in vivos if alvo in _normal(t.title)]
        if len(parciais) == 1:
            return parciais[0], []
        if len(parciais) > 1:
            return None, [t.title for t in parciais[:MAX_CANDIDATOS]]
    return None, []


def preparar_mover(
    sessao: Session, *, card: str, coluna: str, estado: str | None = None
) -> dict:
    """Grava a proposta de mover um card. Não move nada.

    Devolve `proposta` (o que a tela mostra com Aprovar/Cancelar) e `frase`
    para o modelo repetir — ou `erro` dizendo o que faltou.
    """
    if not (card or "").strip() or not (coluna or "").strip():
        return {"erro": "Diga qual card e para qual coluna."}

    destino, opcoes = _achar_coluna(sessao, coluna)
    if destino is None:
        return {"erro": f"Não achei a coluna '{coluna}'. Colunas: {', '.join(opcoes)}."}

    colunas = list(sessao.scalars(select(ColunaKanban)))
    ticket, candidatos = _achar_card(sessao, card, colunas, estado=estado)
    if ticket is None:
        if candidatos:
            return {
                "erro": f"Mais de um card bate com '{card}'. Qual deles?",
                "candidatos": candidatos,
            }
        return {"erro": f"Não achei nenhum card chamado '{card}'."}

    origem = sessao.get(ColunaKanban, ticket.status_id)
    if ticket.status_id == destino.id:
        return {"erro": f"'{ticket.title}' já está em '{destino.name}'."}

    proposta = PropostaAcaoIA(
        action_type=ACAO_MOVER,
        payload=json.dumps(
            {
                "ticket_id": ticket.id,
                "de_coluna_id": ticket.status_id,
                "para_coluna_id": destino.id,
            }
        ),
        expires_at=agora() + VALIDADE,
    )
    sessao.add(proposta)
    sessao.commit()
    return {
        "proposta": {
            "id": proposta.id,
            "tipo": ACAO_MOVER,
            "card": ticket.title,
            "numero": ticket.external_id,
            "de": origem.name if origem else None,
            "para": destino.name,
        },
        "frase": (
            f"Preparei: mover '{ticket.title}' de '{origem.name if origem else '?'}' "
            f"para '{destino.name}'. Aprove no botão abaixo para o card andar."
        ),
    }


def _carregar_pendente(sessao: Session, proposta_id: int) -> PropostaAcaoIA:
    proposta = sessao.get(PropostaAcaoIA, proposta_id)
    if proposta is None:
        raise RecursoNaoEncontrado("Proposta não encontrada.")
    if proposta.status is not StatusProposta.PENDENTE:
        raise OperacaoNaoPermitida(f"Esta proposta já foi {proposta.status.value}.")
    expira = proposta.expires_at
    if expira is not None and expira.tzinfo is None:
        expira = expira.replace(tzinfo=timezone.utc)  # SQLite devolve sem fuso
    if expira is not None and expira < agora():
        proposta.status = StatusProposta.EXPIRADA
        sessao.commit()
        raise OperacaoNaoPermitida("A proposta expirou. Peça de novo ao Consultor.")
    return proposta


def aprovar(sessao: Session, proposta_id: int) -> dict:
    """Executa a proposta — só por aqui, a partir do clique do usuário."""
    proposta = _carregar_pendente(sessao, proposta_id)
    if proposta.action_type != ACAO_MOVER:
        raise OperacaoNaoPermitida("Tipo de proposta desconhecido.")
    dados = json.loads(proposta.payload)

    ticket = sessao.get(Ticket, dados["ticket_id"])
    if ticket is None or ticket.excluido_em is not None:
        proposta.status = StatusProposta.EXPIRADA
        sessao.commit()
        raise OperacaoNaoPermitida("O card não existe mais.")
    if ticket.status_id != dados["de_coluna_id"]:
        proposta.status = StatusProposta.EXPIRADA
        sessao.commit()
        raise OperacaoNaoPermitida(
            "O card mudou de coluna depois da proposta. Nada foi movido."
        )

    ticket_service.mover_ticket(
        sessao,
        ticket.id,
        coluna_id=dados["para_coluna_id"],
        origem=OrigemAlteracao.IA,
        commit=False,
    )
    proposta.status = StatusProposta.EXECUTADA
    proposta.executed_at = agora()
    sessao.commit()
    destino = sessao.get(ColunaKanban, dados["para_coluna_id"])
    return {"id": proposta.id, "status": "executada", "card": ticket.title, "para": destino.name}


def rejeitar(sessao: Session, proposta_id: int) -> dict:
    proposta = _carregar_pendente(sessao, proposta_id)
    proposta.status = StatusProposta.REJEITADA
    sessao.commit()
    return {"id": proposta.id, "status": "rejeitada"}
