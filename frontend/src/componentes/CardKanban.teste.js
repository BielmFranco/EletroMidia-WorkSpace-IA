import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/svelte";
import { fireEvent } from "@testing-library/dom";

import CardKanban from "./CardKanban.svelte";

const TICKET = {
  id: 7,
  title: "Residencial Horizonte",
  priority: "alta",
  assignee: "ELEVADORES ACTA LTDA.",
  installer: "Alan Souza",
  start_date: "2026-11-23",
  end_date: "2026-11-25",
  category: "Modernização",
  state: "PE",
  external_id: "OB-7",
};

function montar(extra = {}) {
  const aoAbrir = vi.fn();
  const aoAlternar = vi.fn();
  render(CardKanban, { ticket: TICKET, aoAbrir, aoAlternar, ...extra });
  return { aoAbrir, aoAlternar };
}

describe("card do quadro", () => {
  it("mostra o que o card tem e nada do que ele não tem", () => {
    montar();

    expect(screen.getByText("Residencial Horizonte")).toBeInTheDocument();
    expect(screen.getByText("Alta")).toBeInTheDocument();
    expect(screen.getByText("23/11/2026 a 25/11/2026")).toBeInTheDocument();
    expect(screen.getByText("Nº OB-7")).toBeInTheDocument();
    // Sem prazo no ticket, nenhum rótulo de prazo aparece.
    expect(screen.queryByText(/^Prazo/)).not.toBeInTheDocument();
  });

  it("fora do modo de seleção, clicar abre a edição", async () => {
    const { aoAbrir, aoAlternar } = montar();

    await fireEvent.click(screen.getByText("Residencial Horizonte"));

    expect(aoAbrir).toHaveBeenCalledWith(TICKET);
    expect(aoAlternar).not.toHaveBeenCalled();
  });

  it("fora do modo de seleção o card arrasta e não tem bolinha", () => {
    montar();

    expect(document.querySelector(".card").draggable).toBe(true);
    expect(screen.queryByRole("button", { name: /^Selecionar:/ })).not.toBeInTheDocument();
  });

  // Arrastar e selecionar no mesmo gesto se atrapalhariam: no modo de seleção
  // o card não arrasta e o clique marca em vez de abrir.
  it("no modo de seleção o card não arrasta e o clique marca", async () => {
    const { aoAbrir, aoAlternar } = montar({ modoSelecao: true });

    expect(document.querySelector(".card").draggable).toBe(false);
    await fireEvent.click(screen.getByText("Residencial Horizonte"));

    expect(aoAlternar).toHaveBeenCalledWith(TICKET);
    expect(aoAbrir).not.toHaveBeenCalled();
  });

  it("a bolinha ao lado também marca, e diz de qual card é", async () => {
    const { aoAlternar } = montar({ modoSelecao: true });

    const marca = screen.getByRole("button", { name: "Selecionar: Residencial Horizonte" });
    await fireEvent.click(marca);

    expect(aoAlternar).toHaveBeenCalledWith(TICKET);
  });

  it("marcado é anunciado pelo aria-pressed, não só pela cor", () => {
    montar({ modoSelecao: true, selecionado: true });

    const marca = screen.getByRole("button", { name: /^Selecionar:/ });
    expect(marca).toHaveAttribute("aria-pressed", "true");
  });

  it("sinaliza data limite: normal (>7d), alerta de 1 semana (<=7d), vencido e concluído", () => {
    const { unmount: u1 } = render(CardKanban, {
      ticket: { ...TICKET, due_date: "2026-12-25" },
      hojeIso: "2026-12-21",
      aoAbrir: vi.fn(),
      aoAlternar: vi.fn(),
    });
    const alerta = screen.getByText("Limite 25/12/2026 · 4d");
    expect(alerta).toHaveClass("prazo-alerta");
    u1();

    const { unmount: u2 } = render(CardKanban, {
      ticket: { ...TICKET, due_date: "2026-12-18" },
      hojeIso: "2026-12-21",
      aoAbrir: vi.fn(),
      aoAlternar: vi.fn(),
    });
    const vencido = screen.getByText("Limite 18/12/2026 · vencido");
    expect(vencido).toHaveClass("prazo-vencido");
    u2();

    render(CardKanban, {
      ticket: { ...TICKET, due_date: "2026-12-18" },
      hojeIso: "2026-12-21",
      concluido: true,
      aoAbrir: vi.fn(),
      aoAlternar: vi.fn(),
    });
    const concluido = screen.getByText("Limite 18/12/2026");
    expect(concluido).toHaveClass("prazo-normal");
  });
});
