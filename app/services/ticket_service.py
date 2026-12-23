"""Criar, editar, mover e excluir tickets.

Regras que este módulo garante:

- Toda mudança grava uma linha em `ticket_history`, com a origem (manual, ia,
  importacao). É a trilha de auditoria que a Fase 7 vai exigir da IA.
- Excluir é soft delete: preenche `excluido_em`, não apaga a linha.
- Listagens escondem o que foi excluído, salvo pedido explícito.
"""

from __future__ import annotations

import logging

from datetime import date, datetime, time, timezone

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import OperacaoNaoPermitida, RecursoNaoEncontrado
from app.database import models
from app.database.models import OrigemAlteracao, Ticket
from app.importacao.normalizacao import data_do_titulo
from app.schemas.ticket import TicketCriar, TicketEditar
from app.services import instalador_service, kanban_service

# Rótulos de ação no histórico. Constantes, para não divergir entre chamadas.
log = logging.getLogger(__name__)

ACAO_CRIADO = "criado"
ACAO_EDITADO = "editado"
ACAO_MOVIDO = "movido"
ACAO_EXCLUIDO = "excluido"
ACAO_RESTAURADO = "restaurado"


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _instante(dia: date) -> datetime:
    """Uma data da planilha vira instante em UTC, para comparar com o resto."""
    return datetime.combine(dia, time(0, 0), tzinfo=timezone.utc)


def _conclusao(fim_do_servico: date | None) -> datetime:
    """Quando a demanda foi concluída.

    Quando a planilha informa o fim do serviço, é essa a data — marcar o
    instante da importação diria que tudo foi concluído no dia em que o arquivo
    entrou, e o lead time de todas as obras importadas sairia zero.
    """
    return _instante(fim_do_servico) if fim_do_servico else _agora()


def _registrar(
    sessao: Session,
    ticket: Ticket,
    acao: str,
    *,
    origem: OrigemAlteracao,
    anterior: str | None = None,
    novo: str | None = None,
) -> None:
    """Acrescenta uma linha de histórico ao ticket."""
    ticket.historico.append(
        models.HistoricoTicket(
            action=acao,
            old_value=anterior,
            new_value=novo,
            source=origem,
        )
    )


def _proxima_posicao(sessao: Session, status_id: int) -> int:
    """Posição no fim da coluna: maior posição atual + 1."""
    maior = sessao.scalar(
        select(func.max(Ticket.position)).where(
            Ticket.status_id == status_id, Ticket.excluido_em.is_(None)
        )
    )
    return 0 if maior is None else maior + 1


def criar_ticket(
    sessao: Session,
    dados: TicketCriar,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
    commit: bool = True,
) -> Ticket:
    """Cria um ticket. Sem status informado, nasce na primeira coluna.

    `commit=False` deixa a transação aberta para o chamador: a importação cria
    muitos tickets e fecha tudo num commit só, para que um erro no meio desfaça
    o lote inteiro em vez de deixar metade gravada.
    """
    if dados.status_id is None:
        coluna = kanban_service.primeira_coluna(sessao)
    else:
        coluna = kanban_service.obter_coluna(sessao, dados.status_id)

    # Nascer direto na coluna final (card manual criado em Concluído) já marca
    # a conclusão. Só consulta a coluna final quando um status foi escolhido —
    # a importação não define status, então nunca paga esse custo por linha.
    concluido_em = None
    if (
        dados.status_id is not None
        and coluna.id == kanban_service.coluna_final(sessao).id
    ):
        concluido_em = _conclusao(dados.end_date)

    ticket = Ticket(
        title=dados.title,
        description=dados.description,
        status_id=coluna.id,
        priority=dados.priority,
        due_date=dados.due_date,
        assignee=dados.assignee,
        category=dados.category,
        installer=instalador_service.padronizar(sessao, dados.installer),
        tower=dados.tower,
        address=dados.address,
        point_code=dados.point_code,
        screens_count=dados.screens_count,
        state=dados.state,
        start_date=dados.start_date,
        end_date=dados.end_date,
        source_import_id=dados.source_import_id,
        external_id=dados.external_id,
        position=_proxima_posicao(sessao, coluna.id),
        completed_at=concluido_em,
    )
    sessao.add(ticket)
    sessao.flush()  # garante o id antes de registrar o histórico
    _registrar(sessao, ticket, ACAO_CRIADO, origem=origem, novo=ticket.title)
    encaminhar_para_instalacao(sessao, ticket, origem=origem)
    if commit:
        sessao.commit()
    return ticket


