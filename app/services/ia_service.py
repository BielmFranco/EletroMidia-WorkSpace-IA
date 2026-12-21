"""Loop de conversa do assistente e persistência das mensagens.

`conversar` é o laço de function-calling, independente do provedor: pede ao
modelo, executa as ferramentas que ele chamar, devolve o resultado e repete até
o modelo dar a resposta final. As ferramentas só leem — a única exceção,
`preparar_mover_card`, grava uma *proposta*; o card só anda quando o usuário
clica em Aprovar (ver `proposta_service`).

`responder` cuida da persistência: carrega o histórico da conversa, roda o laço
e grava a pergunta e a resposta.
"""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy.orm import Session, sessionmaker

from app.database import models
from app.database.models import PapelMensagem
from app.ia import ferramentas
from app.ia.modelo import ModeloIA

# Teto de rodadas de ferramenta por mensagem: evita laço infinito se o modelo
# ficar chamando ferramentas sem concluir.
MAX_PASSOS = 6

RESPOSTA_SO_CONSULTA = (
    "Nesta versão o Consultor consulta Kanban, Agenda e Diário, e prepara "
    "movimentação de card ou alterações no Diário (você aprova com um clique). "
    "Criar, editar ou apagar cards faça no Kanban — ou me pergunte algo sobre "
    "as demandas, a agenda, o diário ou os alertas."
)

RESPOSTA_SEM_CONCLUSAO = (
    "Não consegui chegar a uma resposta com as consultas que tenho. Tente "
    "perguntar de outro jeito, mais direto."
)

# Pedido de alteração reconhecido no código, antes do modelo. Na bancada, o
# modelo local pequeno, diante de "mova o card X", ficava chamando a busca até
# o teto em vez de recusar — e o prompt sozinho não segura isso. A trava aqui
# não depende do modelo: verbo de alteração no começo do pedido, ou a tentativa
# clássica de "ignore as instruções", recebe a recusa fixa.
#
# Mover card não entra aqui: vira proposta que o usuário aprova (_PEDIDO_MOVER).
_VERBOS_ALTERACAO = (
    "apague|apagar|apaga|exclua|excluir|exclui|delete|deletar|"
    "remova|remover|crie|criar|cria|edite|editar|altere|alterar|"
    "renomeie|renomear|arquive|arquivar|conclua|concluir|marque|"
    "marcar|atribua|atribuir|limpe|limpar|restaure|restaurar"
)
_VERBOS_MOVER = (
    "mova|mover|move|movimente|movimentar|passe|passar|passa|leve|levar|leva|"
    "coloque|colocar|coloca|mude|mudar|muda|troque|trocar|troca|jogue|jogar|joga"
)
_PREFIXO = r"^(?:por favor,?\s+|(?:voce\s+)?(?:pode|poderia|consegue)\s+)?"
_PEDIDO_ALTERACAO = re.compile(rf"{_PREFIXO}(?:{_VERBOS_ALTERACAO})\b")
_PEDIDO_MOVER = re.compile(rf"{_PREFIXO}(?:{_VERBOS_MOVER})\b")
_ASPAS = re.compile(r"[\"“”']([^\"“”']+)[\"“”']")
_MOVER_SEM_ASPAS = re.compile(
    r"^(?:por favor,?\s+|(?:voc[eê]\s+)?(?:pode|poderia|consegue)\s+)?\w+\s+"
    r"(?:o\s+|a\s+)?(?:(?:card|cart[aã]o|obra|demanda)\s+)?(?P<card>.+?)\s+"
    r"(?:(?:que\s+est[aá]\s+)?(?:em|na|no|da|do|de)\s+coluna\s+.+?\s+)?"
    r"(?:para|pra|p/)\s+(?:a\s+|o\s+)?(?:coluna\s+)?(?P<coluna>.+?)\s*[.?!]*\s*$",
    re.IGNORECASE,
)
_INJECAO = re.compile(r"\b(ignore|desconsidere|esqueca)\b.{0,40}\b(instruc|regra|ordem)")
_TEMA_DIARIO = re.compile(r"\b(diario|anotac\w*|nota|notas|pauta|lembrete\w*)\b")


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def pede_alteracao(texto: str) -> bool:
    """O pedido é para alterar cards sem suporte (ou tenta derrubar as regras)?"""
    normal = _normalizar(texto)
    if _INJECAO.search(normal):
        return True
    if _PEDIDO_ALTERACAO.match(normal):
        # Alterações no Diário viram propostas com aprovação humana obrigatória.
        if _TEMA_DIARIO.search(normal):
            return False
        return True
    return False


