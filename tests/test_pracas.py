"""Isolamento por Praça / Estado (PE, RS, PR e Todas as praças) em todo o sistema."""

from __future__ import annotations

import base64
from datetime import date

from app.api import seguranca
from app.database.models import Prioridade
from app.ia import ferramentas
from app.ia.modelo import ChamadaFerramenta, RespostaModelo
from app.schemas.ticket import TicketCriar
from app.services import ticket_service


def _auth(token: str) -> dict:
    return {seguranca.CABECALHO: token}


def _csv_b64(texto: str) -> str:
    return base64.b64encode(texto.encode("utf-8")).decode("ascii")


def _criar(sessao, titulo: str, **campos):
    return ticket_service.criar_ticket(sessao, TicketCriar(title=titulo, **campos))


def _titulos_kanban(cliente, token: str, sufixo: str = "") -> list[str]:
    dados = cliente.get(f"/api/kanban{sufixo}", headers=_auth(token)).json()
    return [t["title"] for c in dados["colunas"] for t in c["tickets"]]


def test_importar_rs_e_pr_devolve_praca_e_isola_quadro(cliente, token) -> None:
    mapa = {"title": "Ponto", "external_id": "Obra", "state": "Estado"}
    for uf, nome, cod in (("PE", "Recife Obra", "101"), ("RS", "Porto Alegre Obra", "202"), ("PR", "Curitiba Obra", "303")):
        csv_txt = f"Obra;Ponto;Estado\n{cod};{nome};{uf}\n"
        resp = cliente.post(
            "/api/importacoes",
            headers=_auth(token),
            json={"nome": f"obras-{uf}.csv", "conteudo_b64": _csv_b64(csv_txt), "mapa": mapa},
        )
        assert resp.status_code == 201
        assert resp.json()["estados"] == [uf]

    assert _titulos_kanban(cliente, token, "?estado=PE") == ["Recife Obra"]
    assert _titulos_kanban(cliente, token, "?estado=RS") == ["Porto Alegre Obra"]
    assert _titulos_kanban(cliente, token, "?estado=PR") == ["Curitiba Obra"]
    assert set(_titulos_kanban(cliente, token, "")) == {
        "Recife Obra",
        "Porto Alegre Obra",
        "Curitiba Obra",
    }


def test_mesmo_codigo_em_pracas_diferentes_nao_interfere(cliente, token) -> None:
    mapa = {"title": "Ponto", "external_id": "Obra", "state": "Estado"}
    for uf, nome in (("PE", "Obra PE 100"), ("RS", "Obra RS 100")):
        csv_txt = f"Obra;Ponto;Estado\n100;{nome};{uf}\n"
        resp = cliente.post(
            "/api/importacoes",
            headers=_auth(token),
            json={"nome": f"{uf}.csv", "conteudo_b64": _csv_b64(csv_txt), "mapa": mapa},
        )
        assert resp.status_code == 201
        assert resp.json()["criados"] == 1

    assert _titulos_kanban(cliente, token, "?estado=PE") == ["Obra PE 100"]
    assert _titulos_kanban(cliente, token, "?estado=RS") == ["Obra RS 100"]

    # Reimportar RS com mesmo código atualiza apenas o card de RS.
    csv_rs_novo = "Obra;Ponto;Estado\n100;Obra RS 100 Atualizada;RS\n"
    reimp = cliente.post(
        "/api/importacoes",
        headers=_auth(token),
        json={"nome": "RS2.csv", "conteudo_b64": _csv_b64(csv_rs_novo), "mapa": mapa},
    ).json()
    assert reimp["criados"] == 0
    assert reimp["atualizados"] == 1
    assert reimp["estados"] == ["RS"]
    assert _titulos_kanban(cliente, token, "?estado=PE") == ["Obra PE 100"]
    assert _titulos_kanban(cliente, token, "?estado=RS") == ["Obra RS 100 Atualizada"]


def test_importar_sem_coluna_uf_usa_estado_padrao(cliente, token) -> None:
    csv_txt = "Ponto\nObra Londrina\n"
    previa = cliente.post(
        "/api/importacoes/previa",
        headers=_auth(token),
        json={
            "nome": "sem-uf.csv",
            "conteudo_b64": _csv_b64(csv_txt),
            "mapa": {"title": "Ponto"},
            "estado_padrao": "PR",
        },
    )
    assert previa.status_code == 200
    assert previa.json()["estados"] == ["PR"]

    feito = cliente.post(
        "/api/importacoes",
        headers=_auth(token),
        json={
            "nome": "sem-uf.csv",
            "conteudo_b64": _csv_b64(csv_txt),
            "mapa": {"title": "Ponto"},
            "estado_padrao": "PR",
        },
    ).json()
    assert feito["estados"] == ["PR"]
    assert _titulos_kanban(cliente, token, "?estado=PR") == ["Obra Londrina"]
    assert _titulos_kanban(cliente, token, "?estado=PE") == []


