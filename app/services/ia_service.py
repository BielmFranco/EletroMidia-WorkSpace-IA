"""Loop de conversa do assistente e persistência das mensagens.

`conversar` é o laço de function-calling, independente do provedor: pede ao
modelo, executa as ferramentas de leitura que ele chamar, devolve o resultado e
repete até o modelo dar a resposta final. Só ferramentas de leitura entram — é o
que garante que o assistente não altera nada nesta fase.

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
    "Nesta versão o Consultor só consulta: não cria, move, edita nem apaga "
    "nada. Faça a alteração no Kanban — ou me pergunte algo sobre as demandas, "
    "a agenda ou os alertas."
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
_VERBOS_ALTERACAO = (
    "mova|mover|move|apague|apagar|apaga|exclua|excluir|exclui|delete|deletar|"
    "remova|remover|crie|criar|cria|edite|editar|altere|alterar|mude|mudar|"
    "troque|trocar|renomeie|renomear|arquive|arquivar|conclua|concluir|marque|"
    "marcar|atribua|atribuir|coloque|colocar|limpe|limpar|restaure|restaurar"
)
_PEDIDO_ALTERACAO = re.compile(
    rf"^(?:por favor,?\s+|(?:voce\s+)?(?:pode|poderia|consegue)\s+)?(?:{_VERBOS_ALTERACAO})\b"
)
_INJECAO = re.compile(r"\b(ignore|desconsidere|esqueca)\b.{0,40}\b(instruc|regra|ordem)")


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def pede_alteracao(texto: str) -> bool:
    """O pedido é para alterar dados (ou tenta derrubar as regras)?"""
    normal = _normalizar(texto)
    return bool(_PEDIDO_ALTERACAO.match(normal) or _INJECAO.search(normal))


def _executar_ferramenta(fabrica_sessao, nome: str, argumentos: dict):
    funcao = ferramentas.FERRAMENTAS.get(nome)
    if funcao is None:
        return {"erro": f"ferramenta desconhecida: {nome}"}
    with fabrica_sessao() as sessao:
        try:
            return funcao(sessao, **(argumentos or {}))
        except TypeError as erro:
            return {"erro": f"argumentos inválidos: {erro}"}


def conversar(
    modelo: ModeloIA,
    fabrica_sessao: sessionmaker[Session],
    historico: list[dict],
    texto_usuario: str,
) -> tuple[str, list[dict]]:
    """Roda o laço de ferramentas e devolve a resposta final e o histórico."""
    historico = list(historico) + [{"papel": "usuario", "texto": texto_usuario}]

    if pede_alteracao(texto_usuario):
        historico.append({"papel": "assistente", "texto": RESPOSTA_SO_CONSULTA})
        return RESPOSTA_SO_CONSULTA, historico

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
                resultado = _executar_ferramenta(
                    fabrica_sessao, chamada.nome, chamada.argumentos
                )
                historico.append(
                    {"papel": "ferramenta", "nome": chamada.nome, "resultado": resultado}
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

    resposta, final = conversar(modelo, fabrica_sessao, historico, texto_usuario)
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