def obter_ticket(
    sessao: Session, ticket_id: int, *, incluir_excluidos: bool = False
) -> Ticket:
    ticket = sessao.get(Ticket, ticket_id)
    if ticket is None or (ticket.excluido_em is not None and not incluir_excluidos):
        raise RecursoNaoEncontrado(f"Ticket {ticket_id} não existe.")
    return ticket


def listar_tickets(
    sessao: Session, *, incluir_excluidos: bool = False
) -> list[Ticket]:
    consulta = select(Ticket).order_by(Ticket.status_id, Ticket.position)
    if not incluir_excluidos:
        consulta = consulta.where(Ticket.excluido_em.is_(None))
    return list(sessao.scalars(consulta))


def editar_ticket(
    sessao: Session,
    ticket_id: int,
    dados: TicketEditar,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
    commit: bool = True,
) -> Ticket:
    """Aplica só os campos enviados. Cada campo mudado vira uma linha de histórico.

    `commit=False` deixa a transação aberta para o chamador, como em
    `criar_ticket`: a reimportação atualiza muitos cards de uma vez e fecha
    tudo num commit só.
    """
    ticket = obter_ticket(sessao, ticket_id)
    mudancas = dados.model_dump(exclude_unset=True)
    if "installer" in mudancas:
        # "CARLOS" ou "KM" gravam como o nome do cadastro: uma pessoa, uma
        # linha na agenda. Vale também para a importação, que passa por aqui.
        mudancas["installer"] = instalador_service.padronizar(sessao, mudancas["installer"])
    data_mudou = False
    fim_mudou = False

    for campo, novo in mudancas.items():
        anterior = getattr(ticket, campo)
        if anterior == novo:
            continue
        setattr(ticket, campo, novo)
        data_mudou = data_mudou or campo == "start_date"
        fim_mudou = fim_mudou or campo == "end_date"
        _registrar(
            sessao,
            ticket,
            ACAO_EDITADO,
            origem=origem,
            anterior=f"{campo}={anterior}",
            novo=f"{campo}={novo}",
        )

    # Só quando a data de instalação MUDOU: editar o título de um card que já
    # tinha data não deve puxá-lo de volta, se o usuário o arrastou para trás.
    if data_mudou:
        encaminhar_para_instalacao(sessao, ticket, origem=origem)

    # Se o card já está em Concluído e o término do serviço foi corrigido, a
    # data de conclusão acompanha o novo término para não distorcer métricas.
    if fim_mudou and ticket.status_id == kanban_service.coluna_final(sessao).id:
        ticket.completed_at = _conclusao(ticket.end_date)

    if commit:
        sessao.commit()
    return ticket


# --- Instalação marcada ------------------------------------------------------
#
# Uma coluna pode carregar a marca de "instalação marcada" (ver
# kanban_service.marcar_instalacao). Card que ganha data de instalação — a
# `start_date`, que é o que a agenda lê — anda para ela sozinho.
#
# Só anda PARA A FRENTE. Card que já está numa coluna depois dela (em
# andamento, concluído) fica onde está: puxá-lo de volta desfaria a conclusão
# e apagaria o `completed_at`, que é dado de lead time. E arrastar o card para
# trás com a mão continua valendo — a regra só roda quando a data muda.


