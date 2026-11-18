"""Agregados do dashboard: contagens reais, zeros quando vazio."""

from __future__ import annotations

from app.database.models import Prioridade
from app.schemas.ticket import TicketCriar
from app.services import dashboard_service, kanban_service, ticket_service


def _criar(sessao, titulo, **extra):
    return ticket_service.criar_ticket(sessao, TicketCriar(title=titulo, **extra))


def test_vazio_da_zeros(sessao) -> None:
    r = dashboard_service.resumo(sessao)

    assert r["total"] == 0
    # Prioridade e coluna aparecem mesmo zeradas, para o gráfico ter eixo fixo.
    assert [p["prioridade"] for p in r["por_prioridade"]] == [
        "critica",
        "alta",
        "media",
        "baixa",
    ]
    assert all(p["total"] == 0 for p in r["por_prioridade"])
    assert len(r["por_coluna"]) == 5
    assert all(c["total"] == 0 for c in r["por_coluna"])
    assert r["por_responsavel"] == []
    assert r["por_dia"] == []


def test_conta_por_prioridade(sessao) -> None:
    _criar(sessao, "a", priority=Prioridade.ALTA)
    _criar(sessao, "b", priority=Prioridade.ALTA)
    _criar(sessao, "c", priority=Prioridade.CRITICA)

    r = dashboard_service.resumo(sessao)

    por = {p["prioridade"]: p["total"] for p in r["por_prioridade"]}
    assert r["total"] == 3
    assert por["alta"] == 2
    assert por["critica"] == 1
    assert por["media"] == 0


def test_conta_por_coluna(sessao) -> None:
    _criar(sessao, "no backlog")
    t = _criar(sessao, "andando")
    destino = kanban_service.listar_colunas(sessao)[2]  # Em andamento
    ticket_service.mover_ticket(sessao, t.id, coluna_id=destino.id)

    r = dashboard_service.resumo(sessao)

    por = {c["coluna"]: c["total"] for c in r["por_coluna"]}
    assert por["Backlog"] == 1
    assert por["Em andamento"] == 1
    assert por["Concluído"] == 0


def test_responsavel_agrupa_e_bucket_sem(sessao) -> None:
    _criar(sessao, "a", assignee="Ana")
    _criar(sessao, "b", assignee="Ana")
    _criar(sessao, "c")  # sem responsável

    r = dashboard_service.resumo(sessao)

    por = {x["responsavel"]: x["total"] for x in r["por_responsavel"]}
    assert por["Ana"] == 2
    assert por["Sem responsável"] == 1
    # Mais carregado primeiro.
    assert r["por_responsavel"][0]["responsavel"] == "Ana"


def test_excluido_nao_conta(sessao) -> None:
    t = _criar(sessao, "some")
    ticket_service.excluir_ticket(sessao, t.id)

    r = dashboard_service.resumo(sessao)

    assert r["total"] == 0


def test_por_dia_agrupa_por_data(sessao) -> None:
    _criar(sessao, "a")
    _criar(sessao, "b")

    r = dashboard_service.resumo(sessao)

    # Ambos criados hoje: um único dia com total 2.
    assert len(r["por_dia"]) == 1
    assert r["por_dia"][0]["total"] == 2
