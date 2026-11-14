"""Token de sessão da API local."""

from __future__ import annotations

from app.api import seguranca


def test_tokens_sao_diferentes_a_cada_execucao() -> None:
    assert seguranca.gerar_token() != seguranca.gerar_token()


def test_token_tem_tamanho_util() -> None:
    assert len(seguranca.gerar_token()) >= 32


def test_confere_aceita_o_token_correto() -> None:
    token = seguranca.gerar_token()

    assert seguranca.confere(token, token) is True


def test_confere_recusa_token_errado_vazio_ou_ausente() -> None:
    token = seguranca.gerar_token()

    assert seguranca.confere(token, "outro") is False
    assert seguranca.confere(token, "") is False
    assert seguranca.confere(token, None) is False
