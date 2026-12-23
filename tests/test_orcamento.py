"""Testes da montagem de e-mail de orçamento, CNPJs por praça e preset Cod. Ponto/Telas."""

from __future__ import annotations

from datetime import date

from app.api import seguranca
from app.importacao import presets
from app.schemas.ticket import TicketCriar
from app.services import orcamento_service, ticket_service


def _auth(token: str) -> dict[str, str]:
    return {seguranca.CABECALHO: token}


def test_detecta_modelo_por_empresa() -> None:
    assert orcamento_service.detectar_modelo("TK ELEVADORES BRASIL LTDA") == "tke_otis"
    assert orcamento_service.detectar_modelo("OTIS") == "tke_otis"
    assert orcamento_service.detectar_modelo("ATLAS SCHINDLER") == "atlas"
    assert orcamento_service.detectar_modelo("GOLD MANUTENCAO DE ELEVADORES LTDA") == "pequena"
    assert orcamento_service.detectar_modelo(None) == "pequena"


def test_preset_mapeia_cod_ponto_e_telas() -> None:
    detectado = presets.detectar(
        [
            "Nº Obra",
            "Cod. Ponto",
            "Ponto",
            "Estado",
            "Endereço",
            "Telas",
            "Manutenção dos Elevadores",
        ]
    )
    assert detectado is not None
    _, mapa = detectado
    assert mapa.point_code == "Cod. Ponto"
    assert mapa.screens_count == "Telas"


def test_orcamento_adapta_cnpj_cc_telas_e_modelos(cliente, token, sessao) -> None:
    # Salva perfil local na pasta temporária do teste
    resp_perfil = cliente.put(
        "/api/orcamento/perfil",
        headers=_auth(token),
        json={
            "autorizado_por": "Analista Teste",
            "cargo": "Analista de Instalação",
            "cpf": "000.000.000-00",
            "rg": "00.000.000-0",
            "data_nascimento": "01/01/2000",
            "telefone": "11 90000-0000",
            "email": "analista@eletromidia.com.br",
        },
    )
    assert resp_perfil.status_code == 200

    # 1. PE + TKE -> CNPJ PE + instalacaope + destaque vermelho em [80049]
    t_pe = ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Silo 215",
            state="PE",
            assignee="TK ELEVADORES BRASIL LTDA",
            address="Rua de São Jorge, 215 - Recife - PE",
            point_code="80049",
            screens_count=7,
        ),
    )
    orc_pe = cliente.get(f"/api/tickets/{t_pe.id}/orcamento", headers=_auth(token)).json()
    assert orc_pe["modelo"] == "tke_otis"
    assert orc_pe["cnpj"] == "27.865.757/0094-01"
    assert "instalacaope@eletromidia.com.br" in orc_pe["cc"]
    assert "admimpedificios@eletromidia.com.br" in orc_pe["cc"]
    assert "7 elevadores" in orc_pe["texto"]
    assert "[80049] - Silo 215" in orc_pe["texto"]
    assert "background-color:#ff0000" in orc_pe["html"]
    assert "background-color:#ffff00" in orc_pe["html"]
    assert orc_pe["alertas"] == []

    # 2. PR + ATLAS -> CNPJ PR + instalacaopr + tabela HTML
    t_pr = ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Meet Curitiba",
            state="PR",
            assignee="ATLAS SCHINDLER",
            address="Rua XV de Novembro, 100 - Curitiba - PR",
            point_code="13304",
            screens_count=2,
        ),
    )
    orc_pr = cliente.get(f"/api/tickets/{t_pr.id}/orcamento", headers=_auth(token)).json()
    assert orc_pr["modelo"] == "atlas"
    assert orc_pr["cnpj"] == "27.865.757/0099-08"
    assert "instalacaopr@eletromidia.com.br" in orc_pr["cc"]
    assert "<table" in orc_pr["html"]
    assert "Curitiba - PR" in orc_pr["html"]

    # 3. RS + Empresa Pequena -> CNPJ RS + instalacaors + horas + data
    t_rs = ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Residencial Sul",
            state="RS",
            assignee="ACTA ELEVADORES",
            address="Av. Ipiranga, 500 - Porto Alegre - RS",
            point_code="90100",
            screens_count=3,
            start_date=date(2026, 12, 28),
            end_date=date(2026, 12, 28),
        ),
    )
    orc_rs = cliente.get(
        f"/api/tickets/{t_rs.id}/orcamento?horas=6&horario=08:30",
        headers=_auth(token),
    ).json()
    assert orc_rs["modelo"] == "pequena"
    assert orc_rs["cnpj"] == "27.865.757/0093-12"
    assert "instalacaors@eletromidia.com.br" in orc_rs["cc"]
    assert "Considerar 6 horas de acompanhamento, a partir das 08:30." in orc_rs["texto"]
    assert "Data de instalação: 28/12" in orc_rs["texto"]
    assert orc_rs["gmail_url_vazio"].startswith("https://mail.google.com/mail/?")