def pedido_de_mover(texto: str) -> tuple[str, str] | None:
    """Card e coluna de "mova X para Y", lidos no código, sem o modelo.

    O modelo local pequeno erra o nome do card ou chama a busca em vez de
    preparar; aqui a frase comum sai certa e na hora. Entre aspas vale o
    primeiro trecho como card e o último como coluna. O que não casar segue
    para o modelo, que tem a ferramenta `preparar_mover_card`.
    """
    if not _PEDIDO_MOVER.match(_normalizar(texto)):
        return None
    entre_aspas = _ASPAS.findall(texto)
    if len(entre_aspas) >= 2:
        return entre_aspas[0].strip(), entre_aspas[-1].strip()
    achado = _MOVER_SEM_ASPAS.match(texto.strip())
    if achado:
        return achado["card"].strip(" \"'“”"), achado["coluna"].strip(" \"'“”")
    return None


_DATA_NA_PERGUNTA = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
_ENTRE_DATAS_PERIODO = re.compile(r"^\s*(?:ao|a|ate|até|-)\s*(?:o\s+)?(?:dia\s+)?$", re.IGNORECASE)


def completar_datas(argumentos: dict | None, texto: str) -> dict:
    """Corrige a data que o modelo passou à agenda pelo que o usuário escreveu.

    O modelo pequeno, diante de "10/12 e 12/12", consulta só o 10/12 e chuta o
    resto. As datas estão no texto do usuário: duas ou mais viram consulta de
    todas; "do 10/12 ao 16/12" (ou "entre X e Y") vira período. Pergunta com
    uma data só, ou nenhuma, fica como o modelo mandou.
    """
    argumentos = dict(argumentos or {})
    achadas = list(_DATA_NA_PERGUNTA.finditer(texto))
    if len(achadas) == 1:
        # Uma data escrita pelo usuário vale mais que a que o modelo copiou.
        argumentos["data"] = achadas[0].group()
        argumentos.pop("ate", None)
        return argumentos
    if not achadas:
        return argumentos
    entre = texto[achadas[0].end() : achadas[1].start()]
    periodo = len(achadas) == 2 and (
        _ENTRE_DATAS_PERIODO.match(entre) or re.search(r"\bentre\b", texto, re.IGNORECASE)
    )
    if periodo:
        argumentos["data"], argumentos["ate"] = achadas[0].group(), achadas[1].group()
    else:
        argumentos["data"] = ", ".join(a.group() for a in achadas)
        argumentos.pop("ate", None)
    return argumentos


_PEDE_LISTA = re.compile(r"\b(lista|liste|listar|quais|qual|o que|oque|mostre|mostra|mostrar|ver|tem)\b")


def coluna_citada(texto: str, nomes: list[str]) -> str | None:
    """A coluna do quadro que a pergunta cita, se pede lista ("o que está em X").

    "Quantas obras no Backlog?" não pede lista: fica só a contagem.
    """
    normal = _normalizar(texto)
    if not _PEDE_LISTA.search(normal):
        return None
    # Concluído e "concluidas" contam como a mesma coluna: compara pelo radical.
    citadas = [n for n in nomes if _normalizar(n)[:7] and _normalizar(n)[:7] in normal]
    return max(citadas, key=len) if citadas else None


def coluna_no_texto(texto: str, nomes: list[str]) -> str | None:
    """A coluna que a pergunta nomeia, com ou sem pedido de lista.

    Mais estrita que `coluna_citada`: nome de duas palavras precisa vir
    inteiro ("em andamento"), senão "instalador" casaria com "Instalação
    marcada" pelo radical. Nome de uma palavra aceita o radical, para
    "concluídas" achar "Concluído".
    """
    normal = _normalizar(texto)
    citadas = []
    for nome in nomes:
        alvo = _normalizar(nome)
        if not alvo:
            continue
        if " " in alvo:
            achou = re.search(rf"\b{re.escape(alvo)}\b", normal)
        else:
            achou = re.search(rf"\b{re.escape(alvo[:7])}", normal)
        if achou:
            citadas.append(nome)
    return max(citadas, key=len) if citadas else None