def encaminhar_para_instalacao(
    sessao: Session, ticket: Ticket, *, origem: OrigemAlteracao
) -> bool:
    """Leva o card à coluna de instalação marcada, se for o caso.

    Devolve True quando moveu. Não faz commit: roda dentro da transação de
    quem chamou (criar, editar, importar).
    """
    if ticket.start_date is None or ticket.excluido_em is not None:
        return False
    destino = kanban_service.coluna_de_instalacao(sessao)
    if destino is None or ticket.status_id == destino.id:
        return False
    # Se a coluna marcada virou a última (alguém a arrastou para o fim), mover
    # para lá concluiria o card. Melhor não mover do que concluir sem querer.
    if destino.id == kanban_service.coluna_final(sessao).id:
        return False
    atual = kanban_service.obter_coluna(sessao, ticket.status_id)
    if atual.position >= destino.position:
        return False
    mover_ticket(sessao, ticket.id, coluna_id=destino.id, origem=origem, commit=False)
    return True


def encaminhar_todos(
    sessao: Session, *, origem: OrigemAlteracao = OrigemAlteracao.MANUAL
) -> int:
    """Aplica a regra a todos os cards que já têm data. Devolve quantos andaram.

    Roda quando a marca é ligada numa coluna: as obras que já tinham data de
    instalação vão para ela de uma vez, em vez de esperar cada uma ser editada.
    """
    if kanban_service.coluna_de_instalacao(sessao) is None:
        return 0
    candidatos = list(
        sessao.scalars(
            select(Ticket)
            .where(Ticket.excluido_em.is_(None), Ticket.start_date.is_not(None))
            .order_by(Ticket.start_date, Ticket.id)
        )
    )
    movidos = sum(
        1 for ticket in candidatos if encaminhar_para_instalacao(sessao, ticket, origem=origem)
    )
    if movidos:
        log.info("Instalação marcada: %s card(s) com data mudaram de coluna", movidos)
    return movidos


def _tickets_ordenados(
    sessao: Session, coluna_id: int, *, excluir_id: int | None = None
) -> list[Ticket]:
    """Tickets vivos de uma coluna, em ordem, opcionalmente sem um deles."""
    consulta = (
        select(Ticket)
        .where(Ticket.status_id == coluna_id, Ticket.excluido_em.is_(None))
        .order_by(Ticket.position, Ticket.id)
    )
    tickets = list(sessao.scalars(consulta))
    if excluir_id is not None:
        tickets = [t for t in tickets if t.id != excluir_id]
    return tickets


def _contar_vivos(sessao: Session, coluna_id: int) -> int:
    """Quantos tickets vivos há numa coluna."""
    total = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.status_id == coluna_id, Ticket.excluido_em.is_(None))
    )
    return int(total or 0)


def _deslocar(
    sessao: Session,
    coluna_id: int,
    delta: int,
    *,
    de: int | None = None,
    ate: int | None = None,
    maior_que: int | None = None,
    menor_que: int | None = None,
) -> None:
    """Soma `delta` à posição de uma faixa de cards, num UPDATE em conjunto.

    Mover um card não precisa carregar e reescrever a coluna inteira: desloca só
    as posições da faixa afetada direto no banco, mantendo-as contíguas.
    """
    condicoes = [Ticket.status_id == coluna_id, Ticket.excluido_em.is_(None)]
    if de is not None:
        condicoes.append(Ticket.position >= de)
    if ate is not None:
        condicoes.append(Ticket.position <= ate)
    if maior_que is not None:
        condicoes.append(Ticket.position > maior_que)
    if menor_que is not None:
        condicoes.append(Ticket.position < menor_que)
    sessao.execute(
        update(Ticket).where(*condicoes).values(position=Ticket.position + delta)
    )


