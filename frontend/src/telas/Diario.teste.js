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
  contagens: { painel_geral: 1, anotacoes: 0, pauta: 1, lembretes: 0 },
  previas: {
    painel_geral: { id: 10, titulo: null, resumo: "Falar com o João sobre Shopping X na quinta.", data_referencia: "2026-12-15", prioritario: false, concluido: false, tem_ia: true },
    anotacoes: null,
    pauta: { id: 3, titulo: "Alinhamento quinta", resumo: "Definir instalador do Shopping X", data_referencia: "2026-12-17", prioritario: false, concluido: false, tem_ia: false },
    lembretes: null,
  },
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

const ENTRADA_ANOTACAO = {
  id: 22,
  caderno: "anotacoes",
  data_referencia: "2026-12-16",
  titulo: "Visita Shopping Recife",
  conteudo: "Elevador social liberado pela manhã para equipe.",
  detalhes: null,
  prioritario: false,
  concluido: false,
  state: "PE",
  resposta_ia: null,
  ia_motor: null,
  ia_modelo: null,
  ia_erro: null,
  created_at: "2026-12-16T10:00:00Z",
};

let entradasPorCaderno = {
  painel_geral: [ENTRADA_PAINEL],
  anotacoes: [],
  pauta: [],
  lembretes: [],
};

const postar = vi.fn();
const corrigir = vi.fn();
const apagar = vi.fn();

vi.mock("../lib/api.js", () => ({
  api: vi.fn(async (caminho) => {
    if (caminho.startsWith("/diario/resumo")) return RESUMO;
    if (caminho.startsWith("/diario/entradas")) {
      const url = new URL(`http://local${caminho}`);
      const caderno = url.searchParams.get("caderno") || "painel_geral";
      return { itens: entradasPorCaderno[caderno] ?? [] };
    }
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
    entradasPorCaderno = {
      painel_geral: [ENTRADA_PAINEL],
      anotacoes: [],
      pauta: [],
      lembretes: [],
    };
    definirPraca("PE");
  });

  it("abre na grade de 4 pastas com prévias reais e sem formulário fixo no rodapé", async () => {
    render(Diario);
    await esperar();

    expect(screen.getByRole("button", { name: /Abrir Painel Geral/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Abrir Anotações do dia/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Abrir Pauta de reunião/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Abrir Importante \/ Lembretes/ })).toBeInTheDocument();

    expect(screen.getByText("Alinhamento quinta")).toBeInTheDocument();
    expect(screen.queryByLabelText("Anotação do dia")).toBeNull();
  });

  it("clicar em Anotações do dia abre visão dedicada estilo bloco de notas com busca, estado vazio e retorno", async () => {
    postar.mockResolvedValue(ENTRADA_ANOTACAO);
    render(Diario);
    await esperar();

    await fireEvent.click(screen.getByRole("button", { name: /Abrir Anotações do dia/ }));
    await esperar();

    // Grade de pastas recolhida; cabeçalho dedicado visível
    expect(screen.queryByRole("button", { name: /Abrir Pauta de reunião/ })).toBeNull();
    expect(screen.getByRole("heading", { name: "Anotações do dia" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Diário/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /\+ Nova entrada/ })).toBeInTheDocument();
    expect(screen.getByText("Nenhuma entrada ainda")).toBeInTheDocument();

    // Clicar em "+ Escrever a primeira" abre o bloco de notas
    await fireEvent.click(screen.getByRole("button", { name: /\+ Escrever a primeira/ }));
    await esperar();

    const titulo = screen.getByLabelText("Título (opcional)");
    const area = screen.getByLabelText("Anotação do dia");
    await fireEvent.input(titulo, { target: { value: "Visita Shopping Recife" } });
    await fireEvent.input(area, { target: { value: "Elevador social liberado pela manhã para equipe." } });

    entradasPorCaderno.anotacoes = [ENTRADA_ANOTACAO];
    await fireEvent.click(screen.getByRole("button", { name: "Salvar anotação" }));
    await esperar();

    expect(postar).toHaveBeenCalledWith(
      "/diario/entradas",
      expect.objectContaining({
        caderno: "anotacoes",
        titulo: "Visita Shopping Recife",
        conteudo: "Elevador social liberado pela manhã para equipe.",
        state: "PE",
      }),
    );

    // Após salvar, volta para a lista do caderno e permite filtrar pela busca
    expect(screen.getByText("Visita Shopping Recife")).toBeInTheDocument();
    const busca = screen.getByLabelText("Buscar em Anotações do dia");
    await fireEvent.input(busca, { target: { value: "termo-inexistente" } });
    await esperar();
    expect(screen.getByText("Nada com essa busca")).toBeInTheDocument();

    // Voltar para a grade de pastas
    await fireEvent.click(screen.getByRole("button", { name: /Diário/ }));
    await esperar();
    expect(screen.getByRole("button", { name: /Abrir Painel Geral/ })).toBeInTheDocument();
  });

  it("botão circular + da pasta abre o caderno já no modo de escrita", async () => {
    render(Diario);
    await esperar();

    await fireEvent.click(screen.getByRole("button", { name: "Novo registro em Pauta de reunião" }));
    await esperar();

    expect(screen.getByRole("heading", { name: "Pauta de reunião" })).toBeInTheDocument();
    expect(screen.getByLabelText("Tópicos")).toBeInTheDocument();
    expect(screen.getByLabelText("Decisões")).toBeInTheDocument();
    expect(screen.getByLabelText("Pendências")).toBeInTheDocument();
  });

  it("abrir Painel Geral mantém resumo ao vivo de Kanban/Agenda, leitura cruzada e zero botão Aprovar", async () => {
    postar.mockResolvedValue(ENTRADA_PAINEL);
    render(Diario);
    await esperar();

    await fireEvent.click(screen.getByRole("button", { name: /Abrir Painel Geral/ }));
    await esperar();

    expect(screen.getByText("Resumo ao vivo (Kanban + Agenda)")).toBeInTheDocument();
    expect(screen.getByText(/Leitura automática · sugestão \(não altera o quadro\)/)).toBeInTheDocument();
    expect(screen.getByText(/está crítica e sem instalador/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Aprovar/i })).toBeNull();

    await fireEvent.click(screen.getByRole("button", { name: /\+ Nova entrada/ }));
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

  it("anotação longa começa compacta na lista e expande/recolhe sob demanda", async () => {
    entradasPorCaderno.anotacoes = [
      {
        ...ENTRADA_ANOTACAO,
        id: 99,
        titulo: "Demanda Atlas - PE",
        conteudo: "Linha 1 da relação.\n\n1. AURORA TREND\nTorre A: 4/5 telas.\n\n2. GRAN PARC PREMIUM\nNecessário realizar vistoria.",
      },
    ];
    render(Diario);
    await esperar();

    await fireEvent.click(screen.getByRole("button", { name: /Abrir Anotações do dia/ }));
    await esperar();

    const btnExpandir = screen.getByRole("button", { name: "Ver completa" });
    expect(btnExpandir).toHaveAttribute("aria-expanded", "false");
    expect(document.querySelector(".entrada-texto.compacta")).not.toBeNull();

    await fireEvent.click(btnExpandir);
    await esperar();

    const btnRecolher = screen.getByRole("button", { name: "Recolher" });
    expect(btnRecolher).toHaveAttribute("aria-expanded", "true");
    expect(document.querySelector(".entrada-texto.compacta")).toBeNull();

    await fireEvent.click(btnRecolher);
    await esperar();
    expect(document.querySelector(".entrada-texto.compacta")).not.toBeNull();
  });
});
