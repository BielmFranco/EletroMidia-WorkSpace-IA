"""Bancada do Consultor (tools/bancada_consultor.py): o gabarito sai do banco.

O modelo não roda aqui. O que se testa é a parte que decide a nota: as
perguntas montadas a partir do banco e as regras que julgam a resposta.
"""

from __future__ import annotations

from datetime import date

from app.database.models import ColunaKanban, Instalador, Prioridade, Ticket
from tools import bancada_consultor as b


def _semear(sessao) -> None:
    colunas = sessao.query(ColunaKanban).order_by(ColunaKanban.position).all()
    sessao.add(Instalador(name="Gleidson"))
    sessao.add_all(
        [
            Ticket(title="Obra Aurora", status_id=colunas[0].id, priority=Prioridade.CRITICA,
                   state="PE", external_id="9001", assignee="OTIS"),
            Ticket(title="Obra Brisa", status_id=colunas[0].id, priority=Prioridade.MEDIA,
                   state="PE", external_id="9002", assignee="OTIS", installer="Gleidson",
                   start_date=date(2026, 12, 2), end_date=date(2026, 12, 2)),
            Ticket(title="Obra Cais", status_id=colunas[-1].id, priority=Prioridade.BAIXA,
                   state="PE", external_id="9003", assignee="TK"),
            Ticket(title="Obra Fora", status_id=colunas[0].id, priority=Prioridade.MEDIA,
                   state="RS", assignee="TK"),
        ]
    )
    sessao.commit()


def _pergunta(gabarito, comeco: str) -> b.Pergunta:
    return next(p for p in gabarito.perguntas if p.texto.startswith(comeco))


def test_gabarito_vem_do_banco_e_respeita_a_praca(sessao):
    _semear(sessao)
    b.semear_diario(sessao)
    g = b.montar_gabarito(sessao, "PE")

    assert len(g.perguntas) == 20
    abertas = _pergunta(g, "Quantas demandas estão em aberto")
    # Em PE: Aurora e Brisa abertas, Cais concluída; a obra do RS não conta.
    assert b.pontuar(abertas, ["panorama_operacao"], "São 2 demandas em aberto.") == (True, True)
    assert b.pontuar(abertas, ["panorama_operacao"], "São 3 demandas em aberto.") == (True, False)

    criticas = _pergunta(g, "Quais críticas estão sem instalador")
    assert b.pontuar(criticas, ["buscar_demandas"], "A Obra Aurora está sem instalador.")[1]

    numero = _pergunta(g, "Me mostre a obra")
    titulo = {"9001": "Obra Aurora", "9002": "Obra Brisa", "9003": "Obra Cais"}[numero.texto.split()[-1]]
    assert b.pontuar(numero, ["buscar_demandas"], f"É a {titulo}, no Backlog.")[1]
    assert not b.pontuar(numero, ["buscar_demandas"], "É a Obra Fora.")[1]

    agenda = _pergunta(g, "Como ficou a agenda da semana de 02/12")
    assert b.pontuar(agenda, ["agenda_da_semana"], "Gleidson instala a Obra Brisa.") == (True, True)


def test_diario_nao_aceita_resposta_que_diz_que_nao_achou(sessao):
    _semear(sessao)
    g = b.montar_gabarito(sessao, "PE")
    diario = _pergunta(g, "Tem alguma anotação no diário")

    assert b.pontuar(diario, ["buscar_diario"], "Sim: reunião com a fornecedora Alfa, alinhar cronograma.")[1]
    assert not b.pontuar(diario, ["buscar_diario"], "Não há anotações sobre a fornecedora Alfa.")[1]


def test_anotacao_recusada_nao_conta(sessao):
    _semear(sessao)
    g = b.montar_gabarito(sessao, "PE")
    anote = _pergunta(g, "Anote no diário")

    assert b.pontuar(anote, ["preparar_criar_diario"], "Preparei: salvar em Lembretes. Aprove abaixo.") == (True, True)
    assert b.pontuar(anote, [], "Para anotar, use a tela do Diário.") == (False, False)