def mover_ticket(
    sessao: Session,
    ticket_id: int,
    *,
    coluna_id: int,
    posicao: int | None = None,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
    commit: bool = True,
) -> Ticket:
    """Move o ticket para uma coluna e índice, renumerando as posições.

    `posicao` é o índice 0-based onde o card deve ficar; None joga no fim.
    Insere na lista da coluna destino e renumera 0..n-1, para que soltar no
    meio não deixe posições repetidas ou buracos. Trocando de coluna, a origem
    também é renumerada e a mudança vira histórico. Reordenar dentro da mesma
    coluna não gera histórico — não é uma troca de status.
    """
    ticket = obter_ticket(sessao, ticket_id)
    coluna = kanban_service.obter_coluna(sessao, coluna_id)
    antiga = ticket.status_id
    pos_antiga = ticket.position

    # Vagas no destino, fora o próprio card quando é a mesma coluna.
    vagas = _contar_vivos(sessao, coluna.id) - (1 if antiga == coluna.id else 0)
    indice = vagas if posicao is None else max(0, min(posicao, vagas))

    if antiga == coluna.id:
        # Reordenar na mesma coluna: desloca só a faixa entre a origem e o
        # destino, com um UPDATE em conjunto (não carrega os cards um a um).
        if indice > pos_antiga:
            _deslocar(sessao, coluna.id, -1, maior_que=pos_antiga, ate=indice)
            ticket.position = indice
        elif indice < pos_antiga:
            _deslocar(sessao, coluna.id, +1, de=indice, menor_que=pos_antiga)
            ticket.position = indice
        # indice == pos_antiga: nada muda. Mesma coluna não gera histórico.
    else:
        # Fecha o buraco na origem e abre espaço no destino, cada um num UPDATE.
        _deslocar(sessao, antiga, -1, maior_que=pos_antiga)
        _deslocar(sessao, coluna.id, +1, de=indice)
        ticket.status_id = coluna.id
        ticket.position = indice
        # Entrar na coluna final (Concluído) marca a data de conclusão; sair
        # dela a limpa. Métrica de tempo depende disso.
        final_id = kanban_service.coluna_final(sessao).id
        if coluna.id == final_id:
            ticket.completed_at = _conclusao(ticket.end_date)
        elif antiga == final_id:
            ticket.completed_at = None
        _registrar(
            sessao,
            ticket,
            ACAO_MOVIDO,
            origem=origem,
            anterior=str(antiga),
            novo=str(coluna.id),
        )

    if commit:
        sessao.commit()
    return ticket


