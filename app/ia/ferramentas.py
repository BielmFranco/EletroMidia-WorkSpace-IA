"""Ferramentas de leitura que o modelo pode chamar. Nenhuma altera o banco.

Cada função recebe uma sessão e devolve dados já em JSON. As declarações
(`DECLARACOES`) descrevem as ferramentas para o modelo no formato de
function-calling. `FERRAMENTAS` liga o nome ao código.

Só leitura: é o que garante que, nesta fase, o assistente não muda nada.
"""

from __future__ import annotations

from typing import Callable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models import ColunaKanban, Prioridade, Ticket
from app.services import agenda_service, dashboard_service, painel_service

LIMITE_BUSCA = 50


def resumo_demandas(sessao: Session) -> dict:
    """Resumo numérico: total, por prioridade, por coluna, por responsável, por dia."""
    return dashboard_service.resumo(sessao)


def listar_colunas(sessao: Session) -> list[dict]:
    """Colunas do quadro com a contagem de demandas em cada uma."""
    return dashboard_service.resumo(sessao)["por_coluna"]


NUMEROS_PANORAMA = (
    "hoje", "total", "abertas", "concluidas", "criticas_abertas", "criadas_7d",
    "concluidas_30d", "instalacoes_semana", "com_data", "sem_data", "prazo_vencido",
)


def panorama_operacao(sessao: Session) -> dict:
    """O mesmo panorama do alto da tela do Consultor: alertas e indicadores.

    Os números saem da mesma função que a tela usa
    (painel_service.visao): o consultor e a tela não podem divergir. As
    `frases` dizem o mesmo em português pronto — na bancada, o modelo local
    pequeno confundia "total" com "em aberto" lendo só as chaves; com a frase
    montada aqui, ele repete o número certo.
    """
    v = painel_service.visao(sessao)
    cobertura = round(100 * v["com_data"] / v["total"]) if v["total"] else 0
    frases = [
        f"Hoje é {v['hoje']}.",
        f"{v['abertas']} demanda(s) em aberto, de {v['total']} no total; "
        f"{v['concluidas']} concluída(s).",
        f"{v['criticas_abertas']} demanda(s) crítica(s) em aberto.",
        f"{v['instalacoes_semana']} instalação(ões) nesta semana "
        f"({v['semana']['de']} a {v['semana']['ate']}).",
        f"Cobertura da agenda: {cobertura}% — {v['com_data']} de {v['total']} "
        f"obra(s) com data de instalação; {v['sem_data']} sem data.",
        f"{v['prazo_vencido']} demanda(s) com prazo de contrato vencido.",
    ]
    if v["por_empresa"]:
        topo = ", ".join(f"{e['responsavel']} ({e['total']})" for e in v["por_empresa"][:3])
        frases.append(f"Empresas de elevador com mais demandas: {topo}.")
    frases += [f"Alerta: {a['texto']}" for a in v["alertas"]] or ["Nenhum alerta."]
    # Só os números de topo vão junto. As listas por coluna e por empresa
    # inteiras dobravam o texto lido pelo modelo local — e o tempo de resposta
    # no processador — sem mudar nenhuma resposta.
    numeros = {chave: v[chave] for chave in NUMEROS_PANORAMA}
    return {"frases": frases, "numeros": numeros}


def agenda_da_semana(sessao: Session, *, agrupar: str = "instalador") -> dict:
    """A semana atual por instalador (ou empresa): carga e dias disponíveis.

    Enxuta de propósito — só o que responde "quem está ocupado, quem está
    livre e em que dia". As obras de cada dia vão pelo título, sem os campos
    todos: cada campo a mais é dado a mais saindo da máquina.
    """
    if agrupar not in ("instalador", "empresa"):
        agrupar = "instalador"
    dados = agenda_service.semana(sessao, agrupar=agrupar)
    return {
        "de": dados["de"],
        "ate": dados["ate"],
        "agrupado_por": agrupar,
        "linhas": [
            {
                "nome": linha["nome"],
                "obras_na_semana": linha["obras"],
                "dias_com_obra": linha["dias_com_obra"],
                "dias_disponiveis": linha.get("dias_disponiveis"),
                "obras": sorted(
                    {o["title"] for c in linha["celulas"] for o in c["obras"]}
                ),
            }
            for linha in dados["linhas"]
        ],
        "dias": [
            {
                "data": dia["data"],
                "obras": dia["obras"],
                "disponiveis": dia["disponiveis"],
                "dia_de_envio": dia["dia_de_envio"],
            }
            for dia in dados["dias"]
        ],
    }


