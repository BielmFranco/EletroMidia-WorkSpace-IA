// Markdown seguro para a resposta do modelo.
//
// A resposta do assistente é dado não confiável: ela sai de um modelo que leu
// texto de planilha. Por isso o texto é escapado ANTES de qualquer tag entrar,
// e só então um subconjunto conhecido (negrito, código, listas, título) vira
// HTML. Nunca se interpola HTML cru vindo do modelo.

function escaparHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// Trechos em linha: `código` e **negrito**. Recebe texto JÁ escapado.
function formatarInline(s) {
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

export function markdownSeguro(texto) {
  const linhas = escaparHtml(texto ?? "").split(/\r?\n/);
  const partes = [];
  let lista = null; // "ul" | "ol" | null
  const fecharLista = () => {
    if (lista) {
      partes.push(`</${lista}>`);
      lista = null;
    }
  };

  for (const bruta of linhas) {
    const linha = bruta.trimEnd();
    let m;
    if ((m = linha.match(/^\s*[-*]\s+(.*)$/))) {
      if (lista !== "ul") {
        fecharLista();
        partes.push("<ul>");
        lista = "ul";
      }
      partes.push(`<li>${formatarInline(m[1])}</li>`);
    } else if ((m = linha.match(/^\s*\d+\.\s+(.*)$/))) {
      if (lista !== "ol") {
        fecharLista();
        partes.push("<ol>");
        lista = "ol";
      }
      partes.push(`<li>${formatarInline(m[1])}</li>`);
    } else if ((m = linha.match(/^\s*#{1,3}\s+(.*)$/))) {
      fecharLista();
      partes.push(`<p class="md-titulo">${formatarInline(m[1])}</p>`);
    } else if (linha.trim() === "") {
      fecharLista();
    } else {
      fecharLista();
      partes.push(`<p>${formatarInline(linha)}</p>`);
    }
  }
  fecharLista();
  return partes.join("");
}