def excluir_ticket(
    sessao: Session,
    ticket_id: int,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> Ticket:
    """Soft delete: esconde o ticket sem apagá-lo. Excluir duas vezes é recusado."""
    # Busca incluindo já excluídos: senão o segundo excluir diria "não existe"
    # em vez de "já excluído".
    ticket = obter_ticket(sessao, ticket_id, incluir_excluidos=True)
    if ticket.excluido_em is not None:
        raise OperacaoNaoPermitida(f"Ticket {ticket_id} já está excluído.")

    ticket.excluido_em = _agora()
    _registrar(sessao, ticket, ACAO_EXCLUIDO, origem=origem)
    sessao.commit()
    return ticket


def excluir_em_lote(
    sessao: Session,
    condicoes: list,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> int:
    """Manda para a lixeira todos os tickets vivos que batem nas condições.

    `condicoes` são as mesmas do filtro do quadro, montadas por quem chama.
    Vazio significa o quadro inteiro — e isso é legítimo: "limpar o quadro" é
    um caso de uso real, e continua reversível porque vai para a lixeira.

    Em lote de propósito: um laço de ORM com 5.780 cards faria 5.780 UPDATEs e
    outros tantos INSERTs, um a um. Aqui são duas instruções. O histórico é
    gravado para cada ticket mesmo assim — a trilha de auditoria não pode ter
    buraco só porque a exclusão foi coletiva.
    """
    consulta = select(Ticket.id).where(Ticket.excluido_em.is_(None), *condicoes)
    ids = list(sessao.scalars(consulta))
    if not ids:
        return 0

    instante = _agora()
    sessao.execute(
        update(Ticket).where(Ticket.id.in_(ids)).values(excluido_em=instante)
    )
    sessao.execute(
        insert(models.HistoricoTicket),
        [
            {
                "ticket_id": ticket_id,
                "action": ACAO_EXCLUIDO,
                "source": origem,
                "changed_at": instante,
            }
            for ticket_id in ids
        ],
    )
    sessao.commit()
    # O UPDATE em conjunto passa por fora do ORM: os objetos que a sessão já
    # tinha em memória continuariam dizendo que estão no quadro. Sem isto,
    # quem reusa a mesma sessão depois lê um estado que não existe mais.
    sessao.expire_all()
    log.info("Exclusão em lote: %s card(s) para a lixeira", len(ids))
    return len(ids)


def mover_em_lote(
    sessao: Session,
    ids: list[int],
    *,
    coluna_id: int,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> int:
    """Leva os cards marcados para o fim de uma coluna. Devolve quantos andaram.

    Um a um por `mover_ticket`, e não num UPDATE em conjunto como a exclusão:
    cada card precisa de posição na coluna nova, histórico e — se o destino
    for a coluna final — data de conclusão. A seleção é o que está na tela
    (até 200 por coluna), então o custo é pequeno.

    Tudo numa transação: se um card não existe mais, nenhum anda. Os que já
    estão na coluna de destino ficam onde estão. Os outros entram no fim dela
    na mesma ordem em que estavam no quadro — coluna por coluna, de cima para
    baixo —, não na ordem em que foram clicados.
    """
    destino = kanban_service.obter_coluna(sessao, coluna_id)
    tickets = [obter_ticket(sessao, ticket_id) for ticket_id in dict.fromkeys(ids)]
    posicao_coluna = {c.id: c.position for c in kanban_service.listar_colunas(sessao)}
    tickets.sort(key=lambda t: (posicao_coluna.get(t.status_id, 0), t.position, t.id))

    movidos = 0
    for ticket in tickets:
        if ticket.status_id == destino.id:
            continue
        mover_ticket(sessao, ticket.id, coluna_id=destino.id, origem=origem, commit=False)
        movidos += 1
    sessao.commit()
    log.info("Movidos em lote: %s card(s) para %s", movidos, destino.name)
    return movidos


def contar_vivos_com(sessao: Session, condicoes: list) -> int:
    """Quantos cards vivos batem nas condições. É o número que a tela mostra."""
    total = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.excluido_em.is_(None), *condicoes)
    )
    return int(total or 0)


# --- Lixeira ----------------------------------------------------------------
# Excluir é soft delete desde a Fase 2: o ticket ganha `excluido_em` e some das
# telas. O que faltava era poder ver e desfazer isso. Daqui para baixo mora essa
# parte — e o único lugar do sistema que apaga uma linha de verdade.

# Teto de itens devolvidos à tela, pelo mesmo motivo do quadro: uma lixeira com
# milhares de cards não pode travar o navegador. A contagem total vem separada.
LIMITE_LIXEIRA = 200


def _condicao_estado(estado: str | None) -> list:
    if not estado or not estado.strip():
        return []
    return [Ticket.state == estado.strip().upper()]


def contar_excluidos(sessao: Session, *, estado: str | None = None) -> int:
    """Quantos tickets estão na lixeira."""
    total = sessao.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.excluido_em.is_not(None), *_condicao_estado(estado))
    )
    return int(total or 0)


def listar_excluidos(
    sessao: Session, *, limite: int = LIMITE_LIXEIRA, estado: str | None = None
) -> list[Ticket]:
    """Tickets na lixeira, do excluído mais recentemente para o mais antigo."""
    consulta = (
        select(Ticket)
        .where(Ticket.excluido_em.is_not(None), *_condicao_estado(estado))
        .order_by(Ticket.excluido_em.desc(), Ticket.id.desc())
        .limit(limite)
    )
    return list(sessao.scalars(consulta))


# --- Datas escritas no título ----------------------------------------------
# Planilha de rota costuma não ter coluna de data: a data da obra é digitada
# no nome dela ("Residencial Horizonte - 11/12/2026"). Importações feitas antes
# de o sistema ler isso deixaram centenas de cards sem período, e a agenda sai
# vazia com o quadro cheio. Estas duas funções existem para resolver esse caso
# sem reimportar nada.


def _sem_data_com_data_no_titulo(
    sessao: Session, *, estado: str | None = None
) -> list[Ticket]:
    """Cards sem período cujo título traz uma data legível."""
    consulta = select(Ticket).where(
        Ticket.excluido_em.is_(None),
        Ticket.start_date.is_(None),
        *_condicao_estado(estado),
    )
    return [t for t in sessao.scalars(consulta) if data_do_titulo(t.title) is not None]


def contar_datas_no_titulo(sessao: Session, *, estado: str | None = None) -> int:
    """Quantos cards ganhariam data se a leitura do título rodasse agora."""
    return len(_sem_data_com_data_no_titulo(sessao, estado=estado))


