"""Cadastro de instaladores.

A lista de quem vai a campo. O card escolhe dela, a agenda mostra a linha de
cada um mesmo numa semana sem obra, e os selects de filtro a oferecem antes
de qualquer card ter instalador.

O vínculo com o card é o NOME, não um id: `tickets.installer` é texto, porque
a importação traz texto. Remover do cadastro não toca em card nenhum — tira o
nome só da lista de escolha.
"""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import DadosInvalidos, OperacaoNaoPermitida, RecursoNaoEncontrado
from app.database.models import Instalador, Ticket

TAMANHO_NOME = 160  # igual ao de tickets.installer


def _limpo(nome: str) -> str:
    """Espaço das pontas fora e espaço repetido colapsado; vazio é recusado."""
    nome = re.sub(r"\s+", " ", (nome or "").strip())
    if not nome:
        raise DadosInvalidos("Informe o nome do instalador.")
    if len(nome) > TAMANHO_NOME:
        raise DadosInvalidos(f"O nome passa de {TAMANHO_NOME} caracteres.")
    return nome


def listar(sessao: Session) -> list[Instalador]:
    return list(sessao.scalars(select(Instalador).order_by(func.lower(Instalador.name))))


def nomes(sessao: Session) -> list[str]:
    return [i.name for i in listar(sessao)]


def criar(sessao: Session, nome: str) -> Instalador:
    """Cadastra. Nome repetido, mesmo com outra caixa, é recusado.

    "gleidson" e "Gleidson" na lista seriam duas linhas na agenda para a mesma
    pessoa, e as obras dela se dividiriam entre as duas.
    """
    nome = _limpo(nome)
    repetido = sessao.scalar(
        select(Instalador).where(func.lower(Instalador.name) == nome.lower())
    )
    if repetido is not None:
        raise OperacaoNaoPermitida(f"{repetido.name} já está cadastrado.")
    instalador = Instalador(name=nome)
    sessao.add(instalador)
    sessao.commit()
    return instalador


def remover(sessao: Session, instalador_id: int) -> int:
    """Tira do cadastro. Devolve quantos cards ainda têm esse nome — eles ficam."""
    instalador = sessao.get(Instalador, instalador_id)
    if instalador is None:
        raise RecursoNaoEncontrado(f"Instalador {instalador_id} não existe.")
    nos_cards = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.excluido_em.is_(None), Ticket.installer == instalador.name)
    )
    sessao.delete(instalador)
    sessao.commit()
    return int(nos_cards or 0)


def opcoes(sessao: Session, digitados: list[str]) -> list[str]:
    """Cadastrados primeiro, depois os nomes que só existem nos cards.

    Um card importado pode trazer um instalador que ninguém cadastrou; ele
    continua aparecendo como opção, para o filtro achar esse card.
    """
    cadastrados = nomes(sessao)
    vistos = {n.lower() for n in cadastrados}
    return cadastrados + sorted(n for n in digitados if n.lower() not in vistos)
