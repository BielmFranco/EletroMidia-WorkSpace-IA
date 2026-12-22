"""Ferramentas de leitura que o modelo pode chamar. Nenhuma altera o banco.

Cada função recebe uma sessão e devolve dados já em JSON. As declarações
(`DECLARACOES`) descrevem as ferramentas para o modelo no formato de
function-calling. `FERRAMENTAS` liga o nome ao código.

Só leitura: é o que garante que, nesta fase, o assistente não muda nada.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Callable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models import ColunaKanban, Prioridade, Ticket
from app.services import (
    agenda_service,
    dashboard_service,
    instalador_service,
    painel_service,
    proposta_service,
)

LIMITE_BUSCA = 50
# Acima disto a lista vai para a tela, não para o texto do modelo.
LISTA_NO_TEXTO = 10


def _cond_estado(estado: str | None) -> list:
    if not estado or not estado.strip():
        return []
    return [Ticket.state == estado.strip().upper()]


def resumo_demandas(sessao: Session, *, estado: str | None = None) -> dict:
    """Resumo numérico: total, por prioridade, por coluna, por responsável, por dia."""
    return dashboard_service.resumo(sessao, estado=estado)


LISTA_CURTA = LISTA_NO_TEXTO


def listar_colunas(sessao: Session, *, estado: str | None = None) -> list[dict]:
    """Colunas do quadro com a contagem — e os títulos, quando a coluna é curta.

    "O que está em Concluído?" caía aqui e o modelo só tinha o número para
    dizer. Coluna de até 10 cards já vem com os títulos; a longa (o Backlog
    com dezenas) fica só na contagem, para não encher a resposta.
    """
    colunas = dashboard_service.resumo(sessao, estado=estado)["por_coluna"]
    nome_da_coluna = {c.id: c.name for c in sessao.scalars(select(ColunaKanban))}
    titulos: dict[str, list[str]] = {}
    for ticket in sessao.scalars(
        select(Ticket)
        .where(Ticket.excluido_em.is_(None), *_cond_estado(estado))
        .order_by(Ticket.position)
    ):
        titulos.setdefault(nome_da_coluna.get(ticket.status_id), []).append(ticket.title)
    saida = []
    for coluna in colunas:
        item = dict(coluna)
        nomes = titulos.get(coluna["coluna"], [])
        if 0 < len(nomes) <= LISTA_CURTA:
            item["obras"] = nomes
        saida.append(item)
    return saida


NUMEROS_PANORAMA = (
    "hoje", "total", "abertas", "concluidas", "criticas_abertas", "criadas_7d",
    "concluidas_30d", "instalacoes_semana", "com_data", "sem_data", "prazo_vencido",
)


def panorama_operacao(sessao: Session, *, estado: str | None = None) -> dict:
    """O mesmo panorama do alto da tela do Consultor: alertas e indicadores.

    Os números saem da mesma função que a tela usa
    (painel_service.visao): o consultor e a tela não podem divergir. As
    `frases` dizem o mesmo em português pronto — na bancada, o modelo local
    pequeno confundia "total" com "em aberto" lendo só as chaves; com a frase
    montada aqui, ele repete o número certo.
    """
    v = painel_service.visao(sessao, estado=estado)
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


def contexto_operacional(
    sessao: Session,
    *,
    estado: str | None = None,
    hoje: date | None = None,
    max_obras: int = 8,
    max_chars: int = 2200,
) -> dict:
    """Resumo compartilhado de Kanban + Agenda para Consultor e Diário.

    Reusa `painel_service.visao`, `painel_service.dia`, `panorama_operacao`,
    `agenda_da_semana` e `buscar_demandas` — nenhuma regra de negócio é
    duplicada. Devolve dados estruturados (para o card Painel Geral) e um
    bloco compacto em texto (truncado em `max_chars`) para o prompt da IA.
    """
    visao = painel_service.visao(sessao, hoje=hoje, estado=estado)
    dia = painel_service.dia(sessao, hoje, estado=estado)
    pan = panorama_operacao(sessao, estado=estado)
    semana = agenda_da_semana(sessao, estado=estado)
    criticas = buscar_demandas(
        sessao, prioridade="critica", limite=max_obras, estado=estado
    )
    abertas_criticas = [
        d for d in criticas.get("demandas", []) if d.get("coluna") != "Concluído"
    ][:max_obras]

    linhas = [
        f"CONTEXTO ATUAL DO QUADRO E AGENDA ({f'Praça {estado}' if estado else 'Todas as praças'}):",
        *pan["frases"],
    ]
    if dia["instalacoes"]:
        lista_hoje = "; ".join(
            f"{i['title']} ({i['installer'] or 'sem instalador'})"
            for i in dia["instalacoes"][:max_obras]
        )
        linhas.append(f"Instalações de hoje ({dia['data']}): {lista_hoje}.")
    if semana.get("linhas"):
        resumo_inst = "; ".join(
            f"{l['nome']}: {l['obras_na_semana']} obra(s)"
            + (f" ({l['dias_disponiveis']} dia(s) livre(s))" if l.get("dias_disponiveis") is not None else "")
            for l in semana["linhas"][:max_obras]
        )
        linhas.append(f"Agenda da semana ({semana['de']} a {semana['ate']}): {resumo_inst}.")
    if abertas_criticas:
        lista_crit = "; ".join(
            f"{d['titulo']} [{d['coluna'] or '?'}, inst: {d['instalador'] or 'sem instalador'}"
            + (f", prazo {d['prazo']}" if d.get("prazo") else "")
            + "]"
            for d in abertas_criticas
        )
        linhas.append(f"Obras críticas em aberto: {lista_crit}.")

    texto = "\n".join(linhas)
    if len(texto) > max_chars:
        texto = texto[: max_chars - 1].rstrip() + "…"

    return {
        "estado": visao.get("estado"),
        "panorama": visao,
        "hoje": dia,
        "agenda_semana": semana,
        "criticas_abertas": abertas_criticas,
        "texto_prompt": texto,
    }


_DATA_ISO = re.compile(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$")
_DATA_BR = re.compile(r"^\s*(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\s*$")


def interpretar_data(texto: object, hoje: date) -> date | None:
    """Lê a data que o modelo mandou: 2026-12-16, 16/12/2026 ou só 16/12.

    Sem ano, vale a próxima ocorrência: em dezembro, "05/01" é janeiro que vem.
    Um dia que passou há pouco (até seis meses) fica neste ano, para "como foi
    a semana de 10/11?" não pular para o ano seguinte. O ano sai daqui, não do
    modelo — o modelo pequeno não sabe em que ano está.
    """
    if not isinstance(texto, str) or not texto.strip():
        return None
    try:
        if achado := _DATA_ISO.match(texto):
            ano, mes, dia = (int(g) for g in achado.groups())
            return date(ano, mes, dia)
        if achado := _DATA_BR.match(texto):
            dia, mes, ano_txt = achado.groups()
            if ano_txt:
                ano = int(ano_txt)
                return date(ano + 2000 if ano < 100 else ano, int(mes), int(dia))
            candidata = date(hoje.year, int(mes), int(dia))
            if (hoje - candidata).days > 183:
                candidata = date(hoje.year + 1, int(mes), int(dia))
            return candidata
    except ValueError:
        return None  # 31/02 e afins
    return None


MAX_DIAS_PERIODO = 31
_TRECHOS_DATA = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?")


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower().strip()


def _obras_por_dia(
    sessao: Session, inicio: date, fim: date, *, estado: str | None = None
) -> list[dict]:
    """Cada dia do período com as obras marcadas, já em frase.

    Direto do banco e não da grade semanal: "de 10/12 a 16/12" atravessa duas
    semanas, e o modelo, vendo só a primeira, dizia "sem obra" para os dias
    que não tinha visto.
    """
    obras = list(
        sessao.scalars(
            select(Ticket)
            .where(
                Ticket.excluido_em.is_(None),
                Ticket.start_date.is_not(None),
                Ticket.start_date <= fim,
                func.coalesce(Ticket.end_date, Ticket.start_date) >= inicio,
                *_cond_estado(estado),
            )
            .order_by(Ticket.start_date, Ticket.title)
        )
    )
    dias = []
    dia = inicio
    while dia <= fim:
        do_dia = [
            f"{o.title} ({o.installer or 'sem instalador'})"
            for o in obras
            if o.start_date <= dia <= (o.end_date or o.start_date)
        ]
        rotulo = f"{dia:%d/%m/%Y} ({_SEMANA[dia.weekday()]})"
        dias.append(
            {
                "data": dia.isoformat(),
                "total_obras": len(do_dia),
                "obras": do_dia,
                "frase": (
                    f"{rotulo}: {len(do_dia)} obra(s): {'; '.join(do_dia)}."
                    if do_dia
                    else f"{rotulo}: nenhuma obra registrada."
                ),
            }
        )
        dia += timedelta(days=1)
    return dias


_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def agenda_da_semana(
    sessao: Session,
    *,
    agrupar: str = "instalador",
    data: str | None = None,
    ate: str | None = None,
    estado: str | None = None,
) -> dict:
    """A semana por instalador (ou empresa): carga e dias disponíveis.

    Sem `data`, a semana atual; com ela, a semana que contém aquele dia — e o
    dia pedido vem destacado em `dia_pedido`, para "tem obra dia 16/12?" ter a
    resposta pronta em vez de o modelo procurar na grade. Com `data` e `ate`,
    `periodo` traz cada dia do intervalo (até 31), mesmo cruzando semanas.

    Enxuta de propósito — só o que responde "quem está ocupado, quem está
    livre e em que dia". As obras de cada dia vão pelo título, sem os campos
    todos: cada campo a mais é dado a mais saindo da máquina.
    """
    if agrupar not in ("instalador", "empresa"):
        agrupar = "instalador"
    hoje = date.today()
    # "10/12 e 12/12" numa chamada só: cada dia citado vem com a sua frase.
    trechos = _TRECHOS_DATA.findall(data) if isinstance(data, str) else []
    if len(trechos) > 1 and not ate:
        dias_citados = [interpretar_data(t, hoje) for t in trechos[:MAX_DIAS_PERIODO]]
        if None in dias_citados:
            return {"erro": f"Data não reconhecida em {data!r}. Use 16/12 ou 2026-12-16."}
        data = trechos[0]
    else:
        dias_citados = []
    pedido = interpretar_data(data, hoje)
    if data and pedido is None:
        return {"erro": f"Data não reconhecida: {data!r}. Use 16/12 ou 2026-12-16."}
    final = interpretar_data(ate, pedido or hoje)
    if ate and final is None:
        return {"erro": f"Data não reconhecida: {ate!r}. Use 16/12 ou 2026-12-16."}
    extra: dict = {}
    if pedido and final and final != pedido:
        inicio, fim = sorted((pedido, final))
        if (fim - inicio).days >= MAX_DIAS_PERIODO:
            return {"erro": f"Período longo demais: até {MAX_DIAS_PERIODO} dias por consulta."}
        dias = _obras_por_dia(sessao, inicio, fim, estado=estado)
        extra["periodo"] = {
            "de": inicio.isoformat(),
            "ate": fim.isoformat(),
            "total_obras": len({o for d in dias for o in d["obras"]}),
            "frases": [d["frase"] for d in dias],
        }
    elif dias_citados:
        extra["dias_pedidos"] = [
            _obras_por_dia(sessao, d, d, estado=estado)[0]["frase"] for d in dias_citados
        ]
    elif pedido:
        extra["dia_pedido"] = _obras_por_dia(sessao, pedido, pedido, estado=estado)[0]
    if "periodo" in extra or "dias_pedidos" in extra:
        # A resposta já está nas frases. A grade da semana junto dobrava o
        # texto que o modelo local lê (≈60 s por pergunta) e o fazia misturar
        # os dias da grade com os do período.
        return extra
    dados = agenda_service.semana(sessao, agrupar=agrupar, de=pedido, estado=estado)
    return {
        **extra,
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
    coluna: str | None = None,
    limite: int = 10,
    estado: str | None = None,
) -> dict:
    """Busca demandas por texto, prioridade, instalador, coluna ou falta de data.

    Devolve no máximo `limite`.
    """
    filtros = [Ticket.excluido_em.is_(None), *_cond_estado(estado)]
    nome_coluna = None
    if coluna and coluna.strip():
        # "concluido" tem que achar "Concluído": compara sem acento e sem caixa.
        alvo = _sem_acento(coluna)
        ids = [
            c.id
            for c in sessao.scalars(select(ColunaKanban))
            if alvo in _sem_acento(c.name) or _sem_acento(c.name) in alvo
        ]
        if not ids:
            nomes_colunas = ", ".join(c.name for c in sessao.scalars(select(ColunaKanban)))
            return {"erro": f"Não há coluna '{coluna}'. Colunas: {nomes_colunas}."}
        filtros.append(Ticket.status_id.in_(ids))
        if len(ids) == 1:
            nome_coluna = sessao.get(ColunaKanban, ids[0]).name
    if instalador and instalador.strip():
        filtros.append(Ticket.installer.in_(instalador_service.variantes(sessao, instalador.strip())))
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

    if coluna and coluna.strip():
        # "O que está em Concluído?" quer a coluna inteira, não uma página: o
        # modelo pequeno quase nunca pede mais que o padrão sozinho.
        teto = LIMITE_BUSCA
    else:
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
    if len(demandas) > LISTA_NO_TEXTO:
        # Lista longa vai para a tela direto do banco, não pelo texto do
        # modelo: escrever 30 linhas no processador leva minutos (o 4B estourou
        # 4 min numa lista de 54) e é onde ele pula ou inventa item. O modelo
        # recebe só o essencial de cada uma e diz o total.
        compactas = [
            {k: d[k] for k in ("id", "titulo", "numero", "coluna", "responsavel", "instalador", "instalacao_inicio")}
            for d in demandas
        ]
        resto = f" (mostrando as {len(demandas)} primeiras)" if len(demandas) < total else ""
        return {
            "total_encontradas": total,
            "mostrando": len(demandas),
            "lista_na_tela": True,
            "frase": (
                f"{total} demanda(s) encontrada(s){resto}. A lista aparece logo "
                "abaixo da resposta, direto do banco."
            ),
            "demandas": compactas,
        }
    # Cada título leva a coluna onde está: "existe X em Y?" se responde lendo a
    # frase, mesmo quando o modelo esquece de filtrar pela coluna.
    titulos = "; ".join(f"{d['titulo']} (em {d['coluna']})" for d in demandas)
    frase = (
        f"{total} demanda(s) encontrada(s)"
        + (f" na coluna {nome_coluna}" if nome_coluna else "")
        + (f", mostrando {len(demandas)}" if len(demandas) < total else "")
        + (f": {titulos}." if demandas else ".")
    )
    retorno = {
        "total_encontradas": total,
        "mostrando": len(demandas),
        "frase": frase,
        "demandas": demandas,
    }
    if (busca or "").strip():
        diario = buscar_diario(sessao, busca=busca, limite=5, estado=estado)
        if diario["entradas"]:
            resumo_notas = "; ".join(
                f"{n['titulo'] or 'Nota'}: {n['conteudo']}"
                for n in diario["entradas"][:3]
            )
            retorno["notas_diario"] = diario["entradas"]
            retorno["frase"] += (
                f" No Diário ({diario['total_encontradas']}): {resumo_notas}."
            )
    return retorno


def preparar_mover_card(
    sessao: Session, *, card: str = "", coluna: str = "", estado: str | None = None
) -> dict:
    """Prepara (não executa) a mudança de coluna de um card.

    Grava uma proposta pendente; o card só anda quando o usuário clica em
    Aprovar na tela, e o backend confere tudo de novo nessa hora.
    """
    return proposta_service.preparar_mover(
        sessao, card=card, coluna=coluna, estado=estado
    )


def _trecho_relevante(texto: str, termo_norm: str, *, limite: int = 500) -> str:
    """Recorta texto longo ao redor do termo buscado para não perder o trecho certo."""
    limpo = (texto or "").strip()
    if len(limpo) <= limite:
        return limpo
    if termo_norm:
        # Mapeia posição no texto normalizado (sem acento, minúsculo) para o original.
        base = "".join(
            c
            for c in unicodedata.normalize("NFKD", limpo)
            if not unicodedata.combining(c)
        ).lower()
        pos = base.find(termo_norm)
        if pos >= 0:
            inicio = max(0, pos - 120)
            fim = min(len(limpo), inicio + limite)
            trecho = limpo[inicio:fim].strip()
            if inicio > 0:
                trecho = "…" + trecho
            if fim < len(limpo):
                trecho = trecho + "…"
            return trecho
    return limpo[: limite - 1].rstrip() + "…"


_RUIDO_DIARIO = {
    "seg", "ter", "qua", "qui", "sex", "sab", "dom",
    "dia", "diario", "anotacao", "anotacoes", "nota", "notas",
    "pauta", "reuniao", "lembrete", "lembretes", "sobre", "com",
    "para", "que", "tem", "nessa", "nesse", "nesta", "neste",
    "dos", "das", "uma", "uns", "umas", "pelo", "pela",
}


def _tokens_busca_diario(termo_norm: str) -> list[str]:
    brutos = re.findall(r"[a-z0-9]{2,}", termo_norm)
    bons = [t for t in brutos if len(t) >= 3 and t not in _RUIDO_DIARIO and not t.isdigit()]
    return bons or [t for t in brutos if t not in _RUIDO_DIARIO]


def _conteudo_completo_diario(e) -> tuple[str, dict | None]:
    """Combina `detalhes_json` (pauta: tópicos/decisões/pendências) e `conteudo`."""
    import json

    detalhes = None
    partes: list[str] = []
    if e.detalhes_json:
        try:
            bruto = json.loads(e.detalhes_json)
            if isinstance(bruto, dict):
                detalhes = {k: v for k, v in bruto.items() if v}
                for chave, rotulo in (
                    ("topicos", "Tópicos"),
                    ("decisoes", "Decisões"),
                    ("pendencias", "Pendências"),
                ):
                    if detalhes.get(chave):
                        partes.append(f"{rotulo}: {str(detalhes[chave]).strip()}")
        except ValueError:
            detalhes = None
    if (e.conteudo or "").strip():
        partes.append(e.conteudo.strip())
    return "\n".join(partes), (detalhes or None)


def buscar_diario(
    sessao: Session,
    *,
    busca: str = "",
    caderno: str = "",
    dias: int = 30,
    limite: int = 15,
    estado: str | None = None,
) -> dict:
    """Consulta entradas do Diário (anotações, pautas, lembretes e painel geral)."""
    from app.database.models import EntradaDiario

    limite = max(1, min(int(limite or 15), 30))
    dias_n = max(1, min(int(dias or 30), 365))
    corte = date.today() - timedelta(days=dias_n)

    conds = []
    uf = (estado or "").strip().upper() or None
    if uf:
        conds.append((EntradaDiario.state == uf) | EntradaDiario.state.is_(None))
    if (caderno or "").strip():
        cad = proposta_service._resolver_caderno(caderno)
        conds.append(EntradaDiario.caderno == cad)

    todas = list(
        sessao.scalars(
            select(EntradaDiario)
            .where(*conds)
            .order_by(EntradaDiario.created_at.desc(), EntradaDiario.id.desc())
        )
    )

    termo = proposta_service._normal(busca) if (busca or "").strip() else ""
    id_match = re.search(r"#(\d+)", busca or "")
    id_pedido = int(id_match.group(1)) if id_match else (int(busca.strip()) if (busca or "").strip().isdigit() else None)

    def _bloco_entrada(e) -> str:
        data_txt = ""
        if e.data_referencia:
            data_txt = (
                f"{e.data_referencia.day:02d}/{e.data_referencia.month:02d} "
                f"{e.data_referencia.day:02d}/{e.data_referencia.month:02d}/{e.data_referencia.year}"
            )
        texto_full, _ = _conteudo_completo_diario(e)
        return proposta_service._normal(
            f"#{e.id} {data_txt} {e.state or ''} {e.titulo or ''} {texto_full}"
        )

    filtradas = []
    termo_recorte = termo
    if id_pedido is not None:
        filtradas = [e for e in todas if e.id == id_pedido]
    if not filtradas and not termo:
        for e in todas:
            if e.data_referencia and e.data_referencia < corte:
                continue
            filtradas.append(e)
    elif not filtradas and termo:
        blocos = [(e, _bloco_entrada(e)) for e in todas]
        # 1ª tentativa: substring exata normalizada.
        filtradas = [e for e, bloco in blocos if termo in bloco]
        # 2ª tentativa: tokens relevantes (ex.: usuário colou "seg 21/12 PE Demanda Atlas - PE").
        if not filtradas:
            tokens = _tokens_busca_diario(termo)
            if tokens:
                pontuadas = []
                for e, bloco in blocos:
                    acertos = sum(1 for tok in tokens if tok in bloco)
                    if acertos > 0:
                        pontuadas.append((acertos, e))
                if pontuadas:
                    melhor = max(p[0] for p in pontuadas)
                    filtradas = [e for acertos, e in pontuadas if acertos == melhor]
                    termo_recorte = tokens[0]

    # Quando 1 única entrada casa (ex.: usuário pediu para ler uma nota específica),
    # devolve até 2.500 caracteres para o modelo ler a anotação inteira sem cortar.
    limite_texto = 2500 if len(filtradas) == 1 else 500
    itens = []
    for e in filtradas[:limite]:
        texto_full, detalhes = _conteudo_completo_diario(e)
        texto = _trecho_relevante(texto_full, termo_recorte, limite=limite_texto)
        item = {
            "id": e.id,
            "caderno": e.caderno.value,
            "data": e.data_referencia.isoformat() if e.data_referencia else None,
            "titulo": e.titulo,
            "conteudo": texto,
            "prioritario": bool(e.prioritario),
            "concluido": bool(e.concluido),
            "estado": e.state,
        }
        if detalhes:
            item["detalhes"] = detalhes
        itens.append(item)

    nomes = ", ".join(
        f"#{i['id']} {i['titulo'] or i['conteudo'][:40]}" for i in itens[:6]
    )
    frase = (
        f"Encontrada(s) {len(filtradas)} entrada(s) no Diário"
        + (f": {nomes}." if itens else ". Nenhuma entrada encontrada — não invente registros.")
    )
    return {
        "total_encontradas": len(filtradas),
        "mostrando": len(itens),
        "frase": frase,
        "entradas": itens,
    }


def preparar_criar_diario(
    sessao: Session,
    *,
    caderno: str = "anotacoes",
    conteudo: str = "",
    titulo: str = "",
    data_referencia: str = "",
    prioritario: bool = False,
    estado: str | None = None,
) -> dict:
    """Prepara (não executa) a criação de uma entrada no Diário."""
    return proposta_service.preparar_criar_diario(
        sessao,
        caderno=caderno,
        conteudo=conteudo,
        titulo=titulo or None,
        data_referencia=data_referencia or None,
        prioritario=prioritario,
        estado=estado,
    )


def preparar_editar_diario(
    sessao: Session,
    *,
    entrada: str = "",
    titulo: str | None = None,
    conteudo: str | None = None,
    data_referencia: str | None = None,
    prioritario: bool | None = None,
    concluido: bool | None = None,
    estado: str | None = None,
) -> dict:
    """Prepara (não executa) a edição de uma entrada existente no Diário."""
    return proposta_service.preparar_editar_diario(
        sessao,
        entrada=entrada,
        titulo=titulo,
        conteudo=conteudo,
        data_referencia=data_referencia,
        prioritario=prioritario,
        concluido=concluido,
        estado=estado,
    )


def preparar_excluir_diario(
    sessao: Session, *, entrada: str = "", estado: str | None = None
) -> dict:
    """Prepara (não executa) a exclusão de uma entrada do Diário."""
    return proposta_service.preparar_excluir_diario(
        sessao, entrada=entrada, estado=estado
    )


# Ligação nome -> função. Leitura + propostas com aprovação humana obrigatória.
FERRAMENTAS: dict[str, Callable[..., object]] = {
    "resumo_demandas": resumo_demandas,
    "listar_colunas": listar_colunas,
    "buscar_demandas": buscar_demandas,
    "panorama_operacao": panorama_operacao,
    "agenda_da_semana": agenda_da_semana,
    "buscar_diario": buscar_diario,
    "preparar_mover_card": preparar_mover_card,
    "preparar_criar_diario": preparar_criar_diario,
    "preparar_editar_diario": preparar_editar_diario,
    "preparar_excluir_diario": preparar_excluir_diario,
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
        "description": (
            "Lista as colunas do quadro com a contagem de demandas em cada; "
            "coluna com até 10 cards traz também 'obras' (os títulos). Se "
            "perguntarem o que está numa coluna, LISTE esses títulos. Coluna "
            "grande vem sem títulos: aí use buscar_demandas com 'coluna'."
        ),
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
            "Agenda de uma semana: por instalador (ou empresa), quantas obras "
            "cada um tem, em quantos dias, quantos dias úteis disponíveis e quem "
            "está disponível em cada dia. 'Disponível' quer dizer sem obra "
            "registrada — o sistema não sabe de folga ou férias. Para 'esta "
            "semana' ou 'hoje', NÃO passe 'data'. Só passe 'data' quando o "
            "usuário escrever um dia (ex.: 'dia 3/2'), copiando o que ele "
            "escreveu; aí use 'dia_pedido' (ou 'dias_pedidos', se citou vários dias) na resposta. Para um período (do dia "
            "X ao dia Y), passe 'data' e 'ate' e responda com 'periodo.frases', "
            "um dia por linha, sem inventar dia que não veio."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "data": {
                    "type": "string",
                    "description": "Só se o usuário citou um dia: o dia como ele escreveu, em dd/mm. Vários dias: todos aqui, separados por vírgula (ex.: '10/12, 12/12').",
                },
                "ate": {
                    "type": "string",
                    "description": "Último dia, quando o usuário pedir um período (de 'data' até 'ate'), em dd/mm.",
                },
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
            "por prioridade, por instalador, por coluna do quadro (ex.: Concluído) "
            "ou só as sem data de instalação. Devolve total_encontradas (a "
            "contagem real), 'frase' com os títulos e até `limite` demandas, com "
            "instalador e período de instalação."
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
                "coluna": {
                    "type": "string",
                    "description": "Nome da coluna do quadro, para listar as obras dela (ex.: Concluído, Backlog).",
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
    {
        "name": "preparar_mover_card",
        "description": (
            "Prepara a mudança de um card para outra coluna do quadro. NÃO move: "
            "cria uma proposta que o usuário aprova com um clique na tela. Use "
            "quando pedirem para mover/passar/levar um card. Depois, repita a "
            "'frase' devolvida; nunca diga que o card já foi movido."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card": {
                    "type": "string",
                    "description": "Título ou número do card, como o usuário escreveu.",
                },
                "coluna": {
                    "type": "string",
                    "description": "Nome da coluna de destino.",
                },
            },
            "required": ["card", "coluna"],
        },
    },
    {
        "name": "buscar_diario",
        "description": (
            "Consulta entradas do Diário operacional (Anotações do dia, Pauta de "
            "reunião, Importante / Lembretes e Painel Geral) por texto, caderno ou "
            "período. Use quando o usuário perguntar sobre anotações, notas, pautas "
            "ou lembretes registrados no Diário."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "busca": {
                    "type": "string",
                    "description": "Texto a procurar no título ou conteúdo das entradas do Diário.",
                },
                "caderno": {
                    "type": "string",
                    "enum": ["anotacoes", "pauta", "lembretes", "painel_geral"],
                    "description": "Filtrar por caderno específico do Diário.",
                },
                "dias": {
                    "type": "integer",
                    "description": "Janela em dias (padrão 30).",
                },
                "limite": {
                    "type": "integer",
                    "description": "Máximo de entradas a devolver (até 30).",
                },
            },
        },
    },
    {
        "name": "preparar_criar_diario",
        "description": (
            "Prepara uma nova entrada no Diário (anotação do dia, pauta de reunião "
            "ou lembrete). NÃO grava sozinha: cria uma proposta para o usuário "
            "aprovar com um clique. Repita a 'frase' devolvida."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caderno": {
                    "type": "string",
                    "enum": ["anotacoes", "pauta", "lembretes"],
                    "description": "Caderno destino no Diário.",
                },
                "titulo": {
                    "type": "string",
                    "description": "Título opcional da anotação ou assunto da pauta.",
                },
                "conteudo": {
                    "type": "string",
                    "description": "Texto completo da anotação ou lembrete.",
                },
                "data_referencia": {
                    "type": "string",
                    "description": "Data opcional (dd/mm/aaaa ou aaaa-mm-dd).",
                },
                "prioritario": {
                    "type": "boolean",
                    "description": "Marcar lembrete como prioritário.",
                },
            },
            "required": ["conteudo"],
        },
    },
    {
        "name": "preparar_editar_diario",
        "description": (
            "Prepara edição de uma entrada existente do Diário (alterar título, "
            "conteúdo, data ou marcar lembrete como concluído). NÃO altera sozinha: "
            "cria proposta para aprovação do usuário."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "entrada": {
                    "type": "string",
                    "description": "ID ou título/trecho da entrada existente no Diário.",
                },
                "titulo": {"type": "string"},
                "conteudo": {"type": "string"},
                "data_referencia": {"type": "string"},
                "prioritario": {"type": "boolean"},
                "concluido": {"type": "boolean"},
            },
            "required": ["entrada"],
        },
    },
    {
        "name": "preparar_excluir_diario",
        "description": (
            "Prepara exclusão de uma entrada do Diário. NÃO exclui sozinha: cria "
            "proposta para o usuário aprovar."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "entrada": {
                    "type": "string",
                    "description": "ID ou título/trecho da entrada a excluir.",
                },
            },
            "required": ["entrada"],
        },
    },
]
