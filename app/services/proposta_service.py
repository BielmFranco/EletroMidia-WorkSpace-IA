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
    CadernoDiario,
    ColunaKanban,
    EntradaDiario,
    OrigemAlteracao,
    PropostaAcaoIA,
    StatusProposta,
    Ticket,
    agora,
)
from app.importacao import normalizacao
from app.schemas.diario import EntradaDiarioCriar, EntradaDiarioEditar
from app.services import diario_service, ticket_service

ACAO_MOVER = "mover_card"
ACAO_CRIAR_DIARIO = "criar_diario"
ACAO_EDITAR_DIARIO = "editar_diario"
ACAO_EXCLUIR_DIARIO = "excluir_diario"
# Proposta velha não executa: o quadro pode ter mudado de lá para cá.
VALIDADE = timedelta(minutes=30)
MAX_CANDIDATOS = 5

_ROTULOS_CADERNO = {
    CadernoDiario.ANOTACOES: "Anotações do dia",
    CadernoDiario.PAUTA: "Pauta de reunião",
    CadernoDiario.LEMBRETES: "Importante / Lembretes",
    CadernoDiario.PAINEL_GERAL: "Painel Geral",
}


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


def _resolver_caderno(nome: str | None) -> CadernoDiario:
    alvo = _normal(nome)
    if not alvo or any(k in alvo for k in ("anotac", "nota", "dia")):
        return CadernoDiario.ANOTACOES
    if any(k in alvo for k in ("pauta", "reuni")):
        return CadernoDiario.PAUTA
    if any(k in alvo for k in ("lembret", "importan")):
        return CadernoDiario.LEMBRETES
    if "painel" in alvo or "geral" in alvo:
        return CadernoDiario.PAINEL_GERAL
    return CadernoDiario.ANOTACOES


def _parse_data_opcional(valor: str | None) -> str | None:
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        return normalizacao.data(texto).isoformat()
    except Exception:
        return None


def _achar_entrada_diario(
    sessao: Session, termo: str, *, estado: str | None = None
) -> tuple[EntradaDiario | None, list[str]]:
    bruto = (termo or "").strip()
    if not bruto:
        return None, []
    if bruto.isdigit():
        entrada = sessao.get(EntradaDiario, int(bruto))
        if entrada is not None:
            return entrada, []

    conds = []
    if estado and estado.strip():
        uf = estado.strip().upper()
        conds.append((EntradaDiario.state == uf) | EntradaDiario.state.is_(None))
    todas = list(
        sessao.scalars(
            select(EntradaDiario)
            .where(*conds)
            .order_by(EntradaDiario.created_at.desc(), EntradaDiario.id.desc())
        )
    )
    alvo = _normal(bruto)
    exatas = [e for e in todas if e.titulo and _normal(e.titulo) == alvo]
    if len(exatas) == 1:
        return exatas[0], []
    if len(exatas) > 1:
        return None, [f"#{e.id} {e.titulo}" for e in exatas[:MAX_CANDIDATOS]]
    parciais = [
        e
        for e in todas
        if alvo in _normal(e.titulo) or alvo in _normal(e.conteudo)
    ]
    if len(parciais) == 1:
        return parciais[0], []
    if len(parciais) > 1:
        return None, [
            f"#{e.id} {e.titulo or e.conteudo[:45]}" for e in parciais[:MAX_CANDIDATOS]
        ]
    return None, []


