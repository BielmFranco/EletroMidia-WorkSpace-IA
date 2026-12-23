"""Aplicação FastAPI servida em 127.0.0.1.

A interface é HTML/CSS/JS servido daqui. A página inicial só é entregue a
quem apresenta o token da sessão na URL, e as rotas `/api/*` exigem o mesmo
token no cabeçalho.
"""

from __future__ import annotations

import base64
import binascii
import logging
import sys
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from app import __version__
from app.api import seguranca
from app.core.config import Configuracao
from app.core.exceptions import (
    ConfiguracaoInvalida,
    DadosInvalidos,
    LimiteIAExcedido,
    OperacaoNaoPermitida,
    RecursoNaoEncontrado,
)
from app.database import models
from app.database.models import CadernoDiario, Prioridade, Ticket
from app.importacao import leitor, normalizacao, presets
from app.importacao.leitor import TabelaPlanilha
from app.schemas.backup import PedidoRestauracao
from app.schemas.diario import EntradaDiarioCriar, EntradaDiarioEditar
from app.schemas.importacao import ArquivoRecebido, PedidoImportacao, PedidoValores
from app.schemas.kanban import ColunaInstalacao, ColunaMover, ColunaNome, InstaladorNome
from app.schemas.ticket import (
    PedidoExclusaoLote,
    PedidoMoverLote,
    TicketCriar,
    TicketEditar,
    TicketMover,
)
from app.ia import ferramentas as ia_ferramentas
from app.ia.local import ModeloLocal
from app.ia.modelo import GeminiModelo
from app.schemas.ia import MensagemEntrada
from app.services import (
    agenda_service,
    backup_service,
    dashboard_service,
    diario_service,
    ia_service,
    importacao_service,
    kanban_service,
    instalador_service,
    orcamento_service,
    painel_service,
    proposta_service,
    ticket_service,
)

log = logging.getLogger(__name__)

MARCADOR_TOKEN = "__API_TOKEN__"

# Nada de CDN: a aplicação precisa abrir sem internet. A política abaixo
# recusa qualquer origem externa e falha alto se alguém esquecer disso.
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)


def raiz_frontend() -> Path:
    """Pasta do frontend servido, tanto rodando do código quanto empacotado.

    É o **build** da interface (`frontend/dist`), não o código-fonte dela: o
    Svelte compila para HTML, JS e CSS comuns, e o servidor só entrega arquivo
    pronto. Nada aqui busca nada na rede — a CSP continua `self` e o app
    continua abrindo sem internet.

    Empacotado, o PyInstaller copia esse mesmo build para `frontend/`, então
    os dois caminhos levam ao mesmo conteúdo.
    """
    base_empacotada = getattr(sys, "_MEIPASS", None)
    if base_empacotada:
        return Path(base_empacotada) / "frontend"
    return Path(__file__).resolve().parents[2] / "frontend" / "dist"


