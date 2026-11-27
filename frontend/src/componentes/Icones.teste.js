import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/svelte";

import IconePrioridade from "./IconePrioridade.svelte";
import IconeStatus from "./IconeStatus.svelte";

describe("ícone de prioridade", () => {
  // O ícone troca a etiqueta escrita por barras. O nome da prioridade tem de
  // continuar no DOM, senão quem usa leitor de tela perde a informação.
  it("diz o nome da prioridade, mesmo sem mostrá-lo", () => {
    render(IconePrioridade, { prioridade: "alta" });

    expect(screen.getByText("Alta")).toBeInTheDocument();
    expect(screen.getByTitle("Prioridade: Alta")).toBeInTheDocument();
  });

  it("acende uma barra por nível", () => {
    for (const [prioridade, acesas] of [["baixa", 1], ["media", 2], ["alta", 3]]) {
      const { container, unmount } = render(IconePrioridade, { prioridade });
      expect(container.querySelectorAll(".barra.acesa")).toHaveLength(acesas);
      unmount();
    }
  });

  // A crítica é a única com cor: troca as barras pelo quadrado com "!".
  it("crítica vira o quadrado de urgência, sem barras", () => {
    const { container } = render(IconePrioridade, { prioridade: "critica" });

    expect(container.querySelector(".urgente")).not.toBeNull();
    expect(container.querySelectorAll(".barra")).toHaveLength(0);
  });
});

describe("ícone de status da coluna", () => {
  // A regra é a do backend: a ÚLTIMA coluna conclui. O ícone é o único aviso
  // visível disso no quadro, então errar aqui esconde o cálculo de lead time.
  it("a última coluna é a que conclui", () => {
    render(IconeStatus, { indice: 3, total: 4 });

    expect(screen.getByRole("img", { name: /coluna que conclui/i })).toBeInTheDocument();
  });

  it("a primeira é a de entrada, e as do meio estão em andamento", () => {
    const { unmount } = render(IconeStatus, { indice: 0, total: 4 });
    expect(screen.getByRole("img", { name: "Coluna de entrada" })).toBeInTheDocument();
    unmount();

    render(IconeStatus, { indice: 1, total: 4 });
    expect(screen.getByRole("img", { name: "Coluna em andamento" })).toBeInTheDocument();
  });

  // Quadro de uma coluna só: ela é a primeira e a última ao mesmo tempo, e a
  // regra do backend diz que ela conclui.
  it("coluna única conclui", () => {
    render(IconeStatus, { indice: 0, total: 1 });

    expect(screen.getByRole("img", { name: /coluna que conclui/i })).toBeInTheDocument();
  });

  it("a pizza cresce conforme a coluna avança", () => {
    const tamanho = (indice) => {
      const { container, unmount } = render(IconeStatus, { indice, total: 5 });
      const traco = Number(container.querySelector(".pizza").getAttribute("stroke-dasharray").split(" ")[0]);
      unmount();
      return traco;
    };

    expect(tamanho(1)).toBeLessThan(tamanho(2));
    expect(tamanho(2)).toBeLessThan(tamanho(3));
  });
});