def preparar_criar_diario(
    sessao: Session,
    *,
    caderno: str = "anotacoes",
    conteudo: str = "",
    titulo: str | None = None,
    data_referencia: str | None = None,
    prioritario: bool = False,
    estado: str | None = None,
) -> dict:
    """Grava proposta para criar uma nova entrada no Diário (não grava ainda)."""
    texto = (conteudo or "").strip()
    if not texto:
        return {"erro": "Informe o texto da anotação ou lembrete para o Diário."}

    cad = _resolver_caderno(caderno)
    data_iso = _parse_data_opcional(data_referencia)
    if data_referencia and data_iso is None:
        return {"erro": f"Data inválida: '{data_referencia}'. Use dd/mm/aaaa ou aaaa-mm-dd."}

    uf = estado.strip().upper() if estado and estado.strip() else None
    titulo_limpo = (titulo or "").strip()[:200] or None
    payload = {
        "caderno": cad.value,
        "titulo": titulo_limpo,
        "conteudo": texto,
        "data_referencia": data_iso,
        "prioritario": bool(prioritario) if cad is CadernoDiario.LEMBRETES else False,
        "state": uf,
    }
    proposta = PropostaAcaoIA(
        action_type=ACAO_CRIAR_DIARIO,
        payload=json.dumps(payload, ensure_ascii=False),
        expires_at=agora() + VALIDADE,
    )
    sessao.add(proposta)
    sessao.commit()
    nome_caderno = _ROTULOS_CADERNO[cad]
    resumo = texto if len(texto) <= 120 else texto[:117].rstrip() + "…"
    return {
        "proposta": {
            "id": proposta.id,
            "tipo": ACAO_CRIAR_DIARIO,
            "rotulo": f"Nova entrada em {nome_caderno}",
            "caderno": cad.value,
            "caderno_nome": nome_caderno,
            "titulo": titulo_limpo or nome_caderno,
            "resumo": resumo,
            "data_referencia": data_iso,
        },
        "frase": (
            f"Preparei: salvar em '{nome_caderno}'"
            + (f" ({titulo_limpo})" if titulo_limpo else "")
            + ". Aprove no botão abaixo para gravar no Diário."
        ),
    }


def preparar_editar_diario(
    sessao: Session,
    *,
    entrada: str = "",
    titulo: str | None = None,
    conteudo: str | None = None,
    data_referencia: str | None = None,
    prioritario: bool | None = None,
    concluido: bool | None = None,
    estado: str | None = None,
) -> dict:
    """Grava proposta para editar uma entrada existente do Diário."""
    alvo, candidatos = _achar_entrada_diario(sessao, entrada, estado=estado)
    if alvo is None:
        if candidatos:
            return {
                "erro": f"Mais de uma entrada bate com '{entrada}'. Qual delas?",
                "candidatos": candidatos,
            }
        return {"erro": f"Não achei nenhuma entrada no Diário com '{entrada}'."}

    alteracoes: dict[str, object] = {}
    if titulo is not None:
        alteracoes["titulo"] = titulo.strip()[:200] or None
    if conteudo is not None:
        texto = conteudo.strip()
        if not texto:
            return {"erro": "O texto da entrada não pode ficar vazio."}
        alteracoes["conteudo"] = texto
    if data_referencia is not None:
        data_iso = _parse_data_opcional(data_referencia)
        if data_referencia.strip() and data_iso is None:
            return {"erro": f"Data inválida: '{data_referencia}'."}
        alteracoes["data_referencia"] = data_iso
    if prioritario is not None:
        alteracoes["prioritario"] = bool(prioritario)
    if concluido is not None:
        alteracoes["concluido"] = bool(concluido)

    if not alteracoes:
        return {"erro": "Informe o que deseja alterar na entrada do Diário."}

    payload = {"entrada_id": alvo.id, "alteracoes": alteracoes}
    proposta = PropostaAcaoIA(
        action_type=ACAO_EDITAR_DIARIO,
        payload=json.dumps(payload, ensure_ascii=False),
        expires_at=agora() + VALIDADE,
    )
    sessao.add(proposta)
    sessao.commit()
    nome_caderno = _ROTULOS_CADERNO.get(alvo.caderno, alvo.caderno.value)
    rotulo_entrada = alvo.titulo or f"Entrada #{alvo.id}"
    resumo_mudancas = ", ".join(alteracoes.keys())
    return {
        "proposta": {
            "id": proposta.id,
            "tipo": ACAO_EDITAR_DIARIO,
            "rotulo": f"Editar em {nome_caderno}",
            "entrada_id": alvo.id,
            "caderno_nome": nome_caderno,
            "titulo": rotulo_entrada,
            "resumo": (
                alteracoes["conteudo"][:117] + "…"
                if isinstance(alteracoes.get("conteudo"), str) and len(alteracoes["conteudo"]) > 120
                else str(alteracoes.get("conteudo") or f"Campos: {resumo_mudancas}")
            ),
        },
        "frase": (
            f"Preparei: editar '{rotulo_entrada}' em '{nome_caderno}'. "
            "Aprove no botão abaixo para aplicar."
        ),
    }


