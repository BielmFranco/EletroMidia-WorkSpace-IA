"""Token de sessão da API local.

Vincular o servidor a 127.0.0.1 impede acesso pela rede, mas não impede que
outro programa rodando na mesma máquina converse com a API. Por isso cada
execução gera um token novo: a janela recebe o token na URL de abertura e o
repassa em todo pedido. Quem não tem o token não lê nem escreve nada.

O token vive só em memória — não vai para disco, log ou variável de ambiente.
"""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, status

CABECALHO = "X-AIDM-Token"
PARAMETRO_URL = "k"


def gerar_token() -> str:
    """Token aleatório para esta execução."""
    return secrets.token_urlsafe(32)


def confere(token_esperado: str, token_recebido: str | None) -> bool:
    """Compara em tempo constante, tolerando ausência do token."""
    if not token_recebido:
        return False
    return secrets.compare_digest(token_esperado, token_recebido)


def criar_dependencia(token_esperado: str):
    """Monta a dependência que protege as rotas de dados."""

    async def exigir_token(
        x_aidm_token: str | None = Header(default=None, alias=CABECALHO),
    ) -> None:
        if not confere(token_esperado, x_aidm_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token da sessão ausente ou inválido.",
            )

    return exigir_token
