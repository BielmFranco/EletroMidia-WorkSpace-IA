import { describe, expect, it } from "vitest";

import { diaMes, rotuloDia, somarDias, textoPeriodo } from "./formato.js";

describe("formatação de data", () => {
  it("ISO vira data brasileira", () => {
    expect(diaMes("2026-11-16")).toBe("16/11/2026");
  });

  // O erro clássico: `new Date("2026-11-16")` é meia-noite UTC, e num fuso
  // negativo a tela mostraria o dia 15.
  it("não perde um dia por causa de fuso", () => {
    expect(rotuloDia("2026-11-16")).toBe("seg 16/11");
    expect(rotuloDia("2026-01-01")).toBe("qui 01/01");
  });

  it("período de um dia só mostra uma data", () => {
    expect(textoPeriodo("2026-11-16", "2026-11-16")).toBe("16/11/2026");
    expect(textoPeriodo("2026-11-16", null)).toBe("16/11/2026");
  });

  it("período de vários dias mostra o intervalo", () => {
    expect(textoPeriodo("2026-11-16", "2026-11-20")).toBe("16/11/2026 a 20/11/2026");
  });

  it("sem início não há período", () => {
    expect(textoPeriodo(null, "2026-11-20")).toBe("");
  });

  it("somar dias atravessa mês e ano", () => {
    expect(somarDias("2026-11-30", 7)).toBe("2026-12-07");
    expect(somarDias("2027-01-02", -7)).toBe("2026-12-26");
  });
});
