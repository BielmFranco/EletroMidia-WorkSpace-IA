"""A agenda da semana: a grade inteira, o tipo do serviço e o texto de envio.

A tela antiga obrigava a escolher instalador e período para ver uma linha de
cada vez. Estes testes defendem o contrário: uma consulta devolve a semana
toda, já com o que pede ação em evidência (obra sem dono, dois serviços no
mesmo dia) e com o serviço nomeado do mesmo jeito em todas as linhas.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.api import seguranca
from app.core.exceptions import DadosInvalidos
from app.schemas.ticket import TicketCriar
from app.services import agenda_service, ticket_service

# Uma segunda-feira, para a grade cair sempre no mesmo lugar.
SEGUNDA = date(2026, 11, 23)
QUINTA = date(2026, 11, 26)
SEXTA = date(2026, 11, 27)


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _obra(sessao, titulo, *, dia=SEGUNDA, fim=None, **extra):
    return ticket_service.criar_ticket(
        sessao,
        TicketCriar(title=titulo, start_date=dia, end_date=fim or dia, **extra),
    )


def _linha(dados, nome):
    return next(linha for linha in dados["linhas"] if linha["nome"] == nome)


# --- Tipo do serviço: modernização e LIFT são o mesmo -----------------------


def test_modernizacao_e_lift_saem_com_o_mesmo_rotulo(sessao) -> None:
    """A regra da operação: o mesmo trabalho não pode sair com dois nomes."""
    por_categoria = _obra(sessao, "Edifício A", category="Modernização")
    por_titulo = _obra(sessao, "Edifício B - LIFT")

    assert agenda_service.tipo_servico(por_categoria) == "MODERNIZAÇÃO/LIFT"
    assert agenda_service.tipo_servico(por_titulo) == "MODERNIZAÇÃO/LIFT"


def test_acento_e_caixa_nao_mudam_o_rotulo(sessao) -> None:
    for escrito in ("MODERNIZACAO", "modernização", "Lift"):
        assert (
            agenda_service.tipo_servico(_obra(sessao, f"Obra {escrito}"))
            == "MODERNIZAÇÃO/LIFT"
        )


def test_palavra_so_casa_inteira(sessao) -> None:
    """"lift" dentro de outra palavra não é o serviço."""
    obra = _obra(sessao, "Prédio Liftado Center", category="Instalação")
    assert agenda_service.tipo_servico(obra) == "Instalação"


def test_categoria_fora_da_tabela_passa_como_veio(sessao) -> None:
    obra = _obra(sessao, "Obra comum", category="Edifícios Residenciais")
    assert agenda_service.tipo_servico(obra) == "Edifícios Residenciais"


def test_obra_sem_categoria_nao_ganha_tipo_inventado(sessao) -> None:
    assert agenda_service.tipo_servico(_obra(sessao, "Obra sem nada")) is None


# --- A grade da semana ------------------------------------------------------


def test_semana_comeca_sempre_na_segunda(sessao) -> None:
    """Pedir a quinta devolve a semana dela, não uma grade começando na quinta."""
    dados = agenda_service.semana(sessao, de=QUINTA)

    assert dados["de"] == SEGUNDA.isoformat()
    assert len(dados["dias"]) == 7


def test_uma_linha_por_instalador_com_a_obra_no_dia_certo(sessao) -> None:
    _obra(sessao, "Obra do Alan", installer="Alan", dia=SEGUNDA)
    _obra(sessao, "Obra do Jose", installer="Jose", dia=QUINTA)

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    assert {linha["nome"] for linha in dados["linhas"]} == {"Alan", "Jose"}
    alan = _linha(dados, "Alan")
    assert [c["data"] for c in alan["celulas"] if c["obras"]] == [SEGUNDA.isoformat()]


def test_obra_de_varios_dias_ocupa_todos_eles(sessao) -> None:
    """O erro clássico: agrupar pelo início deixa o instalador parado no meio."""
    _obra(sessao, "Obra longa", installer="Alan", dia=SEGUNDA, fim=QUINTA)

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    assert _linha(dados, "Alan")["dias_com_obra"] == 4


def test_agrupar_por_empresa_troca_as_linhas(sessao) -> None:
    _obra(sessao, "Obra 1", installer="Alan", assignee="ELEVADORES ACTA LTDA.")
    _obra(sessao, "Obra 2", installer="Jose", assignee="ELEVADORES ACTA LTDA.")

    dados = agenda_service.semana(sessao, de=SEGUNDA, agrupar="empresa")

    assert [linha["nome"] for linha in dados["linhas"]] == ["ELEVADORES ACTA LTDA."]
    assert dados["linhas"][0]["obras"] == 2


def test_agrupamento_desconhecido_cai(sessao) -> None:
    with pytest.raises(DadosInvalidos):
        agenda_service.semana(sessao, de=SEGUNDA, agrupar="torre")


def test_obra_sem_instalador_vira_linha_propria_no_topo(sessao) -> None:
    """É a linha que pede ação; escondê-la junto das outras some com o problema."""
    _obra(sessao, "Com dono", installer="Alan")
    _obra(sessao, "Sem dono")

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    assert dados["linhas"][0]["nome"] == agenda_service.ROTULO_SEM_INSTALADOR
    assert dados["linhas"][0]["sem_responsavel"] is True
    assert dados["resumo"]["sem_responsavel"] == 1


def test_duas_obras_no_mesmo_dia_marcam_conflito(sessao) -> None:
    _obra(sessao, "Obra A", installer="Alan", dia=QUINTA)
    _obra(sessao, "Obra B", installer="Alan", dia=QUINTA)

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    conflitos = [c for c in _linha(dados, "Alan")["celulas"] if c["conflito"]]
    assert [c["data"] for c in conflitos] == [QUINTA.isoformat()]
    assert dados["resumo"]["conflitos"] == 1


def test_quinta_e_o_dia_de_envio(sessao) -> None:
    """A regra: a agenda sai toda quinta. O sistema marca o dia, não envia."""
    dados = agenda_service.semana(sessao, de=SEGUNDA)

    envio = [dia["data"] for dia in dados["dias"] if dia["dia_de_envio"]]
    assert envio == [QUINTA.isoformat()]


def test_obra_sem_data_fica_de_fora_mas_e_contada(sessao) -> None:
    """Sem esse número a agenda parece mais vazia do que a operação está."""
    ticket_service.criar_ticket(sessao, TicketCriar(title="Sem data", installer="Alan"))

    dados = agenda_service.semana(sessao, de=SEGUNDA)

    assert dados["linhas"] == []
    assert dados["resumo"]["sem_data"] == 1


def test_filtro_recorta_sem_mudar_a_grade(sessao) -> None:
    _obra(sessao, "Do Alan", installer="Alan")
    _obra(sessao, "Do Jose", installer="Jose")

    dados = agenda_service.semana(sessao, de=SEGUNDA, instalador="Alan")

    assert [linha["nome"] for linha in dados["linhas"]] == ["Alan"]
    assert len(dados["dias"]) == 7


def test_dia_mais_cheio_sai_no_resumo(sessao) -> None:
    _obra(sessao, "A", installer="Alan", dia=QUINTA)
    _obra(sessao, "B", installer="Jose", dia=QUINTA)
    _obra(sessao, "C", installer="Alan", dia=SEGUNDA)

    resumo = agenda_service.semana(sessao, de=SEGUNDA)["resumo"]

    assert resumo["dia_cheio"] == QUINTA.isoformat()
    assert resumo["dia_cheio_obras"] == 2
    assert resumo["obras"] == 3
    assert resumo["pessoas"] == 2


# --- O texto que vai ser enviado -------------------------------------------


def test_texto_segue_modelo_padrao_de_envio(sessao) -> None:
    _obra(
        sessao,
        "Residencial Horizonte",
        installer="Alan",
        assignee="Acta Elevadores",
        address="Av. Boa Viagem, 1200 - Recife",
        dia=QUINTA,
        fim=SEXTA,
        category="Modernização",
        tower="2",
        state="PE",
    )

    texto = agenda_service.texto_da_semana(agenda_service.semana(sessao, de=SEGUNDA))

    assert texto.startswith("Segue agenda:\n\n")
    assert (
        "Residencial Horizonte - Torre 2\n"
        "Endereço: Av. Boa Viagem, 1200 - Recife\n"
        "Data de Início: 26/11/2026\n"
        "Previsão de Término: 27/11/2026\n"
        "Empresa de Elevador: Acta Elevadores"
    ) in texto
    # Obra de 2 dias aparece uma única vez no texto, com início e previsão de término.
    assert texto.count("Residencial Horizonte") == 1


def test_texto_mostra_linha_endereco_vazia_quando_ausente(sessao) -> None:
    _obra(sessao, "Obra Sem Endereço", installer="Alan", assignee="OTIS", dia=SEGUNDA)

    texto = agenda_service.texto_da_semana(agenda_service.semana(sessao, de=SEGUNDA))

    assert (
        "Obra Sem Endereço\n"
        "Endereço:\n"
        "Data de Início: 23/11/2026\n"
    ) in texto


def test_texto_diz_quando_ha_obra_sem_data(sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Sem data"))

    texto = agenda_service.texto_da_semana(agenda_service.semana(sessao, de=SEGUNDA))

    assert "Nenhuma obra registrada neste período." in texto
    assert "1 obra(s) sem data não entram nesta agenda." in texto


def test_texto_ordena_obras_por_data_de_inicio(sessao) -> None:
    _obra(sessao, "Obra Quinta", installer="Alan", assignee="OTIS", dia=QUINTA)
    _obra(sessao, "Obra Segunda", installer="Alan", assignee="TKE", dia=SEGUNDA)

    texto = agenda_service.texto_da_semana(agenda_service.semana(sessao, de=SEGUNDA))

    assert texto.index("Obra Segunda") < texto.index("Obra Quinta")
    assert "Sábado" not in texto
    assert "Domingo" not in texto


# --- Rotas ------------------------------------------------------------------


def test_rotas_da_semana_exigem_token(cliente) -> None:
    assert cliente.get("/api/agenda/semana").status_code == 401
    assert cliente.get("/api/agenda/texto").status_code == 401
    assert cliente.get("/api/agenda/empresas").status_code == 401


def test_rota_da_semana_devolve_a_grade(cliente, token, sessao) -> None:
    _obra(sessao, "Obra do Alan", installer="Alan", dia=QUINTA)

    corpo = cliente.get(
        f"/api/agenda/semana?de={QUINTA.isoformat()}", headers=_auth(token)
    ).json()

    assert corpo["de"] == SEGUNDA.isoformat()
    assert [linha["nome"] for linha in corpo["linhas"]] == ["Alan"]


def test_rota_do_texto_devolve_o_recado_pronto(cliente, token, sessao) -> None:
    _obra(sessao, "Obra do Alan", installer="Alan", assignee="TKE", dia=QUINTA)

    corpo = cliente.get(
        f"/api/agenda/texto?de={QUINTA.isoformat()}", headers=_auth(token)
    ).json()

    assert "Segue agenda:" in corpo["texto"]
    assert "Obra do Alan" in corpo["texto"]
    assert "Empresa de Elevador: TKE" in corpo["texto"]


def test_rota_lista_empresas_do_banco(cliente, token, sessao) -> None:
    _obra(sessao, "Obra", assignee="ELEVADORES ACTA LTDA.")

    itens = cliente.get("/api/agenda/empresas", headers=_auth(token)).json()["itens"]

    assert itens == [{"nome": "ELEVADORES ACTA LTDA.", "obras": 1}]


def test_importacao_preset_puxa_e_atualiza_endereco_sem_duplicar(sessao) -> None:
    from app.importacao import presets
    from app.importacao.leitor import TabelaPlanilha
    from app.services import importacao_service

    cabecalhos = [
        "Nº Obra",
        "Ponto",
        "Estado",
        "Manutenção dos Elevadores",
        "Endereço",
        "Início Instalação",
        "Fim Instalação",
    ]
    detectado = presets.detectar(cabecalhos)
    assert detectado is not None
    _, mapa = detectado
    assert mapa.address == "Endereço"

    # Cria o card inicialmente sem endereço (como cards antigos do banco).
    existente = ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Solar das Palmeiras",
            external_id="21999",
            state="PE",
            assignee="Acta Elevadores",
            start_date=SEGUNDA,
            end_date=SEGUNDA,
        ),
    )
    assert existente.address is None

    tabela = TabelaPlanilha(
        cabecalhos=cabecalhos,
        linhas=[
            [
                "21999",
                "Solar das Palmeiras",
                "PE",
                "Acta Elevadores",
                "Rua das Flores, 450 - Recife",
                "23/11/2026",
                "23/11/2026",
            ]
        ],
    )
    previa = importacao_service.preparar(sessao, tabela, mapa)
    assert len(previa.validos) == 0
    assert len(previa.atualizados) == 1
    assert "address" in previa.atualizados[0].campos

    imp = importacao_service.executar(
        sessao, nome_arquivo="status_obras.xlsx", tabela=tabela, mapa=mapa
    )
    assert imp.records_count == 0
    assert imp.updated_count == 1

    texto = agenda_service.texto_da_semana(agenda_service.semana(sessao, de=SEGUNDA))
    assert "Endereço: Rua das Flores, 450 - Recife" in texto


def test_rota_recusa_agrupamento_invalido(cliente, token) -> None:
    resposta = cliente.get("/api/agenda/semana?agrupar=torre", headers=_auth(token))
    assert resposta.status_code == 400
