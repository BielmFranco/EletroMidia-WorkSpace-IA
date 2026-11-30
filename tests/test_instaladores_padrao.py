"""Uma pessoa, um nome: "GLEIDSON" e "JF" viram o nome do cadastro.

Bug visto na Agenda: a mesma pessoa em duas linhas ("GLEIDSON" e "Gleidson";
"JF" e "JF Serviços"), com as obras divididas entre elas.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import agenda_service, instalador_service, ticket_service

CADASTRO = ["Gleidson", "JF Serviços"]


@pytest.mark.parametrize(
    ("digitado", "esperado"),
    [
        ("GLEIDSON", "Gleidson"),
        ("  gleidson ", "Gleidson"),
        ("JF", "JF Serviços"),
        ("jf servicos", "JF Serviços"),
        ("Fulano", "Fulano"),  # sem correspondência: fica como veio
        (None, None),
    ],
)
def test_canonico(digitado, esperado) -> None:
    assert instalador_service.canonico(digitado, CADASTRO) == esperado


def test_sigla_ambigua_nao_adivinha() -> None:
    assert instalador_service.canonico("JF", ["JF Serviços", "JF Montagens"]) == "JF"


@pytest.fixture
def cadastro(sessao):
    for nome in CADASTRO:
        instalador_service.criar(sessao, nome)


def test_salvar_e_editar_gravam_o_nome_do_cadastro(sessao, cadastro) -> None:
    card = ticket_service.criar_ticket(sessao, TicketCriar(title="Silo", installer="GLEIDSON"))
    assert card.installer == "Gleidson"

    ticket_service.editar_ticket(sessao, card.id, TicketEditar(installer="JF"))
    sessao.refresh(card)
    assert card.installer == "JF Serviços"


def test_agenda_junta_grafias_antigas_numa_linha(sessao, cadastro) -> None:
    # Cards gravados antes da padronização, direto no banco.
    dia = date(2026, 12, 10)
    for titulo, nome in [("A", "GLEIDSON"), ("B", "Gleidson"), ("C", "JF")]:
        card = ticket_service.criar_ticket(sessao, TicketCriar(title=titulo, start_date=dia, end_date=dia))
        card.installer = nome
    sessao.commit()

    grade = agenda_service.semana(sessao, de=dia)
    linhas = {l["nome"]: l["obras"] for l in grade["linhas"]}

    assert linhas == {"Gleidson": 2, "JF Serviços": 1}
    filtrada = agenda_service.semana(sessao, de=dia, instalador="Gleidson")
    assert sum(l["obras"] for l in filtrada["linhas"]) == 2
