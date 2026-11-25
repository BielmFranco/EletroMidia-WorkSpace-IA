"""Testes das cópias de segurança do banco.

Nenhum deles toca a pasta real do usuário: o `ambiente_limpo` aponta
`AIDM_DATA_DIR` para um diretório temporário.
"""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest

from sqlalchemy.orm import Session, sessionmaker

from app.api import seguranca
from app.core.config import Configuracao
from app.core.exceptions import RecursoNaoEncontrado
from app.services import backup_service


def _colunas_na_copia(caminho) -> int:
    """Abre a cópia como banco de verdade e conta as colunas do Kanban."""
    conexao = sqlite3.connect(str(caminho))
    try:
        return conexao.execute("select count(*) from kanban_columns").fetchone()[0]
    finally:
        conexao.close()


def test_criar_gera_copia_utilizavel(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    copia = backup_service.criar(config)

    assert copia.is_file()
    assert copia.parent == config.caminhos.backups
    # A cópia abre como banco e traz as 5 colunas semeadas: prova que é um
    # arquivo íntegro, não um punhado de bytes.
    assert _colunas_na_copia(copia) == 5


def test_criar_sem_banco_avisa(config: Configuracao) -> None:
    # Sem a fixture do banco, o arquivo não existe.
    with pytest.raises(RecursoNaoEncontrado):
        backup_service.criar(config)


def test_retencao_mantem_as_mais_novas(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    ultima = None
    for _ in range(5):
        ultima = backup_service.criar(config, retencao=3)

    itens = backup_service.listar(config)
    assert len(itens) == 3

    # listar devolve da mais nova para a mais antiga.
    nomes = [i["nome"] for i in itens]
    assert nomes == sorted(nomes, reverse=True)

    # Regressão: cópias feitas no mesmo segundo chegaram a reusar um nome que
    # a retenção tinha acabado de liberar, e a cópia nova se apagava sozinha.
    assert ultima is not None and ultima.is_file()
    assert nomes[0] == ultima.name


def test_automatico_respeita_o_intervalo(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    primeira = backup_service.automatico(config)
    assert primeira is not None

    # Logo em seguida não vale outra cópia do mesmo estado.
    assert backup_service.automatico(config) is None

    # Com intervalo zero, vale.
    assert backup_service.automatico(config, intervalo=timedelta(0)) is not None


def test_automatico_sem_banco_nao_falha(config: Configuracao) -> None:
    """Primeira execução do app: ainda não há banco, e isso não é erro."""
    assert backup_service.automatico(config) is None


def test_listar_ignora_arquivo_estranho(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    backup_service.criar(config)
    (config.caminhos.backups / "anotacao.txt").write_text("não é backup")

    itens = backup_service.listar(config)
    assert len(itens) == 1
    assert itens[0]["criado_em"] is not None


def _total_colunas(fabrica: sessionmaker[Session]) -> int:
    from sqlalchemy import func, select

    from app.database import models

    with fabrica() as sessao:
        return sessao.scalar(select(func.count()).select_from(models.ColunaKanban))


def test_restaurar_traz_o_estado_da_copia(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    from app.database import models

    copia = backup_service.criar(config)

    # Depois da cópia, o quadro ganha uma coluna a mais.
    with fabrica_sessao() as sessao:
        sessao.add(models.ColunaKanban(name="Extra", position=99))
        sessao.commit()
    assert _total_colunas(fabrica_sessao) == 6

    resultado = backup_service.restaurar(
        config, copia.name, engine=fabrica_sessao.kw["bind"]
    )

    # Voltou ao estado da cópia: a coluna extra não existe mais.
    assert _total_colunas(fabrica_sessao) == 5
    assert resultado["restaurado"] == copia.name

    # E o estado de 6 colunas ficou guardado: restaurar tem volta.
    anterior = resultado["copia_anterior"]
    assert anterior != copia.name
    backup_service.restaurar(config, anterior, engine=fabrica_sessao.kw["bind"])
    assert _total_colunas(fabrica_sessao) == 6


def test_restaurar_recusa_nome_de_fora(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    """Nome que não é de uma cópia existente não vira caminho de arquivo."""
    for nome in ("../../banco.db", "ai_demand-inventado.db", "qualquer"):
        with pytest.raises(RecursoNaoEncontrado):
            backup_service.restaurar(config, nome)


def test_restaurar_nao_deixa_a_retencao_comer_a_copia_escolhida(
    config: Configuracao, fabrica_sessao: sessionmaker[Session]
) -> None:
    """A cópia de segurança do estado atual não pode apagar a que vai entrar."""
    mais_antiga = backup_service.criar(config, retencao=2)
    backup_service.criar(config, retencao=2)

    # Com retenção 2, a cópia do estado atual expulsaria a mais antiga — que é
    # justamente a escolhida para restaurar.
    backup_service.restaurar(
        config, mais_antiga.name, engine=fabrica_sessao.kw["bind"], retencao=2
    )
    assert mais_antiga.is_file()


def test_rota_restaurar_recusa_desconhecido(cliente, token: str) -> None:
    resposta = cliente.post(
        "/api/backups/restaurar",
        headers={seguranca.CABECALHO: token},
        json={"nome": "../../fora.db"},
    )
    assert resposta.status_code == 404


def test_rota_cria_e_lista_backup(cliente, token: str) -> None:
    cabecalho = {seguranca.CABECALHO: token}

    vazio = cliente.get("/api/backups", headers=cabecalho)
    assert vazio.status_code == 200
    assert vazio.json()["itens"] == []

    criado = cliente.post("/api/backups", headers=cabecalho)
    assert criado.status_code == 201
    assert criado.json()["bytes"] > 0

    depois = cliente.get("/api/backups", headers=cabecalho)
    assert len(depois.json()["itens"]) == 1