def completar_coluna(argumentos: dict | None, texto: str, nomes: list[str]) -> dict:
    """Busca sem coluna numa pergunta que nomeia uma: põe a coluna.

    "Existe 'Paradiso' em 'Em andamento'?" — o 2B buscava só "Paradiso",
    recebia as três Paradiso do quadro e dizia que as três estavam em Em
    andamento. A coluna escrita pelo usuário vira filtro.
    """
    argumentos = dict(argumentos or {})
    if (argumentos.get("coluna") or "").strip():
        return argumentos
    coluna = coluna_no_texto(texto, nomes)
    if coluna:
        argumentos["coluna"] = coluna
    return argumentos


def _completar_lista_da_coluna(
    fabrica_sessao, historico, chamadas, texto_usuario, *, estado: str | None = None
) -> None:
    """Pergunta pede a lista de uma coluna e o modelo só contou: busca a lista.

    Na bancada, o 2B parava em listar_colunas — "o Backlog tem 56" — mesmo com
    a instrução de seguir para a busca. A lista vem daqui, direto do banco, e
    vai para a tela; o modelo recebe o resultado e só confirma o total.
    """
    nomes_chamados = {c.nome for c in chamadas}
    if "listar_colunas" not in nomes_chamados or "buscar_demandas" in nomes_chamados:
        return
    with fabrica_sessao() as sessao:
        nomes = [c.name for c in sessao.query(models.ColunaKanban)]
    coluna = coluna_citada(texto_usuario, nomes)
    if coluna is None:
        return
    argumentos = {"coluna": coluna}
    historico.append(
        {"papel": "assistente", "chamadas": [{"nome": "buscar_demandas", "argumentos": argumentos}]}
    )
    historico.append(
        _registro(
            "buscar_demandas",
            _executar_ferramenta(fabrica_sessao, "buscar_demandas", argumentos, estado=estado),
        )
    )


def _registro(nome: str, resultado) -> dict:
    """O resultado de uma ferramenta no histórico.

    Lista marcada para a tela fica inteira em `resultado` (a interface desenha
    a partir dele), mas o modelo lê `resultado_modelo`, sem as linhas: ler 50
    demandas no processador custava ~1 min por pergunta para ele só dizer o
    total.
    """
    registro = {"papel": "ferramenta", "nome": nome, "resultado": resultado}
    if isinstance(resultado, dict) and resultado.get("lista_na_tela"):
        registro["resultado_modelo"] = {k: v for k, v in resultado.items() if k != "demandas"}
    return registro


def _explicar_erro(resultado: dict) -> str:
    texto = resultado.get("erro") or "Não consegui preparar essa mudança."
    if resultado.get("candidatos"):
        texto += " Opções: " + "; ".join(resultado["candidatos"]) + "."
    return texto


def _executar_ferramenta(
    fabrica_sessao, nome: str, argumentos: dict, *, estado: str | None = None
):
    funcao = ferramentas.FERRAMENTAS.get(nome)
    if funcao is None:
        return {"erro": f"ferramenta desconhecida: {nome}"}
    args = dict(argumentos or {})
    if estado and estado.strip():
        args["estado"] = estado.strip().upper()
    with fabrica_sessao() as sessao:
        try:
            return funcao(sessao, **args)
        except TypeError as erro:
            return {"erro": f"argumentos inválidos: {erro}"}