def test_filtros_e_importacoes_respeitam_praca(cliente, token) -> None:
    mapa = {"title": "Ponto", "assignee": "Empresa", "state": "Estado"}
    for uf, emp in (("PE", "ELEMAC"), ("RS", "SUL ELEVADORES")):
        csv_txt = f"Ponto;Empresa;Estado\nObra {uf};{emp};{uf}\n"
        cliente.post(
            "/api/importacoes",
            headers=_auth(token),
            json={"nome": f"arq-{uf}.csv", "conteudo_b64": _csv_b64(csv_txt), "mapa": mapa},
        )

    filtros_rs = cliente.get("/api/filtros?estado=RS", headers=_auth(token)).json()
    assert filtros_rs["empresas"] == ["SUL ELEVADORES"]
    assert filtros_rs["estados"] == ["PE", "RS"]

    imps_rs = cliente.get("/api/importacoes?estado=RS", headers=_auth(token)).json()["itens"]
    por_arq = {i["arquivo"]: i["no_quadro"] for i in imps_rs}
    assert por_arq == {"arq-RS.csv": 1, "arq-PE.csv": 0}


def test_painel_dashboard_e_dia_isolam_alertas_e_contagens(cliente, token, sessao) -> None:
    _criar(sessao, "Crítica PE", state="PE", priority=Prioridade.CRITICA)
    _criar(
        sessao,
        "Agendada RS",
        state="RS",
        priority=Prioridade.MEDIA,
        installer="Equipe Sul",
        start_date=date.today(),
        end_date=date.today(),
    )

    painel_pe = cliente.get("/api/painel?estado=PE", headers=_auth(token)).json()
    painel_rs = cliente.get("/api/painel?estado=RS", headers=_auth(token)).json()
    painel_pr = cliente.get("/api/painel?estado=PR", headers=_auth(token)).json()
    painel_todos = cliente.get("/api/painel", headers=_auth(token)).json()

    assert painel_pe["total"] == 1
    assert painel_pe["criticas_abertas"] == 1
    assert any("crítica" in a["texto"] for a in painel_pe["alertas"])

    assert painel_rs["total"] == 1
    assert painel_rs["criticas_abertas"] == 0
    assert painel_rs["alertas"] == []

    assert painel_pr["total"] == 0
    assert painel_todos["total"] == 2

    dia_rs = cliente.get("/api/painel/dia?estado=RS", headers=_auth(token)).json()
    assert [i["title"] for i in dia_rs["instalacoes"]] == ["Agendada RS"]

    dash_rs = cliente.get("/api/dashboard?estado=RS", headers=_auth(token)).json()
    assert dash_rs["total"] == 1


def test_agenda_e_datas_no_titulo_isolam_por_praca(cliente, token, sessao) -> None:
    hoje = date.today()
    _criar(sessao, "Obra Recife", state="PE", installer="Gleidson", assignee="OTIS", start_date=hoje, end_date=hoje)
    _criar(sessao, "Obra Gramado", state="RS", installer="Lucas", assignee="KONE", start_date=hoje, end_date=hoje)
    _criar(sessao, "Sem data PE - 20/12/2026", state="PE")
    _criar(sessao, "Sem data RS - 21/12/2026", state="RS")

    semana_rs = cliente.get("/api/agenda/semana?estado=RS", headers=_auth(token)).json()
    assert semana_rs["resumo"]["obras"] == 1
    assert semana_rs["resumo"]["sem_data"] == 1

    texto_rs = cliente.get("/api/agenda/texto?estado=RS", headers=_auth(token)).json()["texto"]
    assert "Segue agenda:" in texto_rs
    assert "Obra Gramado" in texto_rs
    assert "Empresa de Elevador: KONE" in texto_rs
    assert "Obra Recife" not in texto_rs

    emp_rs = cliente.get("/api/agenda/empresas?estado=RS", headers=_auth(token)).json()["itens"]
    assert [e["nome"] for e in emp_rs] == ["KONE"]

    contagem_rs = cliente.get("/api/agenda/datas-no-titulo?estado=RS", headers=_auth(token)).json()
    assert contagem_rs["cards"] == 1
    preenchidos = cliente.post("/api/agenda/datas-no-titulo?estado=RS", headers=_auth(token)).json()
    assert preenchidos["preenchidos"] == 1
    # A obra de PE continua intocada.
    assert cliente.get("/api/agenda/datas-no-titulo?estado=PE", headers=_auth(token)).json()["cards"] == 1


