"""Converte texto da planilha para os tipos que o ticket exige.

Falha fechada: valor que não encaixa vira `DadosInvalidos` com a razão em
português. Nunca adivinha — data ambígua ou prioridade desconhecida são
recusadas, não chutadas, para não gravar lixo silencioso.
"""

from __future__ import annotations

import unicodedata
from datetime import date, datetime

from app.core.exceptions import DadosInvalidos
from app.database.models import Prioridade

# Formatos de data aceitos, em ordem de tentativa. O brasileiro (dia/mês) vem
# antes porque é o que o usuário digita; o ISO entra para planilhas de sistema.
_FORMATOS_DATA = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y")

# Sinônimos aceitos para cada prioridade, já sem acento e em minúsculas.
_PRIORIDADES = {
    "baixa": Prioridade.BAIXA,
    "low": Prioridade.BAIXA,
    "media": Prioridade.MEDIA,
    "normal": Prioridade.MEDIA,
    "medium": Prioridade.MEDIA,
    "alta": Prioridade.ALTA,
    "high": Prioridade.ALTA,
    "critica": Prioridade.CRITICA,
    "urgente": Prioridade.CRITICA,
    "critical": Prioridade.CRITICA,
}


def _sem_acento(texto: str) -> str:
    """Minúsculo e sem acento: 'Média' e 'media' viram a mesma chave."""
    normal = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normal if not unicodedata.combining(c)).strip().lower()


def prioridade(texto: str) -> Prioridade:
    """Texto livre para a enum de prioridade. Desconhecido é recusado."""
    chave = _sem_acento(texto)
    valor = _PRIORIDADES.get(chave)
    if valor is None:
        aceitos = "baixa, media, alta, critica"
        raise DadosInvalidos(
            f"Prioridade não reconhecida: {texto!r}. Use uma de: {aceitos}."
        )
    return valor


def data(texto: str) -> date:
    """Texto para data. Tenta formato brasileiro e ISO; senão, recusa."""
    bruto = texto.strip()
    for formato in _FORMATOS_DATA:
        try:
            return datetime.strptime(bruto, formato).date()
        except ValueError:
            continue
    raise DadosInvalidos(
        f"Data não reconhecida: {texto!r}. Use dd/mm/aaaa ou aaaa-mm-dd."
    )
