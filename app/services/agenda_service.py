"""Agenda das obras: quem está em campo, em que dia, por qual empresa.

O que este módulo responde: **em quais dias do período existe obra registrada**
para cada instalador e cada empresa. O que ele não responde, e nenhuma tela
deve sugerir: se a pessoa está livre. O sistema não conhece férias, atestado,
folga, feriado, deslocamento entre obras nem serviço combinado fora da
planilha. Um dia sem obra cadastrada pode ser um dia cheio na vida real — por
isso o vazio se chama "sem obra registrada", e nunca "livre".

Uma obra ocupa **todos** os dias entre `start_date` e `end_date`. Agrupar pela
data de início mostraria o instalador parado em dias nos quais ele está dentro
da obra, e esse erro passa despercebido porque a resposta parece plausível.

A agenda não tem hora. A planilha traz dia, não horário, e desenhar uma grade
de horários daria a impressão de um dado que não existe.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import DadosInvalidos
from app.importacao.normalizacao import sem_acento
from app.database.models import Ticket
from app.services import instalador_service

# Teto do período consultado. Um ano inteiro renderia centenas de dias na tela
# sem que ninguém planeje tão longe; o limite evita payload e DOM enormes.
MAX_DIAS = 180

# Período padrão quando a tela não manda nada.
JANELA_PADRAO = 30

# Dia em que a agenda da semana seguinte é enviada. Serve só para a tela
# marcar o dia; o sistema não envia nada sozinho.
DIA_DE_ENVIO = 3  # quinta-feira (segunda = 0)

ROTULO_SEM_INSTALADOR = "Sem instalador"
ROTULO_SEM_EMPRESA = "Sem empresa"


def _uf_limpa(estado: str | None) -> str | None:
    if not estado or not estado.strip():
        return None
    return estado.strip().upper()


def _vivos():
    return Ticket.excluido_em.is_(None)


def _condicoes_estado(estado: str | None) -> list:
    uf = _uf_limpa(estado)
    return [Ticket.state == uf] if uf else []


# --- Tipo de serviço --------------------------------------------------------
# Palavras que a operação trata como o mesmo serviço. "Modernização" e "LIFT"
# são a mesma coisa na rua, e a agenda que sai daqui tem de dizer isso com uma
# palavra só — senão cada relatório sai com um nome diferente para o mesmo
# trabalho. A tabela é de pares: acrescentar um serviço novo é acrescentar uma
# linha, não mexer no código.

EQUIVALENCIAS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("modernizacao", "moderniza", "lift"), "MODERNIZAÇÃO/LIFT"),
)


def _casa(texto: str, palavra: str) -> bool:
    """Palavra inteira dentro do texto, sem acento e sem caixa.

    Inteira de propósito: "lift" solto não pode casar com "liftado" nem com um
    nome próprio que por acaso contenha as letras.
    """
    return re.search(rf"\b{re.escape(palavra)}\b", texto) is not None


def tipo_servico(ticket: Ticket) -> str | None:
    """Como a agenda nomeia o serviço da obra.

    Procura em categoria e título. Casando com um par de equivalência, devolve
    o rótulo único do par; fora disso devolve a categoria como ela veio, e None
    quando a obra não tem categoria — inventar um tipo seria pior que não ter.
    """
    texto = sem_acento(f"{ticket.category or ''} {ticket.title or ''}")
    for palavras, rotulo in EQUIVALENCIAS:
        if any(_casa(texto, palavra) for palavra in palavras):
            return rotulo
    return ticket.category or None


# --- Listas que alimentam a tela -------------------------------------------


def _distintos(sessao: Session, coluna, *, estado: str | None = None) -> list[dict]:
    consulta = (
        select(coluna, func.count())
        .where(_vivos(), coluna.is_not(None), coluna != "", *_condicoes_estado(estado))
        .group_by(coluna)
        .order_by(func.count().desc(), coluna)
    )
    return [{"nome": nome, "obras": total} for nome, total in sessao.execute(consulta)]


def instaladores(sessao: Session, *, estado: str | None = None) -> list[dict]:
    """Instaladores cadastrados e os que aparecem em obra, com quantas obras cada um tem.

    O cadastro entra mesmo sem obra nenhuma: a operação escolhe o instalador
    antes de existir obra marcada para ele, e o select vazio não deixaria.
    """
    cadastro = instalador_service.nomes(sessao)
    contagem: dict[str, int] = {}
    for item in _distintos(sessao, Ticket.installer, estado=estado):
        nome = instalador_service.canonico(item["nome"], cadastro)
        contagem[nome] = contagem.get(nome, 0) + item["obras"]
    lista = [
        {"nome": nome, "obras": contagem.pop(nome, 0)}
        for nome in instalador_service.nomes(sessao)
    ]
    lista += [{"nome": nome, "obras": total} for nome, total in contagem.items()]
    return lista


def empresas(sessao: Session, *, estado: str | None = None) -> list[dict]:
    """Empresas responsáveis que aparecem em alguma obra."""
    return _distintos(sessao, Ticket.assignee, estado=estado)


def _periodo(de: date | None, ate: date | None) -> tuple[date, date]:
    """Resolve o período pedido, com padrão e teto."""
    if de is None:
        de = date.today()
    if ate is None:
        ate = de + timedelta(days=JANELA_PADRAO - 1)
    if ate < de:
        raise DadosInvalidos("A data final não pode ser anterior à inicial.")
    if (ate - de).days + 1 > MAX_DIAS:
        raise DadosInvalidos(f"O período não pode passar de {MAX_DIAS} dias.")
    return de, ate


def _obra_json(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "title": ticket.title,
        "tipo": tipo_servico(ticket),
        "tower": ticket.tower,
        "address": ticket.address,
        "assignee": ticket.assignee,
        "installer": ticket.installer,
        "state": ticket.state,
        "category": ticket.category,
        "priority": ticket.priority.value,
        "coluna": ticket.status.name if ticket.status else None,
        "external_id": ticket.external_id,
        "start_date": ticket.start_date.isoformat() if ticket.start_date else None,
        "end_date": ticket.end_date.isoformat() if ticket.end_date else None,
    }


def agenda(
    sessao: Session,
    *,
    instalador: str,
    de: date | None = None,
    ate: date | None = None,
    estado: str | None = None,
) -> dict:
    """Dia a dia de um instalador no período, com as obras de cada dia."""
    instalador = instalador.strip()
    if not instalador:
        raise DadosInvalidos("Escolha um instalador.")
    de, ate = _periodo(de, ate)
    cond_uf = _condicoes_estado(estado)

    # Interseção, não "começa dentro": uma obra de 16/11 a 27/11 tem que
    # aparecer numa consulta do dia 20, e `start_date BETWEEN de AND ate` a
    # deixaria de fora.
    consulta = select(Ticket).where(
        _vivos(),
        Ticket.installer.in_(instalador_service.variantes(sessao, instalador)),
        Ticket.start_date.is_not(None),
        Ticket.end_date.is_not(None),
        Ticket.start_date <= ate,
        Ticket.end_date >= de,
        *cond_uf,
    )
    obras = list(sessao.scalars(consulta))

    dias = []
    atual = de
    while atual <= ate:
        do_dia = [o for o in obras if o.start_date <= atual <= o.end_date]
        dias.append(
            {
                "data": atual.isoformat(),
                "fim_de_semana": atual.weekday() >= 5,
                "obras": [_obra_json(o) for o in do_dia],
            }
        )
        atual += timedelta(days=1)

    # Obras do instalador que não entram em dia nenhum. Sem esse número a
    # agenda parece mais vazia do que é.
    sem_data = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            _vivos(),
            Ticket.installer.in_(instalador_service.variantes(sessao, instalador)),
            Ticket.start_date.is_(None),
            *cond_uf,
        )
    )

    return {
        "instalador": instalador,
        "de": de.isoformat(),
        "ate": ate.isoformat(),
        "dias": dias,
        "obras_no_periodo": len(obras),
        "dias_com_obra": sum(1 for d in dias if d["obras"]),
        "sem_data": int(sem_data or 0),
    }


# --- A semana inteira, de uma vez -------------------------------------------
# A tela antiga obrigava a escolher um instalador, uma data inicial e uma final
# para enxergar uma linha de cada vez. Quem monta a agenda precisa do contrário:
# a semana toda na frente, todo mundo junto, e o filtro só quando quiser
# recortar. O que segue monta essa grade de uma consulta só.

AGRUPAMENTOS = {"instalador": Ticket.installer, "empresa": Ticket.assignee}


def inicio_da_semana(dia: date) -> date:
    """Segunda-feira da semana que contém o dia."""
    return dia - timedelta(days=dia.weekday())


def semana(
    sessao: Session,
    *,
    de: date | None = None,
    dias: int = 7,
    agrupar: str = "instalador",
    instalador: str | None = None,
    empresa: str | None = None,
    estado: str | None = None,
) -> dict:
    """A grade da semana: uma linha por instalador (ou empresa), dia a dia.

    `de` é encostado na segunda-feira da semana pedida, porque a agenda da
    operação é semanal e uma grade começando numa quarta confunde a leitura.
    """
    if agrupar not in AGRUPAMENTOS:
        raise DadosInvalidos("Agrupe por instalador ou por empresa.")
    if dias < 1 or dias > MAX_DIAS:
        raise DadosInvalidos(f"A grade vai de 1 a {MAX_DIAS} dias.")

    comeco = inicio_da_semana(de or date.today())
    fim = comeco + timedelta(days=dias - 1)
    uf = _uf_limpa(estado)

    filtros = [
        _vivos(),
        Ticket.start_date.is_not(None),
        Ticket.end_date.is_not(None),
        Ticket.start_date <= fim,
        Ticket.end_date >= comeco,
        *_condicoes_estado(uf),
    ]
    if instalador:
        filtros.append(Ticket.installer.in_(instalador_service.variantes(sessao, instalador)))
    if empresa:
        filtros.append(Ticket.assignee == empresa)

    obras = list(sessao.scalars(select(Ticket).where(*filtros)))

    grade = [comeco + timedelta(days=i) for i in range(dias)]
    campo = "installer" if agrupar == "instalador" else "assignee"
    vazio = ROTULO_SEM_INSTALADOR if agrupar == "instalador" else ROTULO_SEM_EMPRESA

    # Grafias antigas ("GLEIDSON", "JF") caem na linha do nome cadastrado.
    cadastro = instalador_service.nomes(sessao) if agrupar == "instalador" else []
    por_linha: dict[str, list[Ticket]] = {}
    for obra in obras:
        nome = getattr(obra, campo)
        if nome and cadastro:
            nome = instalador_service.canonico(nome, cadastro)
        por_linha.setdefault(nome or vazio, []).append(obra)

    # Instalador cadastrado ganha a linha dele mesmo sem obra na semana. É ela
    # que mostra "sem obra registrada" de cada pessoa — quem monta a agenda
    # precisa ver quem ainda tem dia vazio, não só quem está ocupado.
    cadastrados: list[str] = []
    if agrupar == "instalador":
        cadastrados = [
            nome
            for nome in instalador_service.nomes(sessao)
            if not instalador or nome == instalador
        ]
        for nome in cadastrados:
            por_linha.setdefault(nome, [])

    linhas = []
    for nome, lista in por_linha.items():
        celulas = []
        for dia in grade:
            do_dia = [o for o in lista if o.start_date <= dia <= o.end_date]
            celulas.append(
                {
                    "data": dia.isoformat(),
                    # Duas obras no mesmo dia para a mesma pessoa não é erro do
                    # sistema, mas é o que quem monta a agenda precisa ver
                    # primeiro — por isso sai marcado, não só contado.
                    "conflito": len(do_dia) > 1,
                    "obras": [_obra_json(o) for o in do_dia],
                }
            )
        linhas.append(
            {
                "nome": nome,
                "sem_responsavel": nome == vazio,
                "obras": len(lista),
                "dias_com_obra": sum(1 for c in celulas if c["obras"]),
                # Dia útil sem obra registrada. "Disponível" aqui quer dizer
                # isso e só isso: o sistema não sabe de folga, férias nem
                # serviço combinado fora da planilha. Só para quem é pessoa
                # cadastrada — a linha "sem instalador" não tem disponibilidade.
                "dias_disponiveis": (
                    sum(
                        1
                        for dia, c in zip(grade, celulas)
                        if dia.weekday() < 5 and not c["obras"]
                    )
                    if nome in cadastrados
                    else None
                ),
                "celulas": celulas,
            }
        )

    # Linha sem responsável primeiro: é a que pede ação. Depois, quem tem mais
    # obra na semana; o nome desempata para a ordem não dançar entre cargas.
    linhas.sort(key=lambda linha: (not linha["sem_responsavel"], -linha["obras"], linha["nome"]))

    dias_json = []
    for indice, dia in enumerate(grade):
        do_dia = [o for o in obras if o.start_date <= dia <= o.end_date]
        dias_json.append(
            {
                "data": dia.isoformat(),
                "fim_de_semana": dia.weekday() >= 5,
                "hoje": dia == date.today(),
                "dia_de_envio": dia.weekday() == DIA_DE_ENVIO,
                "obras": len(do_dia),
                "pessoas": len({getattr(o, campo) or vazio for o in do_dia}),
                # Cadastrados sem obra registrada neste dia: a linha de
                # "disponíveis" da grade. Vazia ao agrupar por empresa.
                "disponiveis": [
                    nome
                    for nome in cadastrados
                    if not any(
                        o.start_date <= dia <= o.end_date
                        for o in por_linha.get(nome, [])
                    )
                ],
                "indice": indice,
            }
        )

    return {
        "de": comeco.isoformat(),
        "ate": fim.isoformat(),
        "agrupar": agrupar,
        "estado": uf,
        "dias": dias_json,
        "linhas": linhas,
        "resumo": _resumo(sessao, obras, linhas, dias_json, agrupar, estado=uf),
    }


def _resumo(
    sessao: Session,
    obras: list[Ticket],
    linhas: list[dict],
    dias: list[dict],
    agrupar: str,
    *,
    estado: str | None = None,
) -> dict:
    """Os números que a tela mostra antes de qualquer clique.

    Cada um existe para responder uma pergunta que hoje só se responde abrindo
    a planilha: quanta obra tem na semana, quem está em campo, qual é o dia
    apertado, o que está sem dono e onde tem choque de data.
    """
    cheio = max(dias, key=lambda d: d["obras"]) if dias else None
    sem_responsavel = next((linha for linha in linhas if linha["sem_responsavel"]), None)
    conflitos = sum(
        1 for linha in linhas for celula in linha["celulas"] if celula["conflito"]
    )

    # Obras que não entram em dia nenhum porque ninguém marcou data. Sem este
    # número a agenda parece mais vazia do que a operação realmente está.
    sem_data = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            _vivos(),
            or_(Ticket.start_date.is_(None), Ticket.end_date.is_(None)),
            *_condicoes_estado(estado),
        )
    )

    return {
        "obras": len(obras),
        # Só conta quem tem obra: a linha vazia de um cadastrado não é gente
        # em campo.
        "pessoas": sum(
            1 for linha in linhas if not linha["sem_responsavel"] and linha["obras"]
        ),
        "rotulo_pessoas": "instaladores" if agrupar == "instalador" else "empresas",
        "dia_cheio": cheio["data"] if cheio and cheio["obras"] else None,
        "dia_cheio_obras": cheio["obras"] if cheio else 0,
        "sem_responsavel": sem_responsavel["obras"] if sem_responsavel else 0,
        "conflitos": conflitos,
        "sem_data": int(sem_data or 0),
    }


# --- A agenda em texto, pronta para enviar ----------------------------------
# A regra da operação é mandar a agenda toda quinta. O sistema não envia nada
# sozinho — não tem e-mail nem WhatsApp, e fingir que tem seria pior que não
# ter. O que ele faz é o trabalho chato: montar o texto já agrupado, com o
# serviço escrito do mesmo jeito em todas as linhas.

def _data_br(iso: str | None) -> str:
    if not iso:
        return "Não informada"
    ano, mes, dia = (int(p) for p in iso.split("-"))
    return f"{dia:02d}/{mes:02d}/{ano:04d}"


def texto_da_semana(dados: dict) -> str:
    """A grade da semana como texto corrido, para colar onde for preciso."""
    linhas_texto = ["Segue agenda:", ""]

    vistos: dict[int, dict] = {}
    for linha in dados["linhas"]:
        for celula in linha["celulas"]:
            for obra in celula["obras"]:
                vistos.setdefault(obra["id"], obra)

    obras = sorted(
        vistos.values(),
        key=lambda o: (
            o.get("start_date") or "",
            o.get("end_date") or "",
            (o.get("title") or "").lower(),
            o["id"],
        ),
    )

    if not obras:
        linhas_texto.append("Nenhuma obra registrada neste período.")
        linhas_texto.append("")
    else:
        for obra in obras:
            titulo = obra["title"]
            torre = (obra.get("tower") or "").strip()
            if torre and torre.lower() not in titulo.lower():
                titulo = f"{titulo} - Torre {torre}"
            inicio = _data_br(obra.get("start_date"))
            termino = _data_br(obra.get("end_date") or obra.get("start_date"))
            endereco = (obra.get("address") or "").strip()
            linha_endereco = f"Endereço: {endereco}" if endereco else "Endereço:"
            empresa = (obra.get("assignee") or "").strip() or "Não informada"
            linhas_texto.extend(
                [
                    titulo,
                    linha_endereco,
                    f"Data de Início: {inicio}",
                    f"Previsão de Término: {termino}",
                    f"Empresa de Elevador: {empresa}",
                    "",
                ]
            )

    if dados["resumo"]["sem_data"]:
        linhas_texto.append(
            f"({dados['resumo']['sem_data']} obra(s) sem data não entram nesta agenda.)"
        )
    return "\n".join(linhas_texto).strip() + "\n"
