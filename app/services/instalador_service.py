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
import unicodedata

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


def _chave(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def canonico(nome: str | None, cadastrados: list[str]) -> str | None:
    """O nome do cadastro que este texto quer dizer; sem correspondência, ele mesmo.

    "GLEIDSON" e "gleidson" são o Gleidson cadastrado (só caixa e acento
    mudam). "JF" é o "JF Serviços" quando ele é o ÚNICO cadastrado que começa
    com "JF " — com dois candidatos, não adivinha. Sem isso, cada grafia virava
    uma linha na agenda e as obras da mesma pessoa se dividiam.
    """
    if nome is None:
        return None
    limpo = " ".join(nome.split())
    chave = _chave(limpo)
    if not chave:
        return limpo or None
    for cadastrado in cadastrados:
        if _chave(cadastrado) == chave:
            return cadastrado
    por_sigla = [c for c in cadastrados if _chave(c).startswith(chave + " ")]
    if len(por_sigla) == 1:
        return por_sigla[0]
    return limpo


def padronizar(sessao: Session, nome: str | None) -> str | None:
    """`canonico` contra o cadastro atual. Usado ao salvar e ao importar card."""
    return canonico(nome, nomes(sessao))


def variantes(sessao: Session, nome: str) -> list[str]:
    """Todas as grafias gravadas nos cards que querem dizer este instalador.

    Card salvo antes da padronização pode ter "GLEIDSON"; o filtro por
    "Gleidson" precisa achá-lo também.
    """
    cadastrados = nomes(sessao)
    alvo = _chave(canonico(nome, cadastrados) or "")
    gravados = sessao.scalars(
        select(Ticket.installer).where(Ticket.installer.is_not(None)).distinct()
    )
    achados = [g for g in gravados if _chave(canonico(g, cadastrados) or "") == alvo]
    return achados or [nome]


def opcoes(sessao: Session, digitados: list[str]) -> list[str]:
    """Cadastrados primeiro, depois os nomes que só existem nos cards.

    Um card importado pode trazer um instalador que ninguém cadastrou; ele
    continua aparecendo como opção, para o filtro achar esse card.
    """
    cadastrados = nomes(sessao)
    vistos = {n.lower() for n in cadastrados}
    return cadastrados + sorted(n for n in digitados if n.lower() not in vistos)
