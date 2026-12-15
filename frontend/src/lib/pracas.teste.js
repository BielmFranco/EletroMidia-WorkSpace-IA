import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/svelte";

vi.mock("./api.js", () => ({
  api: vi.fn(async (caminho) => {
    if (caminho === "/health") return { versao: "0.1.0", colunas_kanban: 5, ia_motor: "desligado" };
    if (caminho.startsWith("/filtros"))
      return { instaladores: [], empresas: [], categorias: [], torres: [], estados: ["PE", "RS", "PR"] };
    if (caminho.startsWith("/importacoes")) return { itens: [] };
    if (caminho.startsWith("/kanban")) return { colunas: [] };
    if (caminho.startsWith("/painel")) return { alertas: [] };
    return {};
  }),
  postar: vi.fn(async () => ({})),
  corrigir: vi.fn(async () => ({})),
  apagar: vi.fn(async () => ({})),
  consulta: (params = {}) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== null && v !== undefined && String(v).trim() !== "") q.set(k, String(v));
    }
    const s = q.toString();
    return s ? `?${s}` : "";
  },
}));

import { api } from "./api.js";
import {
  PRACAS_FIXAS,
  app,
  definirPraca,
  irPara,
  irParaQuadroDaImportacao,
} from "./estado.svelte.js";
import App from "../App.svelte";

describe("seletor global de praças (PE / RS / PR)", () => {
  beforeEach(() => {
    api.mockClear();
    definirPraca("PE");
    irPara("kanban");
  });

  it("expõe PE, RS, PR e Todas as praças no cabeçalho e recarrega o quadro sem misturar", async () => {
    expect(PRACAS_FIXAS).toEqual(["PE", "RS", "PR"]);
    render(App);
    await Promise.resolve();

    const seletor = screen.getByLabelText("Praça (Estado)");
    const opcoes = [...seletor.options].map((o) => o.value);
    expect(opcoes).toEqual(["PE", "RS", "PR", ""]);
    expect(seletor).toHaveValue("PE");
    expect(api).toHaveBeenCalledWith("/kanban?estado=PE");

    await fireEvent.change(seletor, { target: { value: "RS" } });
    await Promise.resolve();
    expect(app.praca).toBe("RS");
    expect(api).toHaveBeenCalledWith("/kanban?estado=RS");

    await fireEvent.change(seletor, { target: { value: "PR" } });
    await Promise.resolve();
    expect(app.praca).toBe("PR");
    expect(api).toHaveBeenCalledWith("/kanban?estado=PR");

    await fireEvent.change(seletor, { target: { value: "" } });
    await Promise.resolve();
    expect(app.praca).toBe("");
    expect(api).toHaveBeenCalledWith("/kanban");
  });

  it("ao importar planilha de RS ou PR, troca sozinho para o Kanban apenas daquela praça", () => {
    irPara("importacoes");
    definirPraca("PE");

    irParaQuadroDaImportacao("Importação concluída · Praça RS.", ["RS"]);
    expect(app.praca).toBe("RS");
    expect(app.view).toBe("kanban");
    expect(app.avisoQuadro).toContain("Praça RS");

    irPara("importacoes");
    irParaQuadroDaImportacao("Importação concluída · Praça PR.", ["PR"]);
    expect(app.praca).toBe("PR");
    expect(app.view).toBe("kanban");

    // Planilha mista com RS e PR juntos abre em Todas as praças para não esconder metade.
    irPara("importacoes");
    irParaQuadroDaImportacao("Importação mista.", ["PR", "RS"]);
    expect(app.praca).toBe("");
    expect(app.view).toBe("kanban");
  });
});
