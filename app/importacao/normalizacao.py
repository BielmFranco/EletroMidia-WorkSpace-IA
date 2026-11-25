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

# O relatório Status Obras traz as datas de instalação com hora
# ("08/05/2025 12:11"). A hora não interessa ao sistema — a agenda é por dia —,
# mas sem reconhecer o formato a linha inteira era recusada.
_FORMATOS_DATA_HORA = (
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%dT%H:%M:%S",
)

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


def sem_acento(texto: str) -> str:
    """Minúsculo e sem acento, preservando espaços e pontuação.

    Serve para busca: "LÂMPADA", "lâmpada" e "lampada" viram o mesmo texto,
    mas "Rua 7 de Setembro" continua legível como frase. Diferente de `chave`,
    que joga fora tudo que não é letra ou número.
    """
    normal = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normal if not unicodedata.combining(c)).strip().lower()


# Nome interno mantido por compatibilidade com os usos antigos do módulo.
_sem_acento = sem_acento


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


def chave(texto: str) -> str:
    """Chave de comparação: sem acento, só alfanumérico, minúsculo.

    Serve para casar texto da planilha com valor nosso sem o usuário acertar
    acento, caixa ou pontuação: "Em Revisão", "em revisao" e "EM-REVISAO"
    viram a mesma chave.
    """
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return "".join(c for c in sem_acento.lower() if c.isalnum())


def prioridade_derivada(texto: str, mapa: dict[str, str]) -> Prioridade | None:
    """Deriva prioridade de um texto livre por um mapa de valores.

    Ex.: {"vencido": "critica", "faltammenosde15dias": "alta"}. A chave do mapa
    e o texto são comparados normalizados. Valor fora do mapa devolve None — o
    chamador usa a prioridade padrão, sem derrubar a linha por causa disso.
    """
    valor = mapa.get(chave(texto))
    return Prioridade(valor) if valor else None


def data(texto: str) -> date:
    """Texto para data. Aceita brasileiro, ISO e os dois com hora; senão, recusa.

    A hora é descartada de propósito: o sistema raciocina por dia (a agenda do
    instalador é um calendário, não uma linha do tempo de horários).
    """
    bruto = texto.strip()
    for formato in (*_FORMATOS_DATA, *_FORMATOS_DATA_HORA):
        try:
            return datetime.strptime(bruto, formato).date()
        except ValueError:
            continue
    raise DadosInvalidos(
        f"Data não reconhecida: {texto!r}. Use dd/mm/aaaa ou aaaa-mm-dd."
    )
