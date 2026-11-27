"""A trava que impede um programa de abrir um banco que ele estragaria.

Em 27/11/2026 o app instalado (pacote de dois dias antes) abriu o banco de
uma versão mais nova, leu-o como vazio, criou o quadro padrão e gravou isso
por cima de páginas do banco real. Estes testes defendem a trava que agora
roda antes de qualquer gravação — e, acima de tudo, que recusar não grave
nada: nem migração, nem semente, nem backup.
"""

from __future__ import annotations

import hashlib
import sqlite3

import pytest
from alembic import command

from app import main as main_mod
from app.core.exceptions import BancoIncompativel
from app.database.migracao import _config_alembic, aplicar_migracoes, verificar_compatibilidade


def _impressao(arquivo) -> str:
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


def _banco_de_versao_futura(config) -> None:
    """Um banco migrado até o fim e depois carimbado com revisão desconhecida."""
    aplicar_migracoes(config)
    conexao = sqlite3.connect(config.caminhos.banco)
    conexao.execute("UPDATE alembic_version SET version_num = 'ffff_do_futuro'")
    conexao.commit()
    conexao.close()


# --- O que passa ------------------------------------------------------------------


def test_primeira_abertura_sem_arquivo_passa(config) -> None:
    assert not config.caminhos.banco.exists()
    verificar_compatibilidade(config)


def test_arquivo_de_zero_byte_passa(config) -> None:
    """O SQLite cria o arquivo vazio antes da primeira gravação."""
    config.caminhos.banco.touch()
    verificar_compatibilidade(config)


def test_banco_atual_passa(fabrica_sessao, config) -> None:
    verificar_compatibilidade(config)


def test_banco_numa_revisao_antiga_conhecida_passa(config) -> None:
    """Banco mais velho que o programa é o caso normal de atualizar o app."""
    command.upgrade(_config_alembic(config.url_banco), "c3a8f5e01b62")
    verificar_compatibilidade(config)


# --- O que é recusado --------------------------------------------------------------


def test_banco_de_versao_mais_nova_e_recusado(config) -> None:
    _banco_de_versao_futura(config)

    with pytest.raises(BancoIncompativel, match="versão mais nova"):
        verificar_compatibilidade(config)


def test_arquivo_com_conteudo_e_sem_tabela_de_versao_e_recusado(config) -> None:
    """A assinatura do incidente: o arquivo tem dados, o programa não vê versão."""
    conexao = sqlite3.connect(config.caminhos.banco)
    conexao.execute("CREATE TABLE outra_coisa (x INTEGER)")
    conexao.commit()
    conexao.close()

    with pytest.raises(BancoIncompativel, match="não vai abri-lo"):
        verificar_compatibilidade(config)


def test_arquivo_que_nao_e_sqlite_e_recusado(config) -> None:
    config.caminhos.banco.write_bytes(b"isto nao e um banco sqlite" * 200)

    with pytest.raises(BancoIncompativel):
        verificar_compatibilidade(config)


def test_verificar_nao_muda_um_byte_do_arquivo(config) -> None:
    _banco_de_versao_futura(config)
    antes = _impressao(config.caminhos.banco)

    with pytest.raises(BancoIncompativel):
        verificar_compatibilidade(config)

    assert _impressao(config.caminhos.banco) == antes


# --- A abertura inteira ------------------------------------------------------------


def test_abrir_o_app_com_banco_mais_novo_nao_grava_nada(config, monkeypatch) -> None:
    """Nem backup: no incidente, o backup do app antigo virou uma cópia vazia
    que aparecia como a mais recente da lista."""
    _banco_de_versao_futura(config)
    antes = _impressao(config.caminhos.banco)
    avisos = []
    monkeypatch.setattr(main_mod, "_avisar_na_tela", avisos.append)

    codigo = main_mod.main([])

    assert codigo == 1
    assert _impressao(config.caminhos.banco) == antes
    assert list(config.caminhos.backups.glob("*.db")) == []
    assert avisos and "versão mais nova" in avisos[0]


def test_modo_servidor_nao_abre_caixa_de_mensagem(config, monkeypatch) -> None:
    _banco_de_versao_futura(config)
    avisos = []
    monkeypatch.setattr(main_mod, "_avisar_na_tela", avisos.append)

    assert main_mod.main(["--servidor"]) == 1
    assert avisos == []
