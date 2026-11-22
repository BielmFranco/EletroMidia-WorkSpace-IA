"""Erros da aplicação.

Toda falha prevista vira uma destas classes. A camada HTTP traduz cada uma
para um status, e nenhuma delas carrega segredo na mensagem — o texto chega
ao usuário na tela.
"""

from __future__ import annotations


class AIDMError(Exception):
    """Raiz de todos os erros previstos da aplicação."""


class ConfiguracaoInvalida(AIDMError):
    """Ambiente mal configurado: diretório inacessível, variável faltando."""


class DadosInvalidos(AIDMError):
    """Entrada recusada na validação (campo obrigatório, data impossível)."""


class RecursoNaoEncontrado(AIDMError):
    """Registro pedido não existe."""


class OperacaoNaoPermitida(AIDMError):
    """Operação válida em si, mas barrada pela regra de negócio."""


class LimiteIAExcedido(AIDMError):
    """Cota do provedor de IA esgotada (ex.: limite diário do Gemini)."""
