import { beforeEach, describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/svelte";
import { fireEvent } from "@testing-library/dom";
import { flushSync } from "svelte";

import CentralAcessibilidade from "./CentralAcessibilidade.svelte";
import {
  aplicar,
  normalizar,
  preferencias,
  restaurarPadrao,
  PADRAO,
} from "../lib/preferencias.svelte.js";

const raiz = document.documentElement;

beforeEach(() => {
  restaurarPadrao();
  flushSync();
});

describe("preferências", () => {
  // O localStorage é texto que qualquer um pode editar: valor fora do
  // esperado não pode quebrar a tela nem deixá-la ilegível.
  it("valor estranho do armazenamento volta ao padrão ou ao limite", () => {
    expect(normalizar({ tema: "roxo", brilho: 10, opacidade: 500, fonte: "gigante" })).toEqual({
      tema: "escuro",
      brilho: 80,
      opacidade: 100,
      fonte: "padrao",
    });
    expect(normalizar(null)).toEqual({ ...PADRAO });
  });

  it("vira tokens no <html>", () => {
    aplicar({ tema: "claro", brilho: 90, opacidade: 70, fonte: "grande" }, raiz);

    expect(raiz.dataset.tema).toBe("claro");
    expect(raiz.style.getPropertyValue("--filtro")).toBe("brightness(0.9)");
    expect(raiz.style.getPropertyValue("--alfa-painel")).toBe("0.7");
    expect(raiz.style.getPropertyValue("--zoom")).toBe("1.12");
  });

  // Filtro no <html> custa desenho: quem não mexeu no brilho não paga.
  it("brilho 100% não aplica filtro", () => {
    aplicar({ ...PADRAO }, raiz);

    expect(raiz.style.getPropertyValue("--filtro")).toBe("none");
  });

  it("fica salvo e sobrevive a fechar o app", () => {
    preferencias.tema = "claro";
    flushSync();

    expect(JSON.parse(localStorage.getItem("aidm.preferencias")).tema).toBe("claro");
  });
});

describe("central de acessibilidade", () => {
  it("abre pelo ícone do cabeçalho e fecha no Esc", async () => {
    render(CentralAcessibilidade);
    const botao = screen.getByRole("button", { name: "Acessibilidade e aparência" });

    await fireEvent.click(botao);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(botao).toHaveAttribute("aria-expanded", "true");

    await fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("trocar o tema muda a interface inteira na hora", async () => {
    render(CentralAcessibilidade);
    await fireEvent.click(screen.getByRole("button", { name: "Acessibilidade e aparência" }));

    await fireEvent.click(screen.getByRole("button", { name: /Claro/ }));
    flushSync();

    expect(raiz.dataset.tema).toBe("claro");
  });

  it("tamanho da fonte tem os quatro níveis pedidos", async () => {
    render(CentralAcessibilidade);
    await fireEvent.click(screen.getByRole("button", { name: "Acessibilidade e aparência" }));

    for (const nivel of ["Pequena", "Padrão", "Grande", "Muito grande"]) {
      expect(screen.getByRole("button", { name: new RegExp(`${nivel}$`) })).toBeInTheDocument();
    }
  });

  it("restaurar padrão desfaz tudo e só fica ativo quando há o que desfazer", async () => {
    render(CentralAcessibilidade);
    await fireEvent.click(screen.getByRole("button", { name: "Acessibilidade e aparência" }));
    const restaurar = screen.getByRole("button", { name: "Restaurar padrão" });
    expect(restaurar).toBeDisabled();

    await fireEvent.click(screen.getByRole("button", { name: /Claro/ }));
    await fireEvent.click(screen.getByRole("button", { name: /Muito grande$/ }));
    expect(restaurar).toBeEnabled();

    await fireEvent.click(restaurar);
    flushSync();

    expect({ ...preferencias }).toEqual({ ...PADRAO });
    expect(raiz.dataset.tema).toBe("escuro");
  });
});