def preencher_datas_do_titulo(
    sessao: Session,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
    estado: str | None = None,
) -> int:
    """Grava, nos cards sem período, a data que está escrita no título deles.

    Não inventa dado: o valor está à vista no título do card, e cada alteração
    entra no histórico como qualquer edição. Só toca em card sem período —
    data que veio de coluna da planilha vale mais que texto livre e fica.
    """
    alvos = _sem_data_com_data_no_titulo(sessao, estado=estado)
    for ticket in alvos:
        dia = data_do_titulo(ticket.title)
        ticket.start_date = dia
        ticket.end_date = dia
        _registrar(
            sessao,
            ticket,
            ACAO_EDITADO,
            origem=origem,
            anterior="sem data",
            novo=f"período {dia.isoformat()} (lido do título)",
        )
        encaminhar_para_instalacao(sessao, ticket, origem=origem)
    if alvos:
        sessao.commit()
        log.info("Datas lidas do título: %s card(s) ganharam período", len(alvos))
    return len(alvos)


def restaurar_ticket(
    sessao: Session,
    ticket_id: int,
    *,
    origem: OrigemAlteracao = OrigemAlteracao.MANUAL,
) -> Ticket:
    """Tira o ticket da lixeira e devolve ao quadro, no fim da coluna de origem.

    A posição antiga não serve: enquanto o card estava fora, ela provavelmente
    passou a ser de outro. O fim da coluna é o único lugar garantidamente livre.
    """
    ticket = obter_ticket(sessao, ticket_id, incluir_excluidos=True)
    if ticket.excluido_em is None:
        raise OperacaoNaoPermitida(f"Ticket {ticket_id} não está na lixeira.")

    # O dedup da importação ignora o que está na lixeira, de propósito: um card
    # excluído não pode travar a reimportação do relatório. O efeito colateral é
    # que a demanda pode ter voltado por lá enquanto esta cópia esperava aqui —
    # e restaurar agora deixaria dois cards com o mesmo Nº no quadro.
    if ticket.external_id:
        conflito = sessao.scalar(
            select(Ticket.id)
            .where(
                Ticket.external_id == ticket.external_id,
                Ticket.excluido_em.is_(None),
                Ticket.id != ticket.id,
            )
            .limit(1)
        )
        if conflito is not None:
            raise OperacaoNaoPermitida(
                f"Já existe uma demanda com o Nº {ticket.external_id} no quadro "
                f"(card {conflito}). Restaurar esta criaria duplicata."
            )

    ticket.excluido_em = None
    ticket.position = _proxima_posicao(sessao, ticket.status_id)
    _registrar(sessao, ticket, ACAO_RESTAURADO, origem=origem, novo=ticket.title)
    sessao.commit()
    return ticket


def excluir_definitivo(sessao: Session, ticket_id: int) -> int:
    """Apaga a linha de vez, com o histórico junto. Não tem volta.

    Só vale para quem já está na lixeira: apagar direto do quadro tiraria do
    usuário a chance de desfazer, que é a razão de a lixeira existir.
    """
    ticket = obter_ticket(sessao, ticket_id, incluir_excluidos=True)
    if ticket.excluido_em is None:
        raise OperacaoNaoPermitida(
            f"Ticket {ticket_id} está no quadro; exclua-o antes de apagar de vez."
        )
    sessao.delete(ticket)  # o histórico vai junto pelo cascade do modelo
    sessao.commit()
    return ticket_id


def esvaziar_lixeira(sessao: Session, *, estado: str | None = None) -> int:
    """Apaga de vez tudo que está na lixeira (ou só os da praça informada).

    Apaga objeto a objeto, de propósito: um DELETE em conjunto não dispara o
    cascade do ORM e deixaria o histórico órfão.
    """
    tickets = list(
        sessao.scalars(
            select(Ticket).where(Ticket.excluido_em.is_not(None), *_condicao_estado(estado))
        )
    )
    for ticket in tickets:
        sessao.delete(ticket)
    sessao.commit()
    return len(tickets)