def criar_app(
    config: Configuracao,
    token: str,
    fabrica_sessao: sessionmaker[Session],
    modelo_ia=None,
) -> FastAPI:
    """Monta a aplicação. `token` é o segredo desta execução.

    `modelo_ia` existe para os testes injetarem um modelo falso; em uso real é
    o motor escolhido na configuração: o local (llama.cpp nesta máquina) ou o
    Gemini. Nenhum dos dois faz nada antes da primeira pergunta.
    """
    frontend = raiz_frontend()
    index = frontend / "index.html"
    if not index.is_file():
        raise ConfiguracaoInvalida(
            f"Frontend não encontrado em {frontend}. "
            "A interface é compilada: rode `npm install && npm run build` "
            "dentro de `frontend/`."
        )

    exigir_token = seguranca.criar_dependencia(token)

    app = FastAPI(
        title="AI Demand Manager",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    # A fábrica de sessões fica no estado do app; as rotas das próximas fases
    # abrem uma sessão curta por requisição a partir dela.
    app.state.fabrica_sessao = fabrica_sessao
    if modelo_ia is None:
        modelo_ia = ModeloLocal(config) if config.ia_motor == "local" else GeminiModelo(config)
    app.state.modelo_ia = modelo_ia

    @app.middleware("http")
    async def cabecalhos_de_seguranca(request, call_next):
        resposta = await call_next(request)
        resposta.headers["Content-Security-Policy"] = CSP
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["Referrer-Policy"] = "no-referrer"
        return resposta

    api = APIRouter(prefix="/api", dependencies=[Depends(exigir_token)])

    @api.get("/health")
    async def health() -> dict:
        """Estado da aplicação. É o que a interface consulta ao abrir.

        Conta as colunas do Kanban: uma consulta real ao banco confirma, de
        ponta a ponta, que a migração e a semeadura funcionaram.
        """
        with fabrica_sessao() as sessao:
            colunas = sessao.scalar(
                select(func.count()).select_from(models.ColunaKanban)
            )
        return {
            "status": "ok",
            "versao": __version__,
            "ia_habilitada": config.ia_habilitada,
            "ia_motor": config.ia_motor,
            "pasta_dados": str(config.caminhos.raiz),
            "colunas_kanban": colunas,
        }

    # --- Importação de planilhas -------------------------------------------
    # Fluxo: `analise` devolve os cabeçalhos para o usuário mapear; `previa`
    # mostra o que entraria, sem gravar; `POST /importacoes` grava de fato.
    AMOSTRA = 5  # linhas de exemplo devolvidas à tela

    def _ler_arquivo(arquivo: ArquivoRecebido) -> TabelaPlanilha:
        """Decodifica o base64 e lê a planilha. Erros viram 400 com texto claro."""
        try:
            conteudo = base64.b64decode(arquivo.conteudo_b64, validate=True)
        except (binascii.Error, ValueError) as erro:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conteúdo do arquivo inválido (base64).",
            ) from erro
        try:
            return leitor.ler(arquivo.nome, conteudo)
        except DadosInvalidos as erro:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
            ) from erro

    @api.post("/importacoes/analise")
    async def analisar(arquivo: ArquivoRecebido) -> dict:
        """Lê os cabeçalhos e, se reconhecer o formato, já devolve o mapeamento.

        Quando um preset bate, o frontend preenche o mapeamento sozinho e o
        usuário não precisa ligar coluna por coluna.
        """
        tabela = _ler_arquivo(arquivo)
        reconhecido = presets.detectar(tabela.cabecalhos)
        preset = (
            {"nome": reconhecido[0], "mapa": reconhecido[1].model_dump()}
            if reconhecido
            else None
        )
        return {
            "cabecalhos": tabela.cabecalhos,
            "total_linhas": tabela.total_linhas,
            "amostra": tabela.linhas[:AMOSTRA],
            "preset": preset,
        }

    @api.post("/importacoes/valores")
    async def valores_da_coluna(pedido: PedidoValores) -> dict:
        """Valores distintos de uma coluna, com as colunas do quadro ao lado.

        A tela usa os dois para montar o "de/para" da situação da planilha para
        a coluna do Kanban.
        """
        tabela = _ler_arquivo(pedido)
        try:
            valores, distintos = importacao_service.valores_da_coluna(
                tabela, pedido.coluna
            )
        except DadosInvalidos as erro:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
            ) from erro
        with fabrica_sessao() as sessao:
            colunas = [c.name for c in kanban_service.listar_colunas(sessao)]
        return {
            "valores": [{"valor": v, "linhas": n} for v, n in valores],
            "distintos": distintos,
            "limite": importacao_service.MAX_VALORES_STATUS,
            "colunas_kanban": colunas,
        }

    @api.post("/importacoes/previa")
    async def previa(pedido: PedidoImportacao) -> dict:
        """Mostra o que entraria, o que seria recusado e o que é duplicata. Não grava."""
        tabela = _ler_arquivo(pedido)
        with fabrica_sessao() as sessao:
            try:
                resultado = importacao_service.preparar(
                    sessao,
                    tabela,
                    pedido.mapa,
                    estado_padrao=pedido.estado_padrao,
                )
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro
        return {
            "total": resultado.total,
            "validos": len(resultado.validos),
            "duplicados": resultado.duplicados,
            "rejeitados": [
                {"linha": r.linha, "motivo": r.motivo} for r in resultado.rejeitados
            ],
            "titulos_validos": [t.title for t in resultado.validos[:AMOSTRA]],
            # Cards que já existem e seriam atualizados por esta importação.
            "atualizados": len(resultado.atualizados),
            "mudam_de_coluna": sum(
                1 for a in resultado.atualizados if a.muda_coluna
            ),
            "exemplos_atualizados": [
                {
                    "titulo": a.titulo,
                    "campos": list(a.campos),
                    "muda_coluna": a.muda_coluna,
                }
                for a in resultado.atualizados[:AMOSTRA]
            ],
            # Situações da planilha que não casaram com nenhuma coluna: esses
            # cards entram na primeira coluna, e a tela avisa antes do clique.
            "status_ignorados": [
                {"valor": valor, "linhas": linhas}
                for valor, linhas in resultado.status_ignorados.most_common()
            ],
            "estados": resultado.estados,
            "status": resultado.status().value,
        }

    @api.post("/importacoes", status_code=status.HTTP_201_CREATED)
    async def importar(pedido: PedidoImportacao) -> dict:
        """Grava os tickets válidos numa transação única. É o clique de confirmação."""
        tabela = _ler_arquivo(pedido)
        with fabrica_sessao() as sessao:
            try:
                importacao = importacao_service.executar(
                    sessao,
                    nome_arquivo=pedido.nome,
                    tabela=tabela,
                    mapa=pedido.mapa,
                    estado_padrao=pedido.estado_padrao,
                )
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro
            return {
                "id": importacao.id,
                "arquivo": importacao.filename,
                "criados": importacao.records_count,
                "atualizados": importacao.updated_count,
                "status": importacao.status.value,
                "estados": list(getattr(importacao, "estados", [])),
            }

    # --- Kanban -------------------------------------------------------------

    def _ticket_json(ticket: Ticket) -> dict:
        """Serializa um ticket para a tela. Enum vira valor; data vira ISO."""
        return {
            "id": ticket.id,
            "title": ticket.title,
            "description": ticket.description,
            "priority": ticket.priority.value,
            "due_date": ticket.due_date.isoformat() if ticket.due_date else None,
            "assignee": ticket.assignee,
            "category": ticket.category,
            "installer": ticket.installer,
            "tower": ticket.tower,
            "address": ticket.address,
            "point_code": ticket.point_code,
            "screens_count": ticket.screens_count,
            "state": ticket.state,
            "start_date": (
                ticket.start_date.isoformat() if ticket.start_date else None
            ),
            "end_date": ticket.end_date.isoformat() if ticket.end_date else None,
            "external_id": ticket.external_id,
            "position": ticket.position,
            "status_id": ticket.status_id,
        }

    # Teto de cards renderizados por coluna. O quadro devolve a contagem real e
    # só os primeiros N; sem isto, uma coluna com milhares de cards (uma grande
    # importação) trava o navegador e deixa cada recarga cara.
    LIMITE_CARDS = 200

    def _uf_filtro(valor: str | None) -> str | None:
        """Normaliza UF da query string (ex.: 'pe' -> 'PE'). Vazio = todas."""
        if not valor or not valor.strip():
            return None
        uf = valor.strip().upper()
        if len(uf) != 2 or not uf.isalpha():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Estado inválido: {valor!r}. Use a sigla, como PE, RS ou PR.",
            )
        return uf

    def _data_filtro(valor: str | None, campo: str) -> date | None:
        """Converte uma data vinda da query string. Formato errado é 400."""
        if not valor:
            return None
        try:
            return date.fromisoformat(valor)
        except ValueError as erro:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Data inválida em {campo}: {valor!r}. Use aaaa-mm-dd.",
            ) from erro

    def _filtros_busca(
        busca: str | None,
        prioridade: str | None,
        *,
        instalador: str | None = None,
        empresa: str | None = None,
        categoria: str | None = None,
        torre: str | None = None,
        estado: str | None = None,
        importacao: int | None = None,
        de: str | None = None,
        ate: str | None = None,
    ) -> list:
        """Condições de filtro comuns a todas as colunas.

        Tudo roda no banco: a rota devolve no máximo LIMITE_CARDS por coluna,
        então filtrar no navegador acharia só dentro do que já veio.
        """
        extras = []
        if busca and busca.strip():
            # Os dois lados passam pelo mesmo dobrador de acento: assim
            # "LÂMPADA", "lâmpada" e "lampada" acham a mesma coisa. O ilike
            # sozinho não resolvia — o LIKE do SQLite só ignora caixa em ASCII.
            termo = f"%{normalizacao.sem_acento(busca.strip())}%"
            sem_acento = func.sem_acento
            extras.append(
                or_(
                    sem_acento(Ticket.title).like(termo),
                    sem_acento(Ticket.description).like(termo),
                    sem_acento(Ticket.assignee).like(termo),
                    sem_acento(Ticket.category).like(termo),
                    sem_acento(Ticket.installer).like(termo),
                    sem_acento(Ticket.tower).like(termo),
                    sem_acento(Ticket.address).like(termo),
                    sem_acento(Ticket.external_id).like(termo),
                )
            )
        if prioridade:
            try:
                extras.append(Ticket.priority == Prioridade(prioridade))
            except ValueError:
                pass  # valor inválido: ignora o filtro de prioridade

        # Igualdade exata: os valores vêm dos selects, que são montados a
        # partir do próprio banco em GET /api/filtros.
        for valor, coluna in (
            (instalador, Ticket.installer),
            (empresa, Ticket.assignee),
            (categoria, Ticket.category),
            (torre, Ticket.tower),
        ):
            if valor and valor.strip():
                extras.append(coluna == valor.strip())

        uf = _uf_filtro(estado)
        if uf is not None:
            extras.append(Ticket.state == uf)

        # Filtrar pela importação de origem é o que torna possível desfazer um
        # arquivo inteiro: filtra e manda tudo para a lixeira de uma vez.
        if importacao is not None:
            extras.append(Ticket.source_import_id == importacao)

        # Período por interseção: uma obra de 16/11 a 27/11 aparece numa
        # consulta do dia 20. `start_date BETWEEN de AND ate` deixaria de fora
        # justamente os serviços longos. Card sem data fica fora do resultado
        # quando há filtro de período — ele não acontece em dia nenhum.
        inicio = _data_filtro(de, "de")
        fim = _data_filtro(ate, "ate")
        if inicio is not None:
            extras.append(Ticket.end_date >= inicio)
        if fim is not None:
            extras.append(Ticket.start_date <= fim)
        return extras

    @api.get("/kanban")
    async def kanban(
        busca: str | None = None,
        prioridade: str | None = None,
        instalador: str | None = None,
        empresa: str | None = None,
        categoria: str | None = None,
        torre: str | None = None,
        estado: str | None = None,
        importacao: int | None = None,
        de: str | None = None,
        ate: str | None = None,
    ) -> dict:
        """Colunas com a contagem real e os primeiros cards, aplicando o filtro.

        `busca` casa com título, descrição, responsável, categoria e id externo;
        `prioridade` restringe à prioridade dada. O filtro roda no banco, então
        acha cards mesmo além dos que a coluna mostra.
        """
        extras = _filtros_busca(
            busca,
            prioridade,
            instalador=instalador,
            empresa=empresa,
            categoria=categoria,
            torre=torre,
            estado=estado,
            importacao=importacao,
            de=de,
            ate=ate,
        )
        with fabrica_sessao() as sessao:
            colunas = kanban_service.listar_colunas(sessao)
            resultado = []
            for coluna in colunas:
                base = select(Ticket).where(
                    Ticket.status_id == coluna.id,
                    Ticket.excluido_em.is_(None),
                    *extras,
                )
                total = sessao.scalar(
                    select(func.count()).select_from(base.subquery())
                )
                tickets = sessao.scalars(
                    base.order_by(Ticket.position, Ticket.id).limit(LIMITE_CARDS)
                ).all()
                resultado.append(
                    {
                        "id": coluna.id,
                        "name": coluna.name,
                        "instalacao": coluna.marca_instalacao,
                        "total": int(total or 0),
                        "tickets": [_ticket_json(t) for t in tickets],
                    }
                )
            return {"colunas": resultado}

    # --- Colunas do quadro --------------------------------------------------
    # O quadro era fixo nas cinco colunas semeadas. Daqui o usuário monta o
    # fluxo dele. A coluna de maior posição é a que marca conclusão, e a tela
    # diz isso: criar uma coluna no fim muda qual é.

    def _coluna_json(coluna: models.ColunaKanban, cards: int) -> dict:
        return {
            "id": coluna.id,
            "name": coluna.name,
            "position": coluna.position,
            "cards": cards,
            "instalacao": coluna.marca_instalacao,
        }

    @api.get("/colunas")
    async def colunas() -> dict:
        """Colunas do quadro com quantos cards cada uma segura.

        A contagem aqui inclui os cards na lixeira, ao contrário da do quadro:
        é ela que diz quantos precisam de destino antes de excluir a coluna.
        """
        with fabrica_sessao() as sessao:
            itens = kanban_service.listar_colunas(sessao)
            return {
                "itens": [
                    _coluna_json(c, kanban_service.contar_cards(sessao, c.id))
                    for c in itens
                ],
                "limite": kanban_service.LIMITE_COLUNAS,
            }

    @api.post("/colunas", status_code=status.HTTP_201_CREATED)
    async def criar_coluna(dados: ColunaNome) -> dict:
        """Cria uma coluna no fim do quadro."""
        with fabrica_sessao() as sessao:
            try:
                coluna = kanban_service.criar_coluna(sessao, dados.nome)
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return _coluna_json(coluna, 0)

    @api.patch("/colunas/{coluna_id}")
    async def renomear_coluna(coluna_id: int, dados: ColunaNome) -> dict:
        """Renomeia a coluna. Nenhum card se mexe."""
        with fabrica_sessao() as sessao:
            try:
                coluna = kanban_service.renomear_coluna(sessao, coluna_id, dados.nome)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return _coluna_json(coluna, kanban_service.contar_cards(sessao, coluna.id))

    @api.post("/colunas/{coluna_id}/mover")
    async def mover_coluna(coluna_id: int, destino: ColunaMover) -> dict:
        """Reordena o quadro pondo a coluna no índice dado."""
        with fabrica_sessao() as sessao:
            try:
                colunas = kanban_service.mover_coluna(
                    sessao, coluna_id, destino.posicao
                )
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return {"itens": [{"id": c.id, "name": c.name} for c in colunas]}

    @api.post("/colunas/{coluna_id}/instalacao")
    async def marcar_instalacao(coluna_id: int, dados: ColunaInstalacao) -> dict:
        """Marca (ou desmarca) a coluna que recebe as obras com data de instalação.

        Ligar já aplica a regra: os cards que tinham data e estavam numa coluna
        anterior andam para esta, na mesma transação. A resposta diz quantos.
        """
        with fabrica_sessao() as sessao:
            try:
                coluna = kanban_service.marcar_instalacao(sessao, coluna_id, dados.ativa)
                movidos = ticket_service.encaminhar_todos(sessao) if dados.ativa else 0
                sessao.commit()
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return {"id": coluna.id, "instalacao": coluna.marca_instalacao, "movidos": movidos}

    @api.delete("/colunas/{coluna_id}")
    async def excluir_coluna(coluna_id: int, destino: int | None = None) -> dict:
        """Exclui a coluna. Com card dentro, exige para onde eles vão."""
        with fabrica_sessao() as sessao:
            try:
                movidos = kanban_service.excluir_coluna(sessao, coluna_id, destino)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return {"id": coluna_id, "movidos": movidos}

    @api.get("/filtros")
    async def filtros(estado: str | None = None) -> dict:
        """Valores que existem no banco para montar os selects do quadro.

        Lista fixa seria dado inventado: instalador que nunca foi importado não
        pode aparecer como opção. Select sem valor nenhum a tela esconde.
        """
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:

            def distintos(coluna, *, respeitar_praca: bool = True) -> list[str]:
                conds = [
                    Ticket.excluido_em.is_(None),
                    coluna.is_not(None),
                    coluna != "",
                ]
                if respeitar_praca and uf is not None:
                    conds.append(Ticket.state == uf)
                consulta = select(coluna).where(*conds).distinct().order_by(coluna)
                return list(sessao.scalars(consulta))

            return {
                # Cadastrados entram mesmo sem card: é deles que o card escolhe.
                "instaladores": instalador_service.opcoes(
                    sessao, distintos(Ticket.installer)
                ),
                "empresas": distintos(Ticket.assignee),
                "categorias": distintos(Ticket.category),
                "torres": distintos(Ticket.tower),
                "estados": distintos(Ticket.state, respeitar_praca=False),
            }

    # --- Instaladores -------------------------------------------------------

    @api.get("/instaladores")
    async def listar_instaladores(estado: str | None = None) -> dict:
        """O cadastro de instaladores, com quantas obras cada um tem nos cards."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            obras = {
                i["nome"]: i["obras"]
                for i in agenda_service.instaladores(sessao, estado=uf)
            }
            return {
                "itens": [
                    {"id": i.id, "nome": i.name, "obras": obras.get(i.name, 0)}
                    for i in instalador_service.listar(sessao)
                ]
            }

    @api.post("/instaladores", status_code=status.HTTP_201_CREATED)
    async def criar_instalador(dados: InstaladorNome) -> dict:
        with fabrica_sessao() as sessao:
            try:
                instalador = instalador_service.criar(sessao, dados.nome)
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return {"id": instalador.id, "nome": instalador.name, "obras": 0}

    @api.delete("/instaladores/{instalador_id}")
    async def remover_instalador(instalador_id: int) -> dict:
        """Tira do cadastro. Os cards com esse nome não mudam."""
        with fabrica_sessao() as sessao:
            try:
                nos_cards = instalador_service.remover(sessao, instalador_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return {"id": instalador_id, "cards_com_o_nome": nos_cards}

    # --- Orçamento por e-mail -----------------------------------------------

    @api.get("/orcamento/perfil")
    async def obter_perfil_orcamento() -> dict:
        return orcamento_service.carregar_perfil(config.caminhos.config)

    @api.put("/orcamento/perfil")
    async def salvar_perfil_orcamento(dados: dict) -> dict:
        return orcamento_service.salvar_perfil(config.caminhos.config, dados)

    @api.get("/tickets/{ticket_id}/orcamento")
    async def montar_orcamento_ticket(
        ticket_id: int,
        modelo: str | None = None,
        telas: int | None = None,
        horas: int = 3,
        horario: str = "09:00",
        para: str = "",
    ) -> dict:
        with fabrica_sessao() as sessao:
            try:
                ticket = ticket_service.obter_ticket(sessao, ticket_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return orcamento_service.montar_orcamento(
                ticket,
                config.caminhos.config,
                modelo=modelo,
                telas=telas,
                horas=horas,
                horario=horario,
                para=para,
            )

    @api.post("/tickets/{ticket_id}/orcamento/abrir-gmail")
    async def abrir_gmail_orcamento(ticket_id: int, dados: dict | None = None) -> dict:
        """Abre a tela de redação do Gmail no navegador padrão do Windows."""
        import webbrowser

        corpo = dados or {}
        url = str(corpo.get("url") or "").strip()
        if not url.startswith("https://mail.google.com/mail/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="URL do Gmail inválida.",
            )
        with fabrica_sessao() as sessao:
            try:
                ticket_service.obter_ticket(sessao, ticket_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
        webbrowser.open(url)
        return {"aberto": True}

    @api.get("/importacoes")
    async def listar_importacoes(estado: str | None = None) -> dict:
        """Importações já feitas, da mais recente para a mais antiga.

        Alimenta o filtro "veio desta importação", que é como se desfaz um
        arquivo inteiro sem precisar achar os cards um a um.
        """
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            linhas = sessao.scalars(
                select(models.Importacao).order_by(models.Importacao.id.desc())
            ).all()
            conds = [
                Ticket.excluido_em.is_(None),
                Ticket.source_import_id.is_not(None),
            ]
            if uf is not None:
                conds.append(Ticket.state == uf)
            vivos = dict(
                sessao.execute(
                    select(Ticket.source_import_id, func.count())
                    .where(*conds)
                    .group_by(Ticket.source_import_id)
                ).all()
            )
            return {
                "itens": [
                    {
                        "id": i.id,
                        "arquivo": i.filename,
                        "quando": i.imported_at.isoformat(),
                        "criados": i.records_count,
                        # Quantos daquela importação ainda estão no quadro: é o
                        # número que some se o usuário mandar tudo para a lixeira.
                        "no_quadro": vivos.get(i.id, 0),
                    }
                    for i in linhas
                ]
            }

    @api.post("/tickets/mover-em-lote")
    async def mover_em_lote(pedido: PedidoMoverLote) -> dict:
        """Leva os cards marcados na tela para uma coluna, todos de uma vez."""
        with fabrica_sessao() as sessao:
            try:
                movidos = ticket_service.mover_em_lote(
                    sessao, pedido.ids, coluna_id=pedido.coluna_id
                )
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return {"movidos": movidos}

    @api.post("/tickets/excluir-em-lote")
    async def excluir_em_lote(
        pedido: PedidoExclusaoLote,
        busca: str | None = None,
        prioridade: str | None = None,
        instalador: str | None = None,
        empresa: str | None = None,
        categoria: str | None = None,
        torre: str | None = None,
        estado: str | None = None,
        importacao: int | None = None,
        de: str | None = None,
        ate: str | None = None,
    ) -> dict:
        """Manda para a lixeira todos os cards que batem no filtro.

        O corpo traz quantos cards o usuário viu na tela. Se o quadro mudou
        desde então, a rota recusa em vez de excluir um conjunto diferente do
        que foi confirmado.
        """
        # Escolha explícita: some exatamente o que foi marcado. Não há o que
        # conferir — o usuário viu card por card.
        if pedido.ids is not None:
            with fabrica_sessao() as sessao:
                excluidos = ticket_service.excluir_em_lote(
                    sessao, [Ticket.id.in_(pedido.ids)]
                )
            return {"excluidos": excluidos}

        extras = _filtros_busca(
            busca,
            prioridade,
            instalador=instalador,
            empresa=empresa,
            categoria=categoria,
            torre=torre,
            estado=estado,
            importacao=importacao,
            de=de,
            ate=ate,
        )
        with fabrica_sessao() as sessao:
            total = ticket_service.contar_vivos_com(sessao, extras)
            if total != pedido.esperado:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"O quadro mudou: agora são {total} card(s), e você "
                        f"confirmou {pedido.esperado}. Confira o filtro e "
                        "tente de novo."
                    ),
                )
            excluidos = ticket_service.excluir_em_lote(sessao, extras)
        return {"excluidos": excluidos}

    # --- Agenda do instalador -----------------------------------------------

    @api.get("/agenda/instaladores")
    async def agenda_instaladores(estado: str | None = None) -> dict:
        """Instaladores com obra registrada, do que tem mais para o que tem menos."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            return {"itens": agenda_service.instaladores(sessao, estado=uf)}

    @api.get("/agenda/empresas")
    async def agenda_empresas(estado: str | None = None) -> dict:
        """Empresas responsáveis que aparecem em alguma obra."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            return {"itens": agenda_service.empresas(sessao, estado=uf)}

    def _semana(
        de: str | None,
        dias: int,
        agrupar: str,
        instalador: str | None,
        empresa: str | None,
        estado: str | None = None,
    ) -> dict:
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            try:
                return agenda_service.semana(
                    sessao,
                    de=_data_filtro(de, "de"),
                    dias=dias,
                    agrupar=agrupar,
                    instalador=instalador,
                    empresa=empresa,
                    estado=uf,
                )
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro

    @api.get("/agenda/semana")
    async def agenda_semana(
        de: str | None = None,
        dias: int = 7,
        agrupar: str = "instalador",
        instalador: str | None = None,
        empresa: str | None = None,
        estado: str | None = None,
    ) -> dict:
        """A semana inteira de uma vez: uma linha por instalador ou empresa."""
        return _semana(de, dias, agrupar, instalador, empresa, estado=estado)

    @api.get("/agenda/texto")
    async def agenda_texto(
        de: str | None = None,
        dias: int = 7,
        agrupar: str = "instalador",
        instalador: str | None = None,
        empresa: str | None = None,
        estado: str | None = None,
    ) -> dict:
        """A mesma semana em texto corrido, pronta para colar e enviar.

        O sistema não envia nada sozinho: não tem e-mail nem WhatsApp, e
        fingir que tem seria pior que não ter. O que ele faz é o preparo.
        """
        dados = _semana(de, dias, agrupar, instalador, empresa, estado=estado)
        return {"texto": agenda_service.texto_da_semana(dados)}

    @api.get("/agenda/datas-no-titulo")
    async def contar_datas_no_titulo(estado: str | None = None) -> dict:
        """Quantos cards sem período têm uma data escrita no próprio título."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            return {"cards": ticket_service.contar_datas_no_titulo(sessao, estado=uf)}

    @api.post("/agenda/datas-no-titulo")
    async def preencher_datas_no_titulo(estado: str | None = None) -> dict:
        """Grava nos cards sem período a data que está escrita no título."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            return {
                "preenchidos": ticket_service.preencher_datas_do_titulo(
                    sessao, estado=uf
                )
            }

    @api.get("/agenda")
    async def agenda(
        instalador: str,
        de: str | None = None,
        ate: str | None = None,
        estado: str | None = None,
    ) -> dict:
        """Dia a dia do instalador: em quais dias há obra registrada e em quais não."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            try:
                return agenda_service.agenda(
                    sessao,
                    instalador=instalador,
                    de=_data_filtro(de, "de"),
                    ate=_data_filtro(ate, "ate"),
                    estado=uf,
                )
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro

    @api.post("/tickets", status_code=status.HTTP_201_CREATED)
    async def criar(dados: TicketCriar) -> dict:
        """Cria um ticket manual. Sem status, nasce na primeira coluna (Backlog)."""
        with fabrica_sessao() as sessao:
            try:
                ticket = ticket_service.criar_ticket(sessao, dados)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return _ticket_json(ticket)

    @api.patch("/tickets/{ticket_id}")
    async def editar(ticket_id: int, dados: TicketEditar) -> dict:
        """Edita os campos enviados de um ticket. Não muda coluna (isso é o arrasto)."""
        with fabrica_sessao() as sessao:
            try:
                ticket = ticket_service.editar_ticket(sessao, ticket_id, dados)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return _ticket_json(ticket)

    @api.delete("/tickets/{ticket_id}")
    async def excluir(ticket_id: int) -> dict:
        """Exclui (soft delete) um ticket. Já excluído responde 409."""
        with fabrica_sessao() as sessao:
            try:
                ticket = ticket_service.excluir_ticket(sessao, ticket_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return {"id": ticket.id, "excluido": True}

    # --- Lixeira ------------------------------------------------------------
    # Excluir um card nunca apagou a linha: só preenche `excluido_em`. Estas
    # rotas são o que torna isso visível e reversível para o usuário.

    def _lixeira_json(ticket: Ticket) -> dict:
        """Card da lixeira: o de sempre, mais quando saiu e de onde saiu."""
        return {
            **_ticket_json(ticket),
            "coluna": ticket.status.name,
            "excluido_em": (
                ticket.excluido_em.isoformat() if ticket.excluido_em else None
            ),
        }

    @api.get("/lixeira")
    async def lixeira(estado: str | None = None) -> dict:
        """Cards excluídos, do mais recente para o mais antigo."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            itens = ticket_service.listar_excluidos(sessao, estado=uf)
            return {
                "total": ticket_service.contar_excluidos(sessao, estado=uf),
                "itens": [_lixeira_json(t) for t in itens],
                "limite": ticket_service.LIMITE_LIXEIRA,
            }

    @api.post("/tickets/{ticket_id}/restaurar")
    async def restaurar(ticket_id: int) -> dict:
        """Devolve um card da lixeira ao quadro, no fim da coluna de origem."""
        with fabrica_sessao() as sessao:
            try:
                ticket = ticket_service.restaurar_ticket(sessao, ticket_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return _ticket_json(ticket)

    @api.delete("/lixeira/{ticket_id}")
    async def apagar_de_vez(ticket_id: int) -> dict:
        """Apaga um card da lixeira em definitivo. Não tem volta."""
        with fabrica_sessao() as sessao:
            try:
                ticket_service.excluir_definitivo(sessao, ticket_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro
            return {"id": ticket_id, "apagado": True}

    @api.delete("/lixeira")
    async def esvaziar(estado: str | None = None) -> dict:
        """Esvazia a lixeira (ou só os cards da praça filtrada), sem volta."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            apagados = ticket_service.esvaziar_lixeira(sessao, estado=uf)
        if apagados:
            log.warning(
                "Lixeira esvaziada (%s): %s card(s) apagados de vez",
                uf or "todas",
                apagados,
            )
        return {"apagados": apagados}

    @api.post("/tickets/{ticket_id}/mover")
    async def mover(ticket_id: int, destino: TicketMover) -> dict:
        """Persiste um arrasto: move o ticket para a coluna e o índice dados."""
        with fabrica_sessao() as sessao:
            try:
                ticket = ticket_service.mover_ticket(
                    sessao,
                    ticket_id,
                    coluna_id=destino.coluna_id,
                    posicao=destino.posicao,
                )
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return _ticket_json(ticket)

    # --- Dashboard ----------------------------------------------------------

    @api.get("/dashboard")
    async def dashboard(estado: str | None = None) -> dict:
        """Indicadores calculados do banco: total, prioridade, coluna, responsável, dia."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            return dashboard_service.resumo(sessao, estado=uf)

    # --- Painel de abertura ----------------------------------------------------

    @api.get("/painel")
    async def painel(estado: str | None = None) -> dict:
        """Indicadores do topo do painel e os alertas, todos do banco."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            return painel_service.visao(sessao, estado=uf)

    @api.get("/painel/dia")
    async def painel_dia(data: str | None = None, estado: str | None = None) -> dict:
        """O que aconteceu num dia: saldo, histórico e instalações."""
        uf = _uf_filtro(estado)
        with fabrica_sessao() as sessao:
            try:
                return painel_service.dia(
                    sessao, _data_filtro(data, "data"), estado=uf
                )
            except DadosInvalidos as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
                ) from erro

    # --- Backup ------------------------------------------------------------

    @api.get("/backups")
    async def backups() -> dict:
        """Cópias de segurança existentes, da mais nova para a mais antiga."""
        return {
            "pasta": str(config.caminhos.backups),
            "itens": backup_service.listar(config),
        }

    @api.post("/backups", status_code=status.HTTP_201_CREATED)
    async def backup_agora() -> dict:
        """Faz uma cópia do banco agora. É o clique de 'fazer backup'."""
        try:
            caminho = backup_service.criar(config)
        except RecursoNaoEncontrado as erro:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
            ) from erro
        except ConfiguracaoInvalida as erro:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(erro)
            ) from erro
        return {"nome": caminho.name, "bytes": caminho.stat().st_size}

    @api.post("/backups/restaurar")
    async def restaurar_backup(pedido: PedidoRestauracao) -> dict:
        """Troca o banco atual pelo conteúdo de uma cópia.

        O estado atual vira uma cópia antes da troca, então restaurar a cópia
        errada ainda tem volta.
        """
        try:
            return backup_service.restaurar(
                config, pedido.nome, engine=fabrica_sessao.kw.get("bind")
            )
        except RecursoNaoEncontrado as erro:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
            ) from erro
        except ConfiguracaoInvalida as erro:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(erro)
            ) from erro

    # --- Assistente de IA ---------------------------------------------------

    @api.get("/ia/estado")
    def ia_estado() -> dict:
        """Diz se o consultor está ligado, com qual motor e qual modelo.

        `local` = roda nesta máquina e nada sai dela; `gemini` = API do Google.
        A tela usa isto para dizer, sem ambiguidade, para onde vão os dados.
        """
        modelo = app.state.modelo_ia
        if config.ia_motor == "local" and hasattr(modelo, "descricao"):
            nome = modelo.descricao()
        else:
            nome = config.gemini_modelo if config.ia_motor == "gemini" else None
        return {
            "habilitada": config.ia_habilitada,
            "motor": config.ia_motor,
            "modelo": nome,
            "pronto": modelo.pronto() if hasattr(modelo, "pronto") else True,
        }

    @api.post("/ia/aquecer")
    def ia_aquecer() -> dict:
        """Carrega o modelo local em segundo plano quando o Consultor abre.

        Só faz algo com o motor local; para o Gemini não há o que aquecer.
        """
        modelo = app.state.modelo_ia
        if config.ia_motor == "local" and hasattr(modelo, "aquecer"):
            if not modelo.pronto():
                modelo.aquecer()
            return {"aquecendo": not modelo.pronto()}
        return {"aquecendo": False}

    # O único caminho que executa o que o Consultor preparou: o clique do
    # usuário. O modelo não tem rota nem ferramenta que chegue aqui; o serviço
    # confere de novo proposta pendente, prazo e coluna de origem do card.
    @api.post("/ia/propostas/{proposta_id}/aprovar")
    def ia_aprovar_proposta(proposta_id: int) -> dict:
        with fabrica_sessao() as sessao:
            try:
                return proposta_service.aprovar(sessao, proposta_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro

    @api.post("/ia/propostas/{proposta_id}/cancelar")
    def ia_cancelar_proposta(proposta_id: int) -> dict:
        with fabrica_sessao() as sessao:
            try:
                return proposta_service.rejeitar(sessao, proposta_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            except OperacaoNaoPermitida as erro:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(erro)
                ) from erro

    # `def`, não `async def`: a resposta do modelo leva segundos (o local, no
    # processador, ainda mais) e, como corrotina, travaria o servidor inteiro
    # enquanto isso. Função comum roda numa thread à parte.
    @api.post("/ia/mensagem")
    def ia_mensagem(entrada: MensagemEntrada) -> dict:
        """Envia uma mensagem ao consultor e devolve a resposta.

        Desligado responde 409. O consultor só consulta — não altera nada.
        """
        if not config.ia_habilitada:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="O consultor está desligado.",
            )
        try:
            conversa_id, resposta, ferramentas_usadas = ia_service.responder(
                app.state.modelo_ia,
                fabrica_sessao,
                entrada.texto,
                entrada.conversa_id,
                estado=entrada.estado,
            )
        except ConfiguracaoInvalida as erro:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(erro)
            ) from erro
        except LimiteIAExcedido as erro:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(erro)
            ) from erro
        except Exception:  # falha da API/rede não vaza detalhe nem segredo
            log.exception("Falha no consultor de IA")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="O consultor não respondeu agora. Tente de novo.",
            )
        return {
            "conversa_id": conversa_id,
            "resposta": resposta,
            "ferramentas": ferramentas_usadas,
        }

    # --- Diário -------------------------------------------------------------

    @api.get("/diario/resumo")
    async def diario_resumo(estado: str | None = None) -> dict:
        """Resumo de Kanban + Agenda para o Painel Geral e contagens por caderno."""
        uf = _uf_filtro(estado)
        modelo = app.state.modelo_ia
        if config.ia_motor == "local" and hasattr(modelo, "descricao"):
            nome_modelo = modelo.descricao()
        else:
            nome_modelo = config.gemini_modelo if config.ia_motor == "gemini" else None
        with fabrica_sessao() as sessao:
            contexto = ia_ferramentas.contexto_operacional(sessao, estado=uf)
            contagens = diario_service.contar_por_caderno(sessao, estado=uf)
            previas = diario_service.previas_por_caderno(sessao, estado=uf)
        return {
            "estado": uf,
            "panorama": contexto["panorama"],
            "hoje": contexto["hoje"],
            "agenda_semana": contexto["agenda_semana"],
            "criticas_abertas": contexto["criticas_abertas"],
            "contagens": contagens,
            "previas": previas,
            "ia": {
                "habilitada": config.ia_habilitada,
                "motor": config.ia_motor,
                "modelo": nome_modelo,
                "pronto": modelo.pronto() if hasattr(modelo, "pronto") else True,
            },
        }

    @api.get("/diario/entradas")
    async def diario_listar(
        caderno: str | None = None,
        estado: str | None = None,
        limite: int = 100,
    ) -> dict:
        uf = _uf_filtro(estado)
        alvo = None
        if caderno and caderno.strip():
            try:
                alvo = CadernoDiario(caderno.strip())
            except ValueError as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Caderno inválido: {caderno!r}.",
                ) from erro
        with fabrica_sessao() as sessao:
            itens = diario_service.listar_entradas(
                sessao, caderno=alvo, estado=uf, limite=limite
            )
            return {"itens": [diario_service.serializar(e) for e in itens]}

    # `def` síncrono (thread pool): no Painel Geral, a inferência local leva
    # segundos e não pode bloquear o event loop do servidor.
    @api.post("/diario/entradas", status_code=status.HTTP_201_CREATED)
    def diario_criar(dados: EntradaDiarioCriar) -> dict:
        with fabrica_sessao() as sessao:
            entrada = diario_service.criar_entrada(
                sessao,
                dados,
                modelo_ia=app.state.modelo_ia,
                config=config,
            )
            return diario_service.serializar(entrada)

    @api.patch("/diario/entradas/{entrada_id}")
    async def diario_editar(entrada_id: int, dados: EntradaDiarioEditar) -> dict:
        with fabrica_sessao() as sessao:
            try:
                entrada = diario_service.editar_entrada(sessao, entrada_id, dados)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return diario_service.serializar(entrada)

    @api.delete("/diario/entradas/{entrada_id}")
    async def diario_excluir(entrada_id: int) -> dict:
        with fabrica_sessao() as sessao:
            try:
                diario_service.excluir_entrada(sessao, entrada_id)
            except RecursoNaoEncontrado as erro:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(erro)
                ) from erro
            return {"id": entrada_id, "excluido": True}

    app.include_router(api)

    @app.get("/", response_class=HTMLResponse)
    async def pagina_inicial(k: str | None = Query(default=None)) -> HTMLResponse:
        if not seguranca.confere(token, k):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Abra a aplicação pelo atalho do AI Demand Manager.",
            )
        # O token entra na página num <meta>; o JavaScript o lê de lá e o envia
        # no cabeçalho de cada chamada.
        html = index.read_text(encoding="utf-8").replace(MARCADOR_TOKEN, token)
        return HTMLResponse(html)

    app.mount("/assets", StaticFiles(directory=frontend), name="assets")

    log.info("Aplicação montada. Frontend em %s", frontend)
    return app
