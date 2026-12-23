"""Montagem de e-mail de solicitação de orçamento a partir de um card.

Regras de segurança e privacidade:
- O sistema NUNCA dispara e-mail sozinho sem revisão humana: monta o rascunho
  (texto e HTML formatado) para o usuário revisar e abrir no Gmail.
- Dados pessoais do analista (CPF, RG, nascimento, telefone, e-mail) ficam
  salvos apenas localmente em `<data_dir>/config/faturamento.json`, nunca
  hardcoded no repositório.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlencode

from app.database.models import Ticket

SOLICITANTE_PADRAO = "GLOBO COMUNICAÇÃO E PARTICIPAÇÕES S.A."
CONDICAO_PAGAMENTO_PADRAO = "Boleto - 15 dias úteis"
OBSERVACOES_NF_PADRAO = "Não emitir NF entre o período de 23 a 31 do mês."
EMAIL_ADM_PADRAO = "admimpedificios@eletromidia.com.br"

# Dados corporativos por praça (CNPJ Globo + e-mail de instalação + filial).
PRACA_INFO: dict[str, dict[str, str]] = {
    "PE": {
        "cnpj": "27.865.757/0094-01",
        "email_instalacao": "instalacaope@eletromidia.com.br",
        "filial": "Recife - PE",
    },
    "RS": {
        "cnpj": "27.865.757/0093-12",
        "email_instalacao": "instalacaors@eletromidia.com.br",
        "filial": "Porto Alegre - RS",
    },
    "PR": {
        "cnpj": "27.865.757/0099-08",
        "email_instalacao": "instalacaopr@eletromidia.com.br",
        "filial": "Curitiba - PR",
    },
}

MODELOS_VALIDOS = ("pequena", "tke_otis", "atlas")

PERFIL_VAZIO: dict[str, str] = {
    "solicitante": SOLICITANTE_PADRAO,
    "autorizado_por": "",
    "cargo": "Analista de Instalação",
    "cpf": "",
    "rg": "",
    "data_nascimento": "",
    "telefone": "",
    "email": "",
    "condicao_pagamento": CONDICAO_PAGAMENTO_PADRAO,
    "observacoes": OBSERVACOES_NF_PADRAO,
}


def arquivo_perfil(config_dir: Path) -> Path:
    return config_dir / "faturamento.json"


def carregar_perfil(config_dir: Path) -> dict[str, str]:
    """Lê o perfil local de faturamento (ou devolve os padrões vazios)."""
    caminho = arquivo_perfil(config_dir)
    base = dict(PERFIL_VAZIO)
    if caminho.is_file():
        try:
            lido = json.loads(caminho.read_text(encoding="utf-8"))
            if isinstance(lido, dict):
                for chave in base:
                    if chave in lido and lido[chave] is not None:
                        base[chave] = str(lido[chave]).strip()
        except (OSError, ValueError):
            pass
    return base


def salvar_perfil(config_dir: Path, dados: dict[str, object]) -> dict[str, str]:
    """Grava o perfil local de faturamento em JSON UTF-8."""
    atual = carregar_perfil(config_dir)
    for chave in PERFIL_VAZIO:
        if chave in dados and dados[chave] is not None:
            atual[chave] = str(dados[chave]).strip()
    config_dir.mkdir(parents=True, exist_ok=True)
    arquivo_perfil(config_dir).write_text(
        json.dumps(atual, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return atual


def detectar_modelo(empresa: str | None) -> str:
    """Escolhe o modelo de e-mail conforme a empresa de elevador do card."""
    nome = (empresa or "").strip().lower()
    if any(k in nome for k in ("atlas", "schindler")):
        return "atlas"
    if any(k in nome for k in ("tke", "tk elev", "thyssen", "otis")):
        return "tke_otis"
    return "pequena"


def _saudacao(agora: datetime | None = None) -> str:
    hora = (agora or datetime.now()).hour
    return "Bom dia!" if hora < 12 else "Boa tarde!"


def _maps_url(endereco: str) -> str:
    return (
        "https://www.google.com/maps/search/"
        + quote(endereco.strip(), safe="")
        + "?entry=gmail&source=g"
    )


def _data_curta(d) -> str:
    if not d:
        return ""
    return f"{d.day:02d}/{d.month:02d}"


def _bloco_faturamento_texto(perfil: dict[str, str], cnpj: str) -> list[str]:
    return [
        "Segue dados para faturamento:",
        f"· Solicitante: {perfil['solicitante'] or SOLICITANTE_PADRAO}",
        f"· CNPJ: {cnpj or '[INFORMAR CNPJ DA PRAÇA]'}",
        f"· Autorizado por: {perfil['autorizado_por'] or '[PREENCHER NOME]'}",
        f"· Relação / Cargo: {perfil['cargo'] or 'Analista de Instalação'}",
        f"· CPF: {perfil['cpf'] or '[PREENCHER CPF]'}",
        f"· RG: {perfil['rg'] or '[PREENCHER RG]'}",
        f"· Data de nascimento: {perfil['data_nascimento'] or '[PREENCHER DATA]'}",
        f"· Telefone: {perfil['telefone'] or '[PREENCHER TELEFONE]'}",
        f"· Condição de pagamento: {perfil['condicao_pagamento'] or CONDICAO_PAGAMENTO_PADRAO}",
        f"· Observações: {perfil['observacoes'] or OBSERVACOES_NF_PADRAO}",
    ]


def _bloco_faturamento_html(perfil: dict[str, str], cnpj: str) -> str:
    itens = [
        ("Solicitante", perfil["solicitante"] or SOLICITANTE_PADRAO),
        ("CNPJ", cnpj or "[INFORMAR CNPJ DA PRAÇA]"),
        ("Autorizado por", perfil["autorizado_por"] or "[PREENCHER NOME]"),
        ("Relação / Cargo", perfil["cargo"] or "Analista de Instalação"),
        ("CPF", perfil["cpf"] or "[PREENCHER CPF]"),
        ("RG", perfil["rg"] or "[PREENCHER RG]"),
        ("Data de nascimento", perfil["data_nascimento"] or "[PREENCHER DATA]"),
        ("Telefone", perfil["telefone"] or "[PREENCHER TELEFONE]"),
        ("Condição de pagamento", perfil["condicao_pagamento"] or CONDICAO_PAGAMENTO_PADRAO),
        ("Observações", perfil["observacoes"] or OBSERVACOES_NF_PADRAO),
    ]
    linhas = "".join(
        f"<li>{html.escape(k)}: {html.escape(v)}</li>" for k, v in itens
    )
    return f"<p>Segue dados para faturamento:</p><ul>{linhas}</ul>"


def montar_orcamento(
    ticket: Ticket,
    config_dir: Path,
    *,
    modelo: str | None = None,
    telas: int | None = None,
    horas: int = 3,
    horario: str = "09:00",
    para: str = "",
    agora: datetime | None = None,
) -> dict:
    """Monta assunto, cópias, texto puro, HTML formatado e URL do Gmail."""
    perfil = carregar_perfil(config_dir)
    modelo_final = modelo if modelo in MODELOS_VALIDOS else detectar_modelo(ticket.assignee)
    uf = (ticket.state or "").strip().upper()
    praca = PRACA_INFO.get(uf, {})
    cnpj = praca.get("cnpj", "")
    filial = praca.get("filial", uf or "[INFORMAR FILIAL]")

    qtd_telas = telas if telas is not None else ticket.screens_count
    telas_txt = (
        f"{qtd_telas} {'elevador' if qtd_telas == 1 else 'elevadores'}"
        if qtd_telas and qtd_telas > 0
        else "[INFORMAR QTD ELEVADORES/TELAS]"
    )
    telas_num_txt = str(qtd_telas) if qtd_telas and qtd_telas > 0 else "[INFORMAR]"
    cod_ponto = (ticket.point_code or "").strip()
    endereco = (ticket.address or "").strip()
    saudacao = _saudacao(agora)

    identificacao_txt = f"[{cod_ponto}] - {ticket.title}" if cod_ponto else ticket.title
    identificacao_html = (
        f'<span style="background-color:#ff0000;color:#ffffff;font-weight:700;padding:1px 4px;">'
        f"[{html.escape(cod_ponto)}]</span> - {html.escape(ticket.title)}"
        if cod_ponto
        else html.escape(ticket.title)
    )
    endereco_html = (
        f'<a href="{html.escape(_maps_url(endereco))}">{html.escape(endereco)}</a>'
        if endereco
        else "[INFORMAR ENDEREÇO]"
    )

    aviso_nf_txt = (
        "INFORMAÇÃO IMPORTANTE: A informação destacada em vermelho deverá "
        "obrigatoriamente constar no descritivo da Nota Fiscal.\n"
        "Peço, por favor, que se atentem a essas informações para evitarmos "
        "divergências e retrabalho no processo de faturamento."
    )
    aviso_nf_html = (
        '<p><span style="background-color:#ffff00;font-weight:700;text-decoration:underline;">'
        "INFORMAÇÃO IMPORTANTE:</span> A informação destacada em vermelho deverá "
        "obrigatoriamente constar no descritivo da Nota Fiscal.</p>"
        "<p>Peço, por favor, que se atentem a essas informações para evitarmos "
        "divergências e retrabalho no processo de faturamento.</p>"
    )

    cc_lista: list[str] = []
    for email_item in (
        perfil.get("email", ""),
        praca.get("email_instalacao", ""),
        EMAIL_ADM_PADRAO,
    ):
        limpo = (email_item or "").strip()
        if limpo and limpo not in cc_lista:
            cc_lista.append(limpo)
    cc_str = ", ".join(cc_lista)

    assunto = f"Solicitação de Orçamento - {identificacao_txt}"
    if uf:
        assunto += f" ({uf})"

    if modelo_final == "tke_otis":
        linhas_txt = [
            saudacao,
            f"Por favor, emitir um orçamento para acompanhamento de {telas_txt} no endereço abaixo:",
            "",
            identificacao_txt,
            endereco or "[INFORMAR ENDEREÇO]",
            "",
            *_bloco_faturamento_texto(perfil, cnpj),
            "",
            aviso_nf_txt,
        ]
        corpo_html = (
            f"<p>{html.escape(saudacao)}<br>"
            f"Por favor, emitir um orçamento para acompanhamento de "
            f"<strong>{html.escape(telas_txt)}</strong> no endereço abaixo:</p>"
            f"<p>{identificacao_html}<br>{endereco_html}</p>"
            f"{_bloco_faturamento_html(perfil, cnpj)}"
            f"{aviso_nf_html}"
        )
    elif modelo_final == "atlas":
        linhas_txt = [
            saudacao,
            f"Favor gerar orçamento para {telas_txt} no endereço abaixo:",
            "",
            aviso_nf_txt,
            "",
            f"Filial: {filial}",
            f"Condomínio: {identificacao_txt}",
            f"Endereço: {endereco or '[INFORMAR ENDEREÇO]'}",
            f"Elevadores: {telas_num_txt}",
            "",
            *_bloco_faturamento_texto(perfil, cnpj),
            "",
            "Atenciosamente,",
        ]
        corpo_html = (
            f"<p>{html.escape(saudacao)}<br>"
            f"Favor gerar orçamento para <u>{html.escape(telas_txt)}</u> no endereço abaixo:</p>"
            f"{aviso_nf_html}"
            '<table border="1" cellpadding="6" cellspacing="0" '
            'style="border-collapse:collapse;width:100%;max-width:640px;font-family:Arial,sans-serif;font-size:13px;">'
            f"<tr><td><strong>Filial</strong></td><td>{html.escape(filial)}</td></tr>"
            f"<tr><td><strong>Condomínio</strong></td><td>{identificacao_html}</td></tr>"
            f"<tr><td><strong>Endereço</strong></td><td>{endereco_html}</td></tr>"
            f"<tr><td><strong>Elevadores</strong></td><td>{html.escape(telas_num_txt)}</td></tr>"
            "</table>"
            f"{_bloco_faturamento_html(perfil, cnpj)}"
            "<p>Atenciosamente,</p>"
        )
    else:
        data_inst = _data_curta(ticket.start_date) or "[A DEFINIR]"
        horas_n = max(1, int(horas or 3))
        horario_limpo = (horario or "09:00").strip()
        linhas_txt = [
            saudacao,
            "Instalaremos nossas telas em um dos condomínios que vocês prestam serviço de manutenção nos elevadores, precisamos de um orçamento para acompanhamento. Abaixo seguem maiores detalhes:",
            "",
            f"Local: {identificacao_txt}",
            endereco or "[INFORMAR ENDEREÇO]",
            f"Quantidade de telas/elevadores: {telas_num_txt}",
            f"Considerar {horas_n} {'hora' if horas_n == 1 else 'horas'} de acompanhamento, a partir das {horario_limpo}.",
            f"Data de instalação: {data_inst}",
            "",
            *_bloco_faturamento_texto(perfil, cnpj),
            "",
            "Conseguem formalizar por e-mail?",
            *cc_lista,
        ]
        emails_html = "<br>".join(html.escape(e) for e in cc_lista)
        corpo_html = (
            f"<p>{html.escape(saudacao)}<br>"
            "Instalaremos nossas telas em um dos condomínios que vocês prestam serviço de manutenção nos elevadores, "
            "precisamos de um orçamento para acompanhamento. Abaixo seguem maiores detalhes:</p>"
            f"<p><strong>Local:</strong> {identificacao_html}<br>"
            f"{endereco_html}<br>"
            f"<strong>Quantidade de telas/elevadores:</strong> {html.escape(telas_num_txt)}<br>"
            f"Considerar {horas_n} {'hora' if horas_n == 1 else 'horas'} de acompanhamento, a partir das {html.escape(horario_limpo)}.<br>"
            f"<strong>Data de instalação:</strong> {html.escape(data_inst)}</p>"
            f"{_bloco_faturamento_html(perfil, cnpj)}"
            f"<p>Conseguem formalizar por e-mail?<br>{emails_html}</p>"
        )

    texto = "\n".join(linhas_txt)

    alertas: list[str] = []
    if not uf or uf not in PRACA_INFO:
        alertas.append("Defina a Praça (PE, RS ou PR) no card para puxar o CNPJ correto.")
    if not endereco:
        alertas.append("Card sem endereço preenchido.")
    if not cod_ponto:
        alertas.append("Card sem Cód. Ponto (necessário para o descritivo da NF).")
    if not qtd_telas:
        alertas.append("Card sem quantidade de telas/elevadores informada.")
    if not perfil["autorizado_por"] or not perfil["cpf"]:
        alertas.append("Preencha seus dados de faturamento (Nome, CPF, RG, Telefone) antes de enviar.")

    params_base = {"view": "cm", "fs": "1", "su": assunto, "cc": cc_str}
    if (para or "").strip():
        params_base["to"] = para.strip()

    gmail_url_vazio = "https://mail.google.com/mail/?" + urlencode(params_base)
    gmail_url_texto = "https://mail.google.com/mail/?" + urlencode(
        {**params_base, "body": texto}
    )

    return {
        "modelo": modelo_final,
        "modelo_sugerido": detectar_modelo(ticket.assignee),
        "empresa": ticket.assignee or "",
        "estado": uf or None,
        "cnpj": cnpj or None,
        "cod_ponto": cod_ponto or None,
        "telas": qtd_telas,
        "assunto": assunto,
        "para": (para or "").strip(),
        "cc": cc_str,
        "texto": texto,
        "html": corpo_html,
        "gmail_url_vazio": gmail_url_vazio,
        "gmail_url_texto": gmail_url_texto,
        "alertas": alertas,
        "perfil": perfil,
    }