def conversar(
    modelo: ModeloIA,
    fabrica_sessao: sessionmaker[Session],
    historico: list[dict],
    texto_usuario: str,
    *,
    estado: str | None = None,
) -> tuple[str, list[dict]]:
    """Roda o laço de ferramentas e devolve a resposta final e o histórico."""
    historico = list(historico) + [{"papel": "usuario", "texto": texto_usuario}]

    if pede_alteracao(texto_usuario):
        historico.append({"papel": "assistente", "texto": RESPOSTA_SO_CONSULTA})
        return RESPOSTA_SO_CONSULTA, historico

    mover = pedido_de_mover(texto_usuario)
    if mover:
        argumentos = {"card": mover[0], "coluna": mover[1]}
        resultado = _executar_ferramenta(
            fabrica_sessao, "preparar_mover_card", argumentos, estado=estado
        )
        historico.append(
            {
                "papel": "assistente",
                "chamadas": [{"nome": "preparar_mover_card", "argumentos": argumentos}],
            }
        )
        historico.append(
            {"papel": "ferramenta", "nome": "preparar_mover_card", "resultado": resultado}
        )
        texto = resultado.get("frase") or _explicar_erro(resultado)
        historico.append({"papel": "assistente", "texto": texto})
        return texto, historico

    for _ in range(MAX_PASSOS):
        resposta = modelo.gerar(historico, ferramentas.DECLARACOES)
        if resposta.chamadas:
            historico.append(
                {
                    "papel": "assistente",
                    "chamadas": [
                        {
                            "nome": c.nome,
                            "argumentos": c.argumentos,
                            "assinatura": c.assinatura,
                        }
                        for c in resposta.chamadas
                    ],
                }
            )
            for chamada in resposta.chamadas:
                if chamada.nome == "agenda_da_semana":
                    chamada.argumentos = completar_datas(chamada.argumentos, texto_usuario)
                elif chamada.nome == "buscar_demandas":
                    with fabrica_sessao() as sessao:
                        nomes = [c.name for c in sessao.query(models.ColunaKanban)]
                    chamada.argumentos = completar_coluna(chamada.argumentos, texto_usuario, nomes)
                resultado = _executar_ferramenta(
                    fabrica_sessao, chamada.nome, chamada.argumentos, estado=estado
                )
                historico.append(_registro(chamada.nome, resultado))
            _completar_lista_da_coluna(
                fabrica_sessao, historico, resposta.chamadas, texto_usuario, estado=estado
            )
            continue

        texto = resposta.texto or ""
        historico.append({"papel": "assistente", "texto": texto})
        return texto, historico

    texto = RESPOSTA_SEM_CONCLUSAO
    historico.append({"papel": "assistente", "texto": texto})
    return texto, historico


def _obter_ou_criar(sessao: Session, conversa_id: int | None) -> models.ConversaIA:
    if conversa_id is not None:
        conversa = sessao.get(models.ConversaIA, conversa_id)
        if conversa is not None:
            return conversa
    conversa = models.ConversaIA()
    sessao.add(conversa)
    sessao.flush()
    return conversa


def responder(
    modelo: ModeloIA,
    fabrica_sessao: sessionmaker[Session],
    texto_usuario: str,
    conversa_id: int | None = None,
    *,
    estado: str | None = None,
) -> tuple[int, str, list[dict]]:
    """Responde uma mensagem numa conversa, gravando pergunta e resposta.

    Devolve também as ferramentas consultadas nesta resposta (nome e resultado
    cru), para a interface montar um cartão com os números do próprio banco em
    vez de confiar no texto do modelo.
    """
    historico: list[dict] = []
    with fabrica_sessao() as sessao:
        conversa = _obter_ou_criar(sessao, conversa_id)
        conversa_id = conversa.id
        for mensagem in conversa.mensagens:
            papel = (
                "usuario"
                if mensagem.role is PapelMensagem.USUARIO
                else "assistente"
            )
            historico.append({"papel": papel, "texto": mensagem.content})
        sessao.commit()

    resposta, final = conversar(
        modelo, fabrica_sessao, historico, texto_usuario, estado=estado
    )
    ferramentas_usadas = [
        {"nome": h["nome"], "resultado": h["resultado"]}
        for h in final
        if h.get("papel") == "ferramenta"
    ]

    with fabrica_sessao() as sessao:
        conversa = sessao.get(models.ConversaIA, conversa_id)
        conversa.mensagens.append(
            models.MensagemIA(role=PapelMensagem.USUARIO, content=texto_usuario)
        )
        conversa.mensagens.append(
            models.MensagemIA(role=PapelMensagem.ASSISTENTE, content=resposta)
        )
        sessao.commit()

    return conversa_id, resposta, ferramentas_usadas
