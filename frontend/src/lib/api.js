// Toda chamada à API local leva o token desta execução no cabeçalho. O token
// vem na página que o servidor entregou e nunca sai daqui: não vai para a URL,
// não entra em log e não aparece em mensagem de erro.

const TOKEN = document
  .querySelector('meta[name="aidm-token"]')
  ?.getAttribute("content");

/** Chama a API local. Lança com a mensagem do servidor quando ele recusa. */
export async function api(caminho, opcoes = {}) {
  const resposta = await fetch(`/api${caminho}`, {
    ...opcoes,
    headers: {
      "X-AIDM-Token": TOKEN ?? "",
      ...(opcoes.body ? { "Content-Type": "application/json" } : {}),
      ...(opcoes.headers ?? {}),
    },
  });

  if (!resposta.ok) {
    let detalhe = `${resposta.status}`;
    try {
      const corpo = await resposta.json();
      if (typeof corpo?.detail === "string") {
        detalhe = corpo.detail;
      } else if (corpo?.detail) {
        // 422 do Pydantic traz uma lista de erros; mostra de forma legível.
        detalhe = JSON.stringify(corpo.detail);
      }
    } catch {
      // Resposta sem JSON: o status já diz o suficiente.
    }
    throw new Error(detalhe);
  }

  return resposta.json();
}

/** Atalho para POST com corpo JSON. */
export function postar(caminho, corpo) {
  return api(caminho, { method: "POST", body: JSON.stringify(corpo) });
}

/** Atalho para PATCH com corpo JSON. */
export function corrigir(caminho, corpo) {
  return api(caminho, { method: "PATCH", body: JSON.stringify(corpo) });
}

/** Atalho para DELETE. */
export function apagar(caminho) {
  return api(caminho, { method: "DELETE" });
}

/** Query string a partir de um objeto, pulando vazio e nulo. */
export function consulta(campos) {
  const p = new URLSearchParams();
  for (const [chave, valor] of Object.entries(campos)) {
    if (valor !== null && valor !== undefined && `${valor}`.trim() !== "") {
      p.set(chave, `${valor}`.trim());
    }
  }
  const texto = p.toString();
  return texto ? `?${texto}` : "";
}
