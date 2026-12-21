"""Assistente de IA: ferramentas de leitura, laço de conversa e rotas.

Nenhum teste chama a API do Gemini — o laço é exercido com um modelo falso que
devolve respostas roteirizadas. Isso cobre tudo menos a tradução para o SDK, que
só roda com uma chave real (o usuário verifica).
"""

from __future__ import annotations

import dataclasses

from fastapi.testclient import TestClient

from app.api import seguranca
from app.api.server import criar_app
from app.core.exceptions import LimiteIAExcedido
from app.database.models import Prioridade
from app.ia import ferramentas
from app.ia.modelo import ChamadaFerramenta, RespostaModelo
from app.schemas.ticket import TicketCriar
from app.services import ia_service, ticket_service


class ModeloFalso:
    """Devolve respostas roteirizadas e guarda o histórico que recebeu."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.historicos = []

    def gerar(self, historico, declaracoes):
        self.historicos.append([dict(h) for h in historico])
        return self.respostas.pop(0)


def _auth(token):
    return {seguranca.CABECALHO: token}


# --- Ferramentas (só leitura) ----------------------------------------------


def test_ferramentas_so_leem_ou_preparam() -> None:
    # O modelo nunca executa: só consultas e uma ferramenta de *preparo*.
    # Nada de executar_* ao alcance dele — quem executa é o clique (rota).
    assert set(ferramentas.FERRAMENTAS) == {
        "resumo_demandas",
        "listar_colunas",
        "buscar_demandas",
        "panorama_operacao",
        "agenda_da_semana",
        "buscar_diario",
        "preparar_mover_card",
        "preparar_criar_diario",
        "preparar_editar_diario",
        "preparar_excluir_diario",
    }
    assert not any(n.startswith(("executar", "aprovar", "mover")) for n in ferramentas.FERRAMENTAS)


def test_toda_ferramenta_tem_declaracao_e_vice_versa() -> None:
    """Ferramenta sem declaração o modelo não acha; declaração sem ferramenta
    quebra a conversa quando ele a chama."""
    assert {d["name"] for d in ferramentas.DECLARACOES} == set(ferramentas.FERRAMENTAS)


def test_panorama_e_o_mesmo_da_tela(sessao) -> None:
    """O consultor e a tela não podem dar números diferentes."""
    from app.services import painel_service

    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra sem data"))

    panorama = ferramentas.panorama_operacao(sessao)

    visao = painel_service.visao(sessao)
    assert panorama["numeros"] == {k: visao[k] for k in ferramentas.NUMEROS_PANORAMA}
    assert "1 demanda(s) em aberto, de 1 no total; 0 concluída(s)." in panorama["frases"]


def test_agenda_da_semana_traz_disponiveis(sessao) -> None:
    from app.services import instalador_service

    instalador_service.criar(sessao, "Gleidson")

    agenda = ferramentas.agenda_da_semana(sessao)

    linha = next(l for l in agenda["linhas"] if l["nome"] == "Gleidson")
    assert linha["obras_na_semana"] == 0
    assert all("Gleidson" in d["disponiveis"] for d in agenda["dias"])


def test_interpretar_data_poe_o_ano_certo() -> None:
    from datetime import date

    hoje = date(2026, 11, 29)
    ler = ferramentas.interpretar_data

    assert ler("16/12", hoje) == date(2026, 12, 16)
    assert ler("2026-12-16", hoje) == date(2026, 12, 16)
    assert ler("05/01", hoje) == date(2027, 1, 5)  # janeiro que vem
    assert ler("10/11", hoje) == date(2026, 11, 10)  # passou há pouco: este ano
    assert ler("16/12/26", hoje) == date(2026, 12, 16)
    assert ler("31/02", hoje) is None
    assert ler("amanhã", hoje) is None


def test_agenda_de_outra_semana_destaca_o_dia(sessao) -> None:
    """Bug visto na tela: "tem obra dia 16/12?" consultava a semana atual e
    respondia que não. Com a data, a semana certa vem e o dia vem pronto."""
    from datetime import date

    ticket_service.criar_ticket(
        sessao,
        TicketCriar(
            title="Acacia - Bloco A",
            installer="Gleidson",
            start_date=date(2026, 12, 16),
            end_date=date(2026, 12, 16),
        ),
    )

    agenda = ferramentas.agenda_da_semana(sessao, data="2026-12-16")

    assert agenda["de"] == "2026-12-14"
    assert agenda["dia_pedido"]["obras"] == ["Acacia - Bloco A (Gleidson)"]
    assert agenda["dia_pedido"]["frase"] == "16/12/2026 (quarta): 1 obra(s): Acacia - Bloco A (Gleidson)."
    vazio = ferramentas.agenda_da_semana(sessao, data="2026-12-17")["dia_pedido"]
    assert vazio["total_obras"] == 0
    assert "erro" in ferramentas.agenda_da_semana(sessao, data="31/02")
    assert "dia_pedido" not in ferramentas.agenda_da_semana(sessao)


def test_agenda_por_periodo_atravessa_semanas(sessao) -> None:
    """Bug visto na tela: "do dia 10/12 ao 16/12" via só a semana do dia 10 e
    dizia "sem obra" no dia 16, que tinha obra."""
    from datetime import date

    for titulo, dia, quem in [
        ("Silo Libanes", date(2026, 12, 10), "Gleidson"),
        ("Massape", date(2026, 12, 16), "JF"),
    ]:
        ticket_service.criar_ticket(
            sessao, TicketCriar(title=titulo, installer=quem, start_date=dia, end_date=dia)
        )

    periodo = ferramentas.agenda_da_semana(sessao, data="10/12/2026", ate="16/12/2026")["periodo"]

    assert periodo["total_obras"] == 2
    assert len(periodo["frases"]) == 7
    assert periodo["frases"][0] == "10/12/2026 (quinta): 1 obra(s): Silo Libanes (Gleidson)."
    assert periodo["frases"][-1] == "16/12/2026 (quarta): 1 obra(s): Massape (JF)."
    assert periodo["frases"][1] == "11/12/2026 (sexta): nenhuma obra registrada."
    longo = ferramentas.agenda_da_semana(sessao, data="01/01/2027", ate="01/03/2027")
    assert "erro" in longo


def test_varios_dias_numa_chamada(sessao) -> None:
    from datetime import date

    ticket_service.criar_ticket(
        sessao,
        TicketCriar(title="Silo", installer="Gleidson", start_date=date(2026, 12, 10), end_date=date(2026, 12, 10)),
    )

    agenda = ferramentas.agenda_da_semana(sessao, data="10/12/2026, 12/12/2026")

    assert agenda["dias_pedidos"] == [
        "10/12/2026 (quinta): 1 obra(s): Silo (Gleidson).",
        "12/12/2026 (sábado): nenhuma obra registrada.",
    ]


def test_colunas_curtas_trazem_os_titulos(sessao) -> None:
    from app.services import kanban_service

    feito = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra pronta"))
    ticket_service.mover_ticket(sessao, feito.id, coluna_id=kanban_service.coluna_final(sessao).id)

    colunas = {c["coluna"]: c for c in ferramentas.listar_colunas(sessao)}

    assert colunas["Concluído"]["obras"] == ["Obra pronta"]
    assert "obras" not in colunas["A fazer"]  # vazia: só a contagem


def test_coluna_longa_vem_inteira_e_vai_para_a_tela(sessao) -> None:
    """30 cards no Concluído: vem tudo (até 50) mesmo o modelo pedindo 10, e
    a lista é marcada para a tela — o modelo só diz o total."""
    from app.services import kanban_service

    final = kanban_service.coluna_final(sessao).id
    for i in range(30):
        t = ticket_service.criar_ticket(sessao, TicketCriar(title=f"Obra {i:02d}"))
        ticket_service.mover_ticket(sessao, t.id, coluna_id=final)

    achado = ferramentas.buscar_demandas(sessao, coluna="Concluído", limite=10)

    assert achado["total_encontradas"] == 30
    assert achado["mostrando"] == 30
    assert achado["lista_na_tela"] is True
    assert "Obra 00" not in achado["frase"]  # o modelo não recebe a lista para ditar
    assert set(achado["demandas"][0]) == {
        "id", "titulo", "numero", "coluna", "responsavel", "instalador", "instalacao_inicio",
    }
    colunas = {c["coluna"]: c for c in ferramentas.listar_colunas(sessao)}
    assert "obras" not in colunas["Concluído"]  # longa: só a contagem


def test_buscar_por_coluna_sem_acento(sessao) -> None:
    from app.services import kanban_service

    feito = ticket_service.criar_ticket(sessao, TicketCriar(title="Obra pronta"))
    ticket_service.criar_ticket(sessao, TicketCriar(title="Obra parada"))
    ticket_service.mover_ticket(sessao, feito.id, coluna_id=kanban_service.coluna_final(sessao).id)

    achado = ferramentas.buscar_demandas(sessao, coluna="concluido")

    assert [d["titulo"] for d in achado["demandas"]] == ["Obra pronta"]
    assert achado["frase"] == "1 demanda(s) encontrada(s) na coluna Concluído: Obra pronta (em Concluído)."
    assert "erro" in ferramentas.buscar_demandas(sessao, coluna="inexistente")


def test_buscar_sem_data_e_por_instalador(sessao) -> None:
    from datetime import date

    ticket_service.criar_ticket(sessao, TicketCriar(title="Com data", installer="JF", start_date=date(2026, 12, 3)))
    ticket_service.criar_ticket(sessao, TicketCriar(title="Sem data"))

    sem = ferramentas.buscar_demandas(sessao, sem_data=True)["demandas"]
    do_jf = ferramentas.buscar_demandas(sessao, instalador="jf")["demandas"]

    assert [d["titulo"] for d in sem] == ["Sem data"]
    assert [d["titulo"] for d in do_jf] == ["Com data"]
    assert do_jf[0]["instalacao_inicio"] == "2026-12-03"


def test_buscar_demandas(sessao) -> None:
    ticket_service.criar_ticket(
        sessao, TicketCriar(title="Trocar lâmpada", assignee="Ana")
    )
    ticket_service.criar_ticket(sessao, TicketCriar(title="Revisar contrato"))

    achados = ferramentas.buscar_demandas(sessao, busca="Ana")["demandas"]

    assert [d["titulo"] for d in achados] == ["Trocar lâmpada"]
    assert achados[0]["coluna"] == "Backlog"


def test_resumo_demandas(sessao) -> None:
    ticket_service.criar_ticket(
        sessao, TicketCriar(title="X", priority=Prioridade.CRITICA)
    )
    resumo = ferramentas.resumo_demandas(sessao)
    assert resumo["total"] == 1


# --- Laço de conversa -------------------------------------------------------


def test_conversa_resposta_direta(fabrica_sessao) -> None:
    modelo = ModeloFalso([RespostaModelo(texto="Olá, posso ajudar.")])

    resposta, _ = ia_service.conversar(modelo, fabrica_sessao, [], "oi")

    assert resposta == "Olá, posso ajudar."


def test_conversa_usa_ferramenta(fabrica_sessao, sessao) -> None:
    ticket_service.criar_ticket(sessao, TicketCriar(title="Pendente"))
    modelo = ModeloFalso(
        [
            RespostaModelo(chamadas=[ChamadaFerramenta("resumo_demandas", {})]),
            RespostaModelo(texto="Você tem 1 demanda."),
        ]
    )

    resposta, historico = ia_service.conversar(
        modelo, fabrica_sessao, [], "quantas demandas?"
    )

    assert resposta == "Você tem 1 demanda."
    # A segunda chamada ao modelo já viu o resultado da ferramenta.
    segunda_vez = modelo.historicos[1]
    assert any(h["papel"] == "ferramenta" for h in segunda_vez)


def test_ferramenta_desconhecida_nao_quebra(fabrica_sessao) -> None:
    modelo = ModeloFalso(
        [
            RespostaModelo(chamadas=[ChamadaFerramenta("apagar_tudo", {})]),
            RespostaModelo(texto="Não consegui isso."),
        ]
    )

    resposta, _ = ia_service.conversar(modelo, fabrica_sessao, [], "o que dá para fazer?")

    assert resposta == "Não consegui isso."
    erro = modelo.historicos[1][-1]["resultado"]
    assert "desconhecida" in erro["erro"]


def test_responder_persiste_conversa(fabrica_sessao) -> None:
    modelo = ModeloFalso(
        [
            RespostaModelo(texto="Primeira resposta."),
            RespostaModelo(texto="Segunda resposta."),
        ]
    )

    cid, r1, _ = ia_service.responder(modelo, fabrica_sessao, "oi")
    assert r1 == "Primeira resposta."

    # Continua a mesma conversa: o histórico anterior volta ao modelo.
    cid2, r2, _ = ia_service.responder(
        modelo, fabrica_sessao, "e agora?", conversa_id=cid
    )
    assert cid2 == cid
    historico_visto = modelo.historicos[-1]
    textos = [h.get("texto") for h in historico_visto]
    assert "oi" in textos and "Primeira resposta." in textos


def test_responder_expoe_ferramentas(fabrica_sessao, sessao) -> None:
    # A resposta carrega o resultado cru da ferramenta, para a tela montar o
    # cartão a partir dos números do banco — não do texto do modelo.
    ticket_service.criar_ticket(sessao, TicketCriar(title="Pendente"))
    modelo = ModeloFalso(
        [
            RespostaModelo(chamadas=[ChamadaFerramenta("resumo_demandas", {})]),
            RespostaModelo(texto="Você tem demandas."),
        ]
    )

    _cid, _resp, ferramentas_usadas = ia_service.responder(
        modelo, fabrica_sessao, "quantas?"
    )

    assert [f["nome"] for f in ferramentas_usadas] == ["resumo_demandas"]
    assert ferramentas_usadas[0]["resultado"]["total"] == 1


# --- Rotas ------------------------------------------------------------------


def test_ia_estado_desligado(cliente, token) -> None:
    resposta = cliente.get("/api/ia/estado", headers=_auth(token))
    assert resposta.status_code == 200
    assert resposta.json()["habilitada"] is False


def test_ia_mensagem_desligado_409(cliente, token) -> None:
    resposta = cliente.post(
        "/api/ia/mensagem", json={"texto": "oi"}, headers=_auth(token)
    )
    assert resposta.status_code == 409


def test_ia_mensagem_responde_com_ia_ligada(config, token, fabrica_sessao) -> None:
    cfg = dataclasses.replace(
        config, ia_habilitada=True, gemini_api_key="chave-de-teste"
    )
    modelo = ModeloFalso([RespostaModelo(texto="Você tem demandas a revisar.")])

    with TestClient(criar_app(cfg, token, fabrica_sessao, modelo_ia=modelo)) as c:
        resposta = c.post(
            "/api/ia/mensagem", json={"texto": "resumo"}, headers=_auth(token)
        )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert "demandas" in corpo["resposta"]
    assert corpo["conversa_id"] is not None
    assert corpo["ferramentas"] == []


def test_ia_mensagem_limite_excedido_429(config, token, fabrica_sessao) -> None:
    # Cota do Gemini esgotada: o usuário vê 429 com motivo claro, não 502 genérico.
    cfg = dataclasses.replace(
        config, ia_habilitada=True, gemini_api_key="chave-de-teste"
    )

    class ModeloSemCota:
        def gerar(self, historico, declaracoes):
            raise LimiteIAExcedido("A cota de uso do Gemini se esgotou por agora.")

    with TestClient(criar_app(cfg, token, fabrica_sessao, modelo_ia=ModeloSemCota())) as c:
        resposta = c.post(
            "/api/ia/mensagem", json={"texto": "oi"}, headers=_auth(token)
        )

    assert resposta.status_code == 429
    assert "cota" in resposta.json()["detail"].lower()
