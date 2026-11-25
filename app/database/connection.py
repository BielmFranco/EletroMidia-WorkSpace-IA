"""Engine e sessão do SQLite.

Os pragmas abaixo valem por conexão e são ligados num listener, porque o
SQLite reabre conexões no pool e cada uma começa com os padrões dele.
"""

from __future__ import annotations

import logging

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.importacao.normalizacao import sem_acento

log = logging.getLogger(__name__)

# Nome da função registrada no SQLite para busca sem acento. O LIKE do SQLite
# só ignora maiúsculas em letras ASCII: "A" casa com "a", mas "Â" não casa com
# "â". Sem isto, buscar "LÂMPADA" não acha "lâmpada" — e qualquer termo com
# acento só funciona se o usuário acertar a caixa.
FUNCAO_SEM_ACENTO = "sem_acento"


@event.listens_for(Engine, "connect")
def _aplicar_pragmas(dbapi_connection, _record) -> None:
    """Ajusta cada conexão SQLite nova.

    - `foreign_keys=ON`: o SQLite vem com FK DESLIGADA. Sem isto, toda a
      integridade referencial do schema seria decorativa.
    - `journal_mode=WAL`: leitura não trava escrita. A API responde enquanto
      uma gravação acontece.
    - `synchronous=NORMAL`: seguro com WAL, bem mais rápido que FULL.

    O listener é global ao `Engine`, mas só dispara para conexões SQLite.
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()

    # Precisa ser registrada em cada conexão: o pool abre várias, e uma função
    # só existe na conexão onde foi criada.
    dbapi_connection.create_function(
        FUNCAO_SEM_ACENTO, 1, lambda v: sem_acento(v) if v is not None else None
    )


def criar_engine(url: str) -> Engine:
    """Cria o engine do SQLite.

    `check_same_thread=False` porque a API roda numa thread separada da que
    criou o engine; as sessões continuam curtas e não são compartilhadas entre
    threads ao mesmo tempo.
    """
    return create_engine(
        url,
        future=True,
        connect_args={"check_same_thread": False},
    )


def criar_fabrica_sessao(engine: Engine) -> sessionmaker[Session]:
    """Fábrica de sessões.

    `expire_on_commit=False`: os objetos seguem legíveis depois do commit, sem
    uma nova consulta — o presenter precisa deles já carregados.
    """
    return sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