def preparar_excluir_diario(
    sessao: Session, *, entrada: str = "", estado: str | None = None
) -> dict:
    """Grava proposta para excluir uma entrada do Diário (aguarda aprovação)."""
    alvo, candidatos = _achar_entrada_diario(sessao, entrada, estado=estado)
    if alvo is None:
        if candidatos:
            return {
                "erro": f"Mais de uma entrada bate com '{entrada}'. Qual delas?",
                "candidatos": candidatos,
            }
        return {"erro": f"Não achei nenhuma entrada no Diário com '{entrada}'."}

    proposta = PropostaAcaoIA(
        action_type=ACAO_EXCLUIR_DIARIO,
        payload=json.dumps({"entrada_id": alvo.id}),
        expires_at=agora() + VALIDADE,
    )
    sessao.add(proposta)
    sessao.commit()
    nome_caderno = _ROTULOS_CADERNO.get(alvo.caderno, alvo.caderno.value)
    rotulo_entrada = alvo.titulo or f"Entrada #{alvo.id}"
    return {
        "proposta": {
            "id": proposta.id,
            "tipo": ACAO_EXCLUIR_DIARIO,
            "rotulo": f"Excluir de {nome_caderno}",
            "entrada_id": alvo.id,
            "caderno_nome": nome_caderno,
            "titulo": rotulo_entrada,
            "resumo": alvo.conteudo[:117] + "…" if len(alvo.conteudo) > 120 else alvo.conteudo,
        },
        "frase": (
            f"Preparei: excluir '{rotulo_entrada}' de '{nome_caderno}'. "
            "Aprove no botão abaixo para confirmar."
        ),
    }


def aprovar(sessao: Session, proposta_id: int) -> dict:
    """Executa a proposta — só por aqui, a partir do clique do usuário."""
    proposta = _carregar_pendente(sessao, proposta_id)
    dados = json.loads(proposta.payload)

    if proposta.action_type == ACAO_MOVER:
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
        return {
            "id": proposta.id,
            "status": "executada",
            "tipo": ACAO_MOVER,
            "card": ticket.title,
            "para": destino.name,
        }

    if proposta.action_type == ACAO_CRIAR_DIARIO:
        entrada = diario_service.criar_entrada(
            sessao,
            EntradaDiarioCriar(
                caderno=CadernoDiario(dados["caderno"]),
                titulo=dados.get("titulo"),
                conteudo=dados["conteudo"],
                data_referencia=dados.get("data_referencia"),
                prioritario=bool(dados.get("prioritario", False)),
                state=dados.get("state"),
                gerar_cruzamento=False,
            ),
        )
        proposta.status = StatusProposta.EXECUTADA
        proposta.executed_at = agora()
        sessao.commit()
        return {
            "id": proposta.id,
            "status": "executada",
            "tipo": ACAO_CRIAR_DIARIO,
            "entrada_id": entrada.id,
            "caderno": entrada.caderno.value,
        }

    if proposta.action_type == ACAO_EDITAR_DIARIO:
        alvo = sessao.get(EntradaDiario, dados["entrada_id"])
        if alvo is None:
            proposta.status = StatusProposta.EXPIRADA
            sessao.commit()
            raise OperacaoNaoPermitida("A entrada do Diário não existe mais.")
        diario_service.editar_entrada(
            sessao, alvo.id, EntradaDiarioEditar(**dados["alteracoes"])
        )
        proposta.status = StatusProposta.EXECUTADA
        proposta.executed_at = agora()
        sessao.commit()
        return {
            "id": proposta.id,
            "status": "executada",
            "tipo": ACAO_EDITAR_DIARIO,
            "entrada_id": alvo.id,
        }

    if proposta.action_type == ACAO_EXCLUIR_DIARIO:
        alvo = sessao.get(EntradaDiario, dados["entrada_id"])
        if alvo is None:
            proposta.status = StatusProposta.EXPIRADA
            sessao.commit()
            raise OperacaoNaoPermitida("A entrada do Diário já foi excluída.")
        diario_service.excluir_entrada(sessao, alvo.id)
        proposta.status = StatusProposta.EXECUTADA
        proposta.executed_at = agora()
        sessao.commit()
        return {
            "id": proposta.id,
            "status": "executada",
            "tipo": ACAO_EXCLUIR_DIARIO,
            "entrada_id": dados["entrada_id"],
        }

    raise OperacaoNaoPermitida("Tipo de proposta desconhecido.")


def rejeitar(sessao: Session, proposta_id: int) -> dict:
    proposta = _carregar_pendente(sessao, proposta_id)
    proposta.status = StatusProposta.REJEITADA
    sessao.commit()
    return {"id": proposta.id, "status": "rejeitada"}
