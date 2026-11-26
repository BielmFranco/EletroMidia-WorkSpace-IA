import { describe, expect, it } from "vitest";

import { markdownSeguro } from "./markdown.js";

// A resposta do assistente é dado não confiável: ela sai de um modelo que leu
// texto de planilha. Estes testes existem para o escape nunca sair do caminho.
describe("markdown seguro", () => {
  it("escapa HTML antes de qualquer tag entrar", () => {
    const saida = markdownSeguro('<img src=x onerror="alert(1)">');
    expect(saida).not.toContain("<img");
    expect(saida).toContain("&lt;img");
  });

  it("não deixa o texto fechar a tag que o envolve", () => {
    expect(markdownSeguro("</p><script>mal()</script>")).not.toContain("<script");
  });

  it("negrito e código viram tag", () => {
    expect(markdownSeguro("**forte**")).toContain("<strong>forte</strong>");
    expect(markdownSeguro("`codigo`")).toContain("<code>codigo</code>");
  });

  it("lista com traço vira ul", () => {
    const saida = markdownSeguro("- um\n- dois");
    expect(saida).toContain("<ul>");
    expect(saida).toContain("<li>um</li>");
    expect(saida).toContain("</ul>");
  });

  it("lista numerada vira ol", () => {
    expect(markdownSeguro("1. um\n2. dois")).toContain("<ol>");
  });

  it("título vira parágrafo marcado, não heading solto", () => {
    expect(markdownSeguro("## Resumo")).toContain('<p class="md-titulo">Resumo</p>');
  });

  it("texto vazio não quebra", () => {
    expect(markdownSeguro("")).toBe("");
    expect(markdownSeguro(null)).toBe("");
  });
});
