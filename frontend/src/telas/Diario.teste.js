import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/svelte";

const RESUMO = {
  estado: "PE",
  panorama: {
    hoje: "2026-12-15",
    total: 12,
    abertas: 10,
    concluidas: 2,
    criticas_abertas: 3,
    instalacoes_semana: 4,
    sem_data: 5,
    prazo_vencido: 1,
    alertas: [
      { nivel: "risco", texto: "3 demanda(s) crítica(s) sem instalador definido.", destino: "kanban" },
    ],
  },
  hoje: { data: "2026-12-15", instalacoes: [{ id: 1, title: "Shopping X", installer: null }] },
  contagens: { painel_geral: 1, anotacoes: 2, pauta: 1, lembretes: 3 },
  ia: { habilitada: true, motor: "local", modelo: "Qwen3.5-2B", pronto: true },
};

const ENTRADA_PAINEL = {
  id: 10,
  caderno: "painel_geral",
  data_referencia: "2026-12-15",
  titulo: null,
  conteudo: "Falar com o João sobre Shopping X na quinta.",
  detalhes: null,
  prioritario: false,
  concluido: false,
  state: "PE",
  resposta_ia: "A obra **Shopping X** está crítica e sem instalador na Agenda.",
  ia_motor: "local",
  ia_modelo: "Qwen3.5-2B",
  ia_erro: null,
  created_at: "2026-12-15T14:00:00Z",
};

const postar = vi.fn();
const corrigir = vi.fn();
const apagar = vi.fn();

vi.mock("../lib/api.js", () => ({
  api: vi.fn(async (caminho) => {
    if (caminho.startsWith("/diario/resumo")) return RESUMO;
    if (caminho.startsWith("/diario/entradas")) return { itens: [ENTRADA_PAINEL] };
    throw new Error(`rota inesperada: ${caminho}`);
  }),
  postar: (...args) => postar(...args),
  corrigir: (...args) => corrigir(...args),
  apagar: (...args) => apagar(...args),
  consulta: (params = {}) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== null && v !== undefined && String(v).trim() !== "") q.set(k, String(v));
    }
    const s = q.toString();
    return s ? `?${s}` : "";
  },
}));

const { default: Diario } = await import("./Diario.svelte");
const { definirPraca } = await import("../lib/estado.svelte.js");
const esperar = () => new Promise((r) => setTimeout(r, 0));

describe("aba Diário", () => {
  beforeEach(() => {
    postar.mockReset();
    corrigir.mockReset();
    apagar.mockReset();
    definirPraca("PE");
  });

  it("mostra os 4 cadernos, o resumo de Kanban/Agenda e leitura cruzada apenas como sugestão", async () => {
    render(Diario);
    await esperar();

    expect(screen.getByRole("tab", { name: /Painel Geral/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Anotações do dia/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Pauta de reunião/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Importante \/ Lembretes/ })).toBeInTheDocument();

    expect(screen.getByText("Resumo ao vivo (Kanban + Agenda)")).toBeInTheDocument();
    expect(screen.getByText(/Leitura automática · sugestão \(não altera o quadro\)/)).toBeInTheDocument();
    expect(screen.getByText(/está crítica e sem instalador/)).toBeInTheDocument();
    // Sem botão de aprovar mudança (Diário é somente leitura cruzada).
    expect(screen.queryByRole("button", { name: /Aprovar/i })).toBeNull();
  });

  it("salva anotação no Painel Geral enviando praça e dias de contexto", async () => {
    postar.mockResolvedValue(ENTRADA_PAINEL);
    render(Diario);
    await esperar();

    const campo = screen.getByLabelText(/Anotação livre para cruzar/);
    await fireEvent.input(campo, { target: { value: "Rever obra Shopping X com João" } });
    await fireEvent.click(screen.getByRole("button", { name: /Salvar e cruzar com a IA/ }));
    await esperar();

    expect(postar).toHaveBeenCalledWith(
      "/diario/entradas",
      expect.objectContaining({
        caderno: "painel_geral",
        conteudo: "Rever obra Shopping X com João",
        state: "PE",
        gerar_cruzamento: true,
        dias_contexto: 7,
      }),
    );
  });

  it("trocar para Pauta de reunião e Lembretes exibe os campos de cada caderno", async () => {
    render(Diario);
    await esperar();

    await fireEvent.click(screen.getByRole("tab", { name: /Pauta de reunião/ }));
    await esperar();
    expect(screen.getByLabelText("Tópicos")).toBeInTheDocument();
    expect(screen.getByLabelText("Decisões")).toBeInTheDocument();
    expect(screen.getByLabelText("Pendências")).toBeInTheDocument();

    await fireEvent.click(screen.getByRole("tab", { name: /Importante \/ Lembretes/ }));
    await esperar();
    expect(screen.getByLabelText("Marcar como prioritário")).toBeInTheDocument();
  });
});
