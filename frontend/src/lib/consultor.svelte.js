import { postar } from "./api.js";
import { app } from "./estado.svelte.js";

// A conversa do Consultor mora aqui, fora da tela. Antes ela vivia dentro do
// componente: trocar de aba no meio de uma resposta desmontava a tela, a
// resposta chegava para ninguém e, de volta, a conversa tinha sumido — parecia
// que o Consultor tinha parado. Aqui o pedido termina mesmo com outra aba
// aberta, e a resposta está lá quando o usuário volta.

export const chat = $state({
  turnos: [],
  conversa: null,
  ocupado: false,
  erro: "",
  texto: "", // o rascunho também sobrevive à troca de aba
});

/** A proposta que a ferramenta de preparo devolveu nesta resposta, se houve. */
function propostaDe(ferramentas) {
  const achada = ferramentas?.find((f) => f.nome === "preparar_mover_card")?.resultado?.proposta;
  return achada ? { ...achada, estado: "pendente", aviso: "" } : null;
}

export async function enviarPergunta(mensagem) {
  const pergunta = (mensagem ?? chat.texto).trim();
  if (!pergunta || chat.ocupado) return false;
  chat.ocupado = true;
  chat.erro = "";
  chat.texto = "";
  chat.turnos.push({ papel: "usuario", texto: pergunta }, { papel: "assistente", pendente: true });
  const indice = chat.turnos.length - 1;

  try {
    const corpo = { texto: pergunta };
    if (chat.conversa) corpo.conversa_id = chat.conversa;
    if (app.praca) corpo.estado = app.praca;
    const dados = await postar("/ia/mensagem", corpo);
    chat.conversa = dados.conversa_id;
    const ferramentas = dados.ferramentas ?? [];
    chat.turnos[indice] = {
      papel: "assistente",
      texto: dados.resposta || "",
      ferramentas,
      proposta: propostaDe(ferramentas),
    };
  } catch (falha) {
    // Tira o turno vazio: deixar as reticências na tela daria a impressão
    // de que a resposta ainda está vindo.
    chat.turnos.splice(indice, 1);
    chat.erro = `Não foi possível responder: ${falha.message}`;
  } finally {
    chat.ocupado = false;
  }
  return true;
}

/** Aprovar ou cancelar: só o clique chega à rota que executa. */
export async function decidir(turno, aprovar) {
  const proposta = turno.proposta;
  if (!proposta || proposta.estado !== "pendente") return;
  proposta.estado = "enviando";
  try {
    await postar(`/ia/propostas/${proposta.id}/${aprovar ? "aprovar" : "cancelar"}`, {});
    proposta.estado = aprovar ? "executada" : "cancelada";
  } catch (falha) {
    proposta.estado = "falhou";
    proposta.aviso = falha.message;
  }
}

export function novaConversa() {
  chat.turnos = [];
  chat.conversa = null;
  chat.erro = "";
}
