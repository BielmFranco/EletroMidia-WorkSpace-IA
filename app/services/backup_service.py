"""Cópias de segurança do banco de dados.

O banco é um arquivo SQLite único dentro da pasta de dados do usuário. Sem
cópia, uma corrupção, um disco com defeito ou um apagão acidental levam tudo
junto, e não há de onde voltar.

A cópia é feita pela API de backup do próprio SQLite, não por um copiar de
arquivo: com o app aberto há escrita em andamento, e copiar o arquivo "quente"
pode gerar uma cópia inconsistente — defeito que só se descobre na hora de
restaurar, quando já é tarde.

As cópias ficam em `caminhos.backups`, nomeadas pelo instante (UTC) em que
foram feitas, o que também as deixa em ordem cronológica quando ordenadas pelo
nome. A retenção apaga as mais antigas e só encosta em arquivos com o nome que
este módulo gera; nada mais da pasta do usuário é tocado. Este módulo nunca
escreve no banco nem o apaga.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import Configuracao
from app.core.exceptions import ConfiguracaoInvalida, RecursoNaoEncontrado

log = logging.getLogger(__name__)

PREFIXO = "ai_demand-"
SUFIXO = ".db"
# Microssegundos no nome, não só o segundo: duas cópias no mesmo segundo
# ganhariam nomes repetidos, e um nome liberado pela retenção seria reusado
# por uma cópia nova — que passaria a parecer a mais antiga e se apagaria
# sozinha no mesmo instante em que foi criada.
FORMATO_INSTANTE = "%Y%m%d-%H%M%S-%f"
# Tamanho de "20261124-110400-123456": usado para ler o instante do nome.
_TAMANHO_INSTANTE = 22

# Quantas cópias guardar. Dez cobre com folga a janela em que alguém percebe
# que apagou algo sem querer, e ocupa pouco: o banco é um arquivo pequeno.
RETENCAO_PADRAO = 10

# Intervalo mínimo entre backups automáticos. Sem ele, abrir o app cinco vezes
# no mesmo dia gastaria a retenção inteira com cópias do mesmo estado.
INTERVALO_PADRAO = timedelta(hours=12)


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _instante_do_nome(nome: str) -> datetime | None:
    """Lê o instante gravado no nome do arquivo. None se o nome não for nosso."""
    miolo = nome[len(PREFIXO) : -len(SUFIXO)]
    try:
        bruto = datetime.strptime(miolo[:_TAMANHO_INSTANTE], FORMATO_INSTANTE)
    except ValueError:
        return None
    return bruto.replace(tzinfo=timezone.utc)


def _copias(pasta: Path) -> list[Path]:
    """Cópias existentes, da mais antiga para a mais nova."""
    if not pasta.is_dir():
        return []
    achadas = [c for c in pasta.glob(f"{PREFIXO}*{SUFIXO}") if c.is_file()]
    return sorted(achadas, key=lambda c: c.name)


def _caminho_novo(pasta: Path, instante: datetime) -> Path:
    """Caminho livre para a cópia deste instante.

    O sufixo `_1`, `_2`... é rede de segurança para um empate improvável de
    microssegundo. O sublinhado é proposital: ordena depois do ponto da
    extensão, então a cópia mais nova segue sendo a última na ordem
    alfabética.
    """
    base = f"{PREFIXO}{instante.strftime(FORMATO_INSTANTE)}"
    caminho = pasta / f"{base}{SUFIXO}"
    numero = 1
    while caminho.exists():
        caminho = pasta / f"{base}_{numero}{SUFIXO}"
        numero += 1
    return caminho


def _copiar(origem: Path, destino: Path) -> None:
    """Cópia consistente mesmo com o aplicativo usando o banco."""
    conexao_origem = sqlite3.connect(str(origem))
    try:
        conexao_destino = sqlite3.connect(str(destino))
        try:
            conexao_origem.backup(conexao_destino)
        finally:
            conexao_destino.close()
    finally:
        conexao_origem.close()


def _aplicar_retencao(
    pasta: Path, retencao: int, *, preservar: tuple[Path, ...] = ()
) -> list[str]:
    """Apaga as cópias que excedem a retenção. Devolve os nomes removidos.

    Nada em `preservar` é apagado: a cópia recém-criada é a que o usuário
    acabou de pedir, e numa restauração a cópia escolhida não pode sumir no
    meio do caminho.
    """
    if retencao <= 0:
        return []

    copias = _copias(pasta)
    removidas: list[str] = []
    for caminho in copias[: max(0, len(copias) - retencao)]:
        if caminho in preservar:
            continue
        try:
            caminho.unlink()
        except OSError as erro:
            # Um backup antigo que não sai não é motivo para falhar o backup
            # novo, que é o que de fato protege o usuário.
            log.warning("Backup antigo %s não pôde ser removido: %s", caminho.name, erro)
            continue
        removidas.append(caminho.name)
    return removidas


def criar(
    config: Configuracao,
    *,
    retencao: int = RETENCAO_PADRAO,
    preservar: tuple[Path, ...] = (),
) -> Path:
    """Faz uma cópia do banco agora e aplica a retenção. Devolve o caminho."""
    origem = config.caminhos.banco
    if not origem.is_file():
        raise RecursoNaoEncontrado("Ainda não existe banco de dados para copiar.")

    pasta = config.caminhos.backups
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError as erro:
        raise ConfiguracaoInvalida(
            f"Pasta de backups indisponível: {erro.strerror}"
        ) from erro

    destino = _caminho_novo(pasta, _agora())
    try:
        _copiar(origem, destino)
    except (sqlite3.Error, OSError) as erro:
        # Cópia pela metade engana mais do que ajuda: some com ela.
        destino.unlink(missing_ok=True)
        raise ConfiguracaoInvalida(f"Falha ao copiar o banco: {erro}") from erro

    removidas = _aplicar_retencao(pasta, retencao, preservar=(destino, *preservar))
    log.info(
        "Backup criado: %s (%d bytes); %d cópia(s) antiga(s) removida(s)",
        destino.name,
        destino.stat().st_size,
        len(removidas),
    )
    return destino


def ultimo_instante(config: Configuracao) -> datetime | None:
    """Quando foi o backup mais recente. None se ainda não houver nenhum."""
    copias = _copias(config.caminhos.backups)
    for caminho in reversed(copias):
        instante = _instante_do_nome(caminho.name)
        if instante is not None:
            return instante
    return None


def automatico(
    config: Configuracao,
    *,
    intervalo: timedelta = INTERVALO_PADRAO,
    retencao: int = RETENCAO_PADRAO,
) -> Path | None:
    """Backup de rotina da abertura do app.

    Devolve None quando não há banco ainda (primeira execução) ou quando a
    cópia mais recente é nova demais para valer outra.
    """
    if not config.caminhos.banco.is_file():
        return None

    anterior = ultimo_instante(config)
    if anterior is not None and _agora() - anterior < intervalo:
        return None

    return criar(config, retencao=retencao)


def _copia_por_nome(config: Configuracao, nome: str) -> Path:
    """Resolve um nome vindo da interface para uma cópia nossa, ou recusa.

    A comparação é com a lista real de cópias existentes. É isso que impede um
    nome inventado de apontar para fora da pasta de backups — não há caminho a
    montar, só um nome a reconhecer.
    """
    for caminho in _copias(config.caminhos.backups):
        if caminho.name == nome:
            return caminho
    raise RecursoNaoEncontrado(f"Cópia de segurança não encontrada: {nome}")


def restaurar(
    config: Configuracao,
    nome: str,
    *,
    engine=None,
    retencao: int = RETENCAO_PADRAO,
) -> dict:
    """Substitui o banco atual pelo conteúdo de uma cópia.

    Operação destrutiva por natureza: o que está no banco agora é descartado.
    Por isso o estado atual vira uma cópia **antes** de qualquer escrita —
    restaurar por engano continua tendo volta.

    `engine` é o engine da aplicação: as conexões do pool são soltas antes de
    escrever, porque o arquivo de destino é o banco em uso.
    """
    copia = _copia_por_nome(config, nome)

    # O estado atual precisa sobreviver a esta operação; e a cópia escolhida
    # não pode ser levada pela retenção dessa nova cópia.
    anterior = criar(config, retencao=retencao, preservar=(copia,))

    if engine is not None:
        engine.dispose()

    try:
        _copiar(copia, config.caminhos.banco)
    except (sqlite3.Error, OSError) as erro:
        raise ConfiguracaoInvalida(f"Falha ao restaurar o banco: {erro}") from erro

    log.warning(
        "Banco restaurado a partir de %s; estado anterior guardado em %s",
        copia.name,
        anterior.name,
    )
    return {"restaurado": copia.name, "copia_anterior": anterior.name}


def listar(config: Configuracao) -> list[dict]:
    """Cópias existentes, da mais nova para a mais antiga."""
    itens = []
    for caminho in reversed(_copias(config.caminhos.backups)):
        instante = _instante_do_nome(caminho.name)
        itens.append(
            {
                "nome": caminho.name,
                "bytes": caminho.stat().st_size,
                "criado_em": instante.isoformat() if instante else None,
            }
        )
    return itens
