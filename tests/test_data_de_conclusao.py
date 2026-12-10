"""A data de conclusão de um card.

O painel conta "concluídas em 30 dias" e reconstrói o fluxo dia a dia a partir
de `completed_at`. Se a conclusão fosse o instante da importação, um relatório
de obras antigas apareceria inteiro como concluído no dia em que o arquivo
entrou. Estes testes vieram da tela de Analytics, que saiu em 27/11/2026; a
regra que eles protegem continua em uso.
"""

from __future__ import annotations

from datetime import date

from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import importacao_service, kanban_service, ticket_service


def _final(sessao):
    return kanban_service.coluna_final(sessao).id


def test_conclusao_importada_usa_o_fim_do_servico_e_nao_a_importacao(sessao) -> None:
    importacao_service.executar(
        sessao,
        nome_arquivo="obras.xlsx",
        tabela=TabelaPlanilha(
            cabecalhos=["Ponto", "Ext", "Inicio", "Fim", "Situacao"],
            linhas=[["Obra", "OB-1", "16/11/2026", "27/11/2026", "Concluído"]],
        ),
        mapa=MapeamentoColunas(
            title="Ponto",
            external_id="Ext",
            start_date="Inicio",
            end_date="Fim",
            status="Situacao",
        ),
    )

    ticket = ticket_service.listar_tickets(sessao)[0]

    assert ticket.status_id == _final(sessao)
    assert ticket.completed_at.date() == date(2026, 11, 27)


def test_mover_para_concluido_usa_o_fim_do_servico(sessao) -> None:
    ticket = ticket_service.criar_ticket(
        sessao,
        TicketCriar(title="Com período", start_date=date(2026, 3, 1), end_date=date(2026, 3, 10)),
    )

    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=_final(sessao))

    assert ticket.completed_at.date() == date(2026, 3, 10)


def test_sair_de_concluido_limpa_a_data(sessao) -> None:
    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Vai e volta", start_date=date(2026, 3, 1))
    )
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=_final(sessao))
    assert ticket.completed_at is not None

    ticket_service.mover_ticket(
        sessao, ticket.id, coluna_id=kanban_service.primeira_coluna(sessao).id
    )

    assert ticket.completed_at is None


def test_editar_fim_do_servico_em_concluido_atualiza_conclusao(sessao) -> None:
    ticket = ticket_service.criar_ticket(
        sessao,
        TicketCriar(title="Marques", start_date=date(2026, 12, 5), end_date=date(2026, 12, 28)),
    )
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=_final(sessao))
    assert ticket.completed_at.date() == date(2026, 12, 28)

    ticket_service.editar_ticket(
        sessao,
        ticket.id,
        TicketEditar(start_date=date(2026, 12, 5), end_date=date(2026, 12, 5)),
    )

    assert ticket.end_date == date(2026, 12, 5)
    assert ticket.completed_at.date() == date(2026, 12, 5)
