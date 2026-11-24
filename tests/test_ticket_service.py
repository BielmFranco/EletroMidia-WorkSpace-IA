"""Serviço de tickets: criação, edição, movimentação, exclusão e histórico."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.core.exceptions import OperacaoNaoPermitida, RecursoNaoEncontrado
from app.database import models
from app.database.models import OrigemAlteracao, Prioridade
from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import kanban_service, ticket_service


def _coluna(sessao, nome: str) -> models.ColunaKanban:
    return sessao.scalars(
        select(models.ColunaKanban).where(models.ColunaKanban.name == nome)
    ).one()


def test_criar_nasce_na_primeira_coluna(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Primeira demanda"))

    assert ticket.id is not None
    assert ticket.status_id == kanban_service.primeira_coluna(sessao).id
    assert ticket.priority is Prioridade.MEDIA


def test_criar_registra_historico_criado(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Com histórico"))

    assert len(ticket.historico) == 1
    assert ticket.historico[0].action == ticket_service.ACAO_CRIADO
    assert ticket.historico[0].source is OrigemAlteracao.MANUAL


def test_titulo_vazio_e_recusado() -> None:
    with pytest.raises(ValueError):
        TicketCriar(title="   ")


def test_status_inexistente_e_recusado(sessao) -> None:
    with pytest.raises(RecursoNaoEncontrado):
        ticket_service.criar_ticket(
            sessao, TicketCriar(title="Coluna fantasma", status_id=9999)
        )


def test_posicao_cresce_dentro_da_coluna(sessao) -> None:
    a = ticket_service.criar_ticket(sessao, TicketCriar(title="A"))
    b = ticket_service.criar_ticket(sessao, TicketCriar(title="B"))

    assert b.position > a.position


def test_editar_so_muda_campos_enviados_e_registra(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Original"))

    ticket_service.editar_ticket(
        sessao, ticket.id, TicketEditar(priority=Prioridade.ALTA)
    )

    assert ticket.title == "Original"  # não enviado, não muda
    assert ticket.priority is Prioridade.ALTA
    acoes = [h.action for h in ticket.historico]
    assert acoes.count(ticket_service.ACAO_EDITADO) == 1


def test_editar_sem_mudanca_real_nao_gera_historico(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Igual"))

    ticket_service.editar_ticket(sessao, ticket.id, TicketEditar(title="Igual"))

    assert all(h.action != ticket_service.ACAO_EDITADO for h in ticket.historico)


def test_mover_troca_coluna_e_registra(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Mover"))
    destino = _coluna(sessao, "Em andamento")

    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=destino.id)

    assert ticket.status_id == destino.id
    assert any(h.action == ticket_service.ACAO_MOVIDO for h in ticket.historico)


def test_mover_insere_no_indice_e_renumera(sessao) -> None:
    coluna = kanban_service.primeira_coluna(sessao).id
    a = ticket_service.criar_ticket(sessao, TicketCriar(title="A"))
    b = ticket_service.criar_ticket(sessao, TicketCriar(title="B"))
    c = ticket_service.criar_ticket(sessao, TicketCriar(title="C"))

    # Move C para o topo (índice 0) da mesma coluna.
    ticket_service.mover_ticket(sessao, c.id, coluna_id=coluna, posicao=0)

    ordem = [t.title for t in ticket_service._tickets_ordenados(sessao, coluna)]
    assert ordem == ["C", "A", "B"]
    posicoes = [t.position for t in ticket_service._tickets_ordenados(sessao, coluna)]
    assert posicoes == [0, 1, 2]  # contíguas, sem buraco


def test_mover_entre_colunas_renumera_as_duas(sessao) -> None:
    origem = kanban_service.primeira_coluna(sessao).id
    destino = _coluna(sessao, "Em andamento").id
    a = ticket_service.criar_ticket(sessao, TicketCriar(title="A"))
    b = ticket_service.criar_ticket(sessao, TicketCriar(title="B"))
    _c = ticket_service.criar_ticket(sessao, TicketCriar(title="C"))

    ticket_service.mover_ticket(sessao, b.id, coluna_id=destino, posicao=0)

    sobra = ticket_service._tickets_ordenados(sessao, origem)
    assert [t.title for t in sobra] == ["A", "C"]
    assert [t.position for t in sobra] == [0, 1]  # origem reindexada
    chegou = ticket_service._tickets_ordenados(sessao, destino)
    assert [t.title for t in chegou] == ["B"]
    assert chegou[0].position == 0


def test_criar_direto_em_concluido_marca_completed_at(sessao) -> None:
    concluido = kanban_service.coluna_final(sessao)

    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Já feita", status_id=concluido.id)
    )

    assert ticket.completed_at is not None


def test_criar_em_coluna_comum_nao_marca(sessao) -> None:
    andamento = _coluna(sessao, "Em andamento")

    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Em curso", status_id=andamento.id)
    )

    assert ticket.completed_at is None


def test_mover_para_concluido_grava_completed_at(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Concluir"))
    concluido = kanban_service.coluna_final(sessao)
    assert ticket.completed_at is None

    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=concluido.id)

    assert ticket.completed_at is not None


def test_sair_de_concluido_limpa_completed_at(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Reabrir"))
    concluido = kanban_service.coluna_final(sessao)
    andamento = _coluna(sessao, "Em andamento")

    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=concluido.id)
    assert ticket.completed_at is not None

    # Reabrir: tirar de Concluído apaga a data de conclusão.
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=andamento.id)
    assert ticket.completed_at is None


def test_reordenar_dentro_de_concluido_mantem_completed_at(sessao) -> None:
    concluido = kanban_service.coluna_final(sessao)
    a = ticket_service.criar_ticket(sessao, TicketCriar(title="A"))
    b = ticket_service.criar_ticket(sessao, TicketCriar(title="B"))
    ticket_service.mover_ticket(sessao, a.id, coluna_id=concluido.id)
    ticket_service.mover_ticket(sessao, b.id, coluna_id=concluido.id)
    marca = a.completed_at
    assert marca is not None

    # Reordenar na mesma coluna não é troca de status: a conclusão permanece.
    ticket_service.mover_ticket(sessao, a.id, coluna_id=concluido.id, posicao=1)

    assert a.completed_at == marca


def test_excluir_e_soft_delete(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Excluir"))

    ticket_service.excluir_ticket(sessao, ticket.id)

    assert ticket.excluido_em is not None
    # Sai da listagem padrão...
    assert ticket.id not in {t.id for t in ticket_service.listar_tickets(sessao)}
    # ...mas continua no banco.
    assert ticket.id in {
        t.id for t in ticket_service.listar_tickets(sessao, incluir_excluidos=True)
    }
    # E a linha não foi apagada.
    assert sessao.get(models.Ticket, ticket.id) is not None


def test_excluir_duas_vezes_e_recusado(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Duplo"))
    ticket_service.excluir_ticket(sessao, ticket.id)

    with pytest.raises(OperacaoNaoPermitida):
        ticket_service.excluir_ticket(sessao, ticket.id)


def test_obter_excluido_exige_flag(sessao) -> None:
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Oculto"))
    ticket_service.excluir_ticket(sessao, ticket.id)

    with pytest.raises(RecursoNaoEncontrado):
        ticket_service.obter_ticket(sessao, ticket.id)

    assert (
        ticket_service.obter_ticket(sessao, ticket.id, incluir_excluidos=True).id
        == ticket.id
    )


def test_persiste_entre_sessoes(fabrica_sessao) -> None:
    """O critério central da fase: fechar e reabrir mantém o dado."""
    with fabrica_sessao() as sessao:
        ticket = ticket_service.criar_ticket(
            sessao, TicketCriar(title="Permanente", priority=Prioridade.CRITICA)
        )
        ticket_id = ticket.id

    # Sessão nova, como se o app tivesse reaberto.
    with fabrica_sessao() as outra:
        lido = ticket_service.obter_ticket(outra, ticket_id)
        assert lido.title == "Permanente"
        assert lido.priority is Prioridade.CRITICA


def test_excluir_ticket_remove_historico_junto(sessao) -> None:
    """Hard delete manual (fora do fluxo normal) leva o histórico pela FK CASCADE."""
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Cascata"))
    ticket_id = ticket.id

    sessao.delete(ticket)
    sessao.commit()

    orfaos = sessao.scalar(
        select(func.count())
        .select_from(models.HistoricoTicket)
        .where(models.HistoricoTicket.ticket_id == ticket_id)
    )
    assert orfaos == 0