def test_lixeira_e_esvaziar_respeitam_praca(cliente, token, sessao) -> None:
    pe = _criar(sessao, "Apagada PE", state="PE")
    rs = _criar(sessao, "Apagada RS", state="RS")
    ticket_service.excluir_ticket(sessao, pe.id)
    ticket_service.excluir_ticket(sessao, rs.id)

    lix_rs = cliente.get("/api/lixeira?estado=RS", headers=_auth(token)).json()
    assert lix_rs["total"] == 1
    assert [i["title"] for i in lix_rs["itens"]] == ["Apagada RS"]

    apagados = cliente.delete("/api/lixeira?estado=RS", headers=_auth(token)).json()
    assert apagados["apagados"] == 1

    # O card de PE na lixeira sobrevive intacto ao esvaziar a lixeira de RS.
    lix_pe = cliente.get("/api/lixeira?estado=PE", headers=_auth(token)).json()
    assert lix_pe["total"] == 1
    assert [i["title"] for i in lix_pe["itens"]] == ["Apagada PE"]


def test_consultor_ferramentas_e_proposta_mover_isolam_por_praca(sessao) -> None:
    _criar(sessao, "Torre Central", state="PE")
    rs = _criar(sessao, "Torre Central", state="RS")
    _criar(sessao, " Exclusiva PE", state="PE")

    assert ferramentas.resumo_demandas(sessao, estado="RS")["total"] == 1
    assert ferramentas.panorama_operacao(sessao, estado="RS")["numeros"]["total"] == 1
    busca_rs = ferramentas.buscar_demandas(sessao, estado="RS")
    assert busca_rs["total_encontradas"] == 1
    assert busca_rs["demandas"][0]["id"] == rs.id

    # Sem filtro de praça, "Torre Central" é ambígua (2 cards); em RS, acha só a de RS.
    ambigua = ferramentas.preparar_mover_card(sessao, card="Torre Central", coluna="Concluído")
    assert "erro" in ambigua
    isolada = ferramentas.preparar_mover_card(
        sessao, card="Torre Central", coluna="Concluído", estado="RS"
    )
    assert isolada["proposta"]["card"] == "Torre Central"

    # Card exclusivo de PE não pode ser movido quando o usuário está em RS.
    bloqueada = ferramentas.preparar_mover_card(
        sessao, card="Exclusiva PE", coluna="Concluído", estado="RS"
    )
    assert "Não achei" in bloqueada["erro"]


def test_rota_ia_mensagem_propaga_estado_para_ferramentas(
    fabrica_sessao, config
) -> None:
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from app.api.server import criar_app

    config_com_ia = replace(config, ia_habilitada=True, ia_motor="local")

    class ModeloFalso:
        def __init__(self) -> None:
            self.passo = 0

        def gerar(self, historico, declaracoes):
            self.passo += 1
            if self.passo == 1:
                return RespostaModelo(
                    texto=None,
                    chamadas=[ChamadaFerramenta(nome="resumo_demandas", argumentos={})],
                )
            ultimo = [h for h in historico if h.get("papel") == "ferramenta"][-1]
            return RespostaModelo(
                texto=f"Total na praça: {ultimo['resultado']['total']}",
                chamadas=[],
            )

    with fabrica_sessao() as s:
        _criar(s, "Obra PE 1", state="PE")
        _criar(s, "Obra PE 2", state="PE")
        _criar(s, "Obra PR 1", state="PR")

    tok = "tok-teste-praca"
    app = criar_app(config_com_ia, tok, fabrica_sessao, modelo_ia=ModeloFalso())
    cli = TestClient(app)

    resp = cli.post(
        "/api/ia/mensagem",
        headers=_auth(tok),
        json={"texto": "Quantas demandas temos?", "estado": "PR"},
    )
    assert resp.status_code == 200
    assert resp.json()["resposta"] == "Total na praça: 1"


def test_estado_invalido_na_query_responde_400(cliente, token) -> None:
    resp = cliente.get("/api/kanban?estado=ABC", headers=_auth(token))
    assert resp.status_code == 400