def buscar_demandas(
    sessao: Session,
    *,
    busca: str | None = None,
    prioridade: str | None = None,
    instalador: str | None = None,
    sem_data: bool = False,
    limite: int = 10,
) -> dict:
    """Busca demandas por texto, prioridade, instalador ou falta de data.

    Devolve no máximo `limite`.
    """
    filtros = [Ticket.excluido_em.is_(None)]
    if instalador and instalador.strip():
        filtros.append(Ticket.installer.ilike(instalador.strip()))
    if sem_data:
        filtros.append(Ticket.start_date.is_(None))
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        filtros.append(
            or_(
                Ticket.title.ilike(termo),
                Ticket.assignee.ilike(termo),
                Ticket.category.ilike(termo),
                Ticket.external_id.ilike(termo),
            )
        )
    if prioridade:
        try:
            filtros.append(Ticket.priority == Prioridade(prioridade))
        except ValueError:
            pass  # prioridade inválida: ignora o filtro

    try:
        teto = max(1, min(int(limite), LIMITE_BUSCA))
    except (TypeError, ValueError):
        teto = 10

    nomes = {c.id: c.name for c in sessao.scalars(select(ColunaKanban))}
    total = sessao.scalar(select(func.count()).select_from(Ticket).where(*filtros)) or 0
    tickets = sessao.scalars(
        select(Ticket).where(*filtros).order_by(Ticket.position, Ticket.id).limit(teto)
    ).all()
    # O total vem junto: sem ele, "quantas obras sem data?" virava "10" — o
    # tamanho da página, não a resposta.
    demandas = [
        {
            "id": t.id,
            "titulo": t.title,
            "prioridade": t.priority.value,
            "responsavel": t.assignee,
            "categoria": t.category,
            "coluna": nomes.get(t.status_id),
            "prazo": t.due_date.isoformat() if t.due_date else None,
            "numero": t.external_id,
            "instalador": t.installer,
            "instalacao_inicio": t.start_date.isoformat() if t.start_date else None,
            "instalacao_fim": t.end_date.isoformat() if t.end_date else None,
        }
        for t in tickets
    ]
    return {"total_encontradas": total, "mostrando": len(demandas), "demandas": demandas}


# Ligação nome -> função. Só leitura.
FERRAMENTAS: dict[str, Callable[..., object]] = {
    "resumo_demandas": resumo_demandas,
    "listar_colunas": listar_colunas,
    "buscar_demandas": buscar_demandas,
    "panorama_operacao": panorama_operacao,
    "agenda_da_semana": agenda_da_semana,
}

# Descrição das ferramentas para o modelo (function-calling).
DECLARACOES: list[dict] = [
    {
        "name": "resumo_demandas",
        "description": (
            "Resumo numérico de todas as demandas: total, contagem por prioridade, "
            "por coluna do quadro, por responsável e por dia de criação."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "listar_colunas",
        "description": "Lista as colunas do quadro com a contagem de demandas em cada.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "panorama_operacao",
        "description": (
            "Panorama da operação hoje: alertas (prazo vencido, crítica sem "
            "instalador, obras sem data de instalação), demandas em aberto, "
            "críticas, instalações na semana, prazo vencido e cobertura da agenda "
            "(%) e as empresas de elevador com mais demandas. Traz 'frases' prontas "
            "com os números certos. Use para perguntas gerais sobre a situação, "
            "contagens, empresas e alertas."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "agenda_da_semana",
        "description": (
            "Agenda da semana atual: por instalador (ou empresa), quantas obras "
            "cada um tem, em quantos dias, quantos dias úteis disponíveis e quem "
            "está disponível em cada dia. 'Disponível' quer dizer sem obra "
            "registrada — o sistema não sabe de folga ou férias."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "agrupar": {
                    "type": "string",
                    "enum": ["instalador", "empresa"],
                    "description": "Agrupar por instalador (padrão) ou por empresa.",
                },
            },
        },
    },
    {
        "name": "buscar_demandas",
        "description": (
            "Busca demandas por texto (título, empresa, número, categoria/estado), "
            "por prioridade, por instalador ou só as sem data de instalação. "
            "Devolve total_encontradas (a contagem real) e até `limite` demandas, com instalador e período de instalação."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "busca": {
                    "type": "string",
                    "description": "Texto a procurar no título, responsável, número ou categoria.",
                },
                "instalador": {
                    "type": "string",
                    "description": "Nome do instalador, para listar as obras dele.",
                },
                "sem_data": {
                    "type": "boolean",
                    "description": "Só as demandas sem data de instalação.",
                },
                "prioridade": {
                    "type": "string",
                    "enum": ["baixa", "media", "alta", "critica"],
                },
                "limite": {
                    "type": "integer",
                    "description": "Máximo de demandas a devolver (até 50).",
                },
            },
        },
    },
]
