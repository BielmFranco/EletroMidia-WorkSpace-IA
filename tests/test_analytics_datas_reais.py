"""Lead time a partir das datas reais do serviço.

Antes, importar um relatório com obras antigas já concluídas marcava a
conclusão no instante da importação e contava o tempo a partir de `created_at`,
que também é o instante da importação: todas as obras saíam com zero dia. Com
as datas da planilha, o número passa a significar alguma coisa.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.importacao.leitor import TabelaPlanilha
from app.schemas.importacao import MapeamentoColunas
from app.schemas.ticket import TicketCriar
from app.services import (
    analytics_service,
    importacao_service,
    kanban_service,
    ticket_service,
)


def _final(sessao):
    return kanban_service.coluna_final(sessao).id


def _importar_concluida(sessao, inicio: str, fim: str, numero: str = "OB-1"):
    """Importa uma obra já concluída, do jeito que o relatório traz."""
    return importacao_service.executar(
        sessao,
        nome_arquivo="obras.xlsx",
        tabela=TabelaPlanilha(
            cabecalhos=["Ponto", "Ext", "Inicio", "Fim", "Situacao"],
            linhas=[["Obra", numero, inicio, fim, "Concluído"]],
        ),
        mapa=MapeamentoColunas(
            title="Ponto",
            external_id="Ext",
            start_date="Inicio",
            end_date="Fim",
            status="Situacao",
        ),
    )


def test_conclusao_usa_o_fim_do_servico_e_nao_a_importacao(sessao) -> None:
    _importar_concluida(sessao, "16/11/2026", "27/11/2026")

    ticket = ticket_service.listar_tickets(sessao)[0]

    assert ticket.status_id == _final(sessao)
    assert ticket.completed_at.date() == date(2026, 11, 27)


def test_lead_time_sai_do_periodo_do_servico(sessao) -> None:
    _importar_concluida(sessao, "16/11/2026", "27/11/2026")

    lead = analytics_service.resumo(sessao)["lead_time"]

    assert lead["amostra"] == 1
    assert lead["media_dias"] == 11.0  # 16 -> 27 de novembro
    assert lead["com_data_do_servico"] == 1
    assert lead["inconsistentes"] == 0


def test_card_manual_sem_datas_continua_medindo_da_criacao(sessao) -> None:
    """Sem data de serviço, a referência é quando a demanda entrou no sistema."""
    ticket = ticket_service.criar_ticket(sessao, TicketCriar(title="Manual"))
    ticket_service.mover_ticket(sessao, ticket.id, coluna_id=_final(sessao))

    lead = analytics_service.resumo(sessao)["lead_time"]

    assert lead["amostra"] == 1
    assert lead["com_data_do_servico"] == 0
    # Criado e concluído agora: perto de zero, e isso é verdade.
    assert lead["media_dias"] == 0.0


def test_mover_para_concluido_usa_o_fim_do_servico(sessao) -> None:
    """Arrastar para Concluído um card que tem período usa a data da planilha."""
    ticket = ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Com período",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 10),
        ),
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


def test_data_incoerente_fica_fora_da_media_e_e_contada(sessao) -> None:
    """Serviço que começa depois de concluído: não dá para escolher qual data vale."""
    ticket = ticket_service.criar_ticket(
        sessao, TicketCriar(title="Incoerente", start_date=date(2030, 1, 1))
    )
    ticket.completed_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    sessao.commit()

    lead = analytics_service.resumo(sessao)["lead_time"]

    assert lead["amostra"] == 0
    assert lead["inconsistentes"] == 1


def test_sem_concluido_nenhum_o_lead_time_vem_nulo(sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Em aberto"))

    lead = analytics_service.resumo(sessao)["lead_time"]

    assert lead["amostra"] == 0
    assert lead["media_dias"] is None


def test_muitas_obras_importadas_nao_viram_todas_zero(sessao) -> None:
    """O sintoma que motivou a mudança: lead time zero em tudo que foi importado."""
    for i, (inicio, fim) in enumerate(
        [("01/03/2026", "05/03/2026"), ("10/04/2026", "20/04/2026")]
    ):
        _importar_concluida(sessao, inicio, fim, numero=f"OB-{i}")

    lead = analytics_service.resumo(sessao)["lead_time"]

    assert lead["amostra"] == 2
    assert lead["min_dias"] == 4.0
    assert lead["max_dias"] == 10.0
