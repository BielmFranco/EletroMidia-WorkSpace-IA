import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/svelte";

const VISAO = {
  hoje: "2026-12-03",
  total: 60,
  abertas: 59,
  concluidas: 1,
  criticas_abertas: 2,
  criadas_7d: 3,
  criadas_7d_antes: 1,
  concluidas_30d: 1,
  instalacoes_semana: 4,
  semana: { de: "2026-11-30", ate: "2026-12-06" },
  com_data: 15,
  sem_data: 45,
  prazo_vencido: 0,
  colunas: 6,
  por_prioridade_abertas: [],
  por_coluna: [],
  por_empresa: [],
  alertas: [
    { nivel: "atencao", texto: "45 de 60 obra(s) sem data de instalação — fora da agenda.", destino: "agenda" },
  ],
};

const DIA = {
  data: "2026-12-03",
  abertas_inicio: 58,
  criadas: 1,
  concluidas: 0,
  excluidas: 0,
  abertas_fim: 59,
  eventos: [],
  instalacoes: [{ id: 7, title: "Residencial Pontes", installer: "Gleidson", assignee: "OTIS" }],
};

let iaLigada = false;
let motor = "gemini";
let pronto = true;
const postar = vi.fn();

vi.mock("../lib/api.js", () => ({
  api: vi.fn(async (caminho) => {
    if (caminho.startsWith("/painel/dia")) return DIA;
    if (caminho.startsWith("/painel")) return VISAO;
    if (caminho === "/ia/estado")
      return {
        habilitada: iaLigada,
        motor: iaLigada ? motor : "desligado",
        modelo: motor === "local" ? "Qwen3.5-2B" : null,
        pronto,
      };
    throw new Error(`rota inesperada: ${caminho}`);
  }),
  postar: (...args) => postar(...args),
  consulta: (params = {}) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== null && v !== undefined && String(v).trim() !== "") q.set(k, String(v));
    }
    const s = q.toString();
    return s ? `?${s}` : "";
  },
}));

const { default: Consultor } = await import("./Consultor.svelte");
const { novaConversa } = await import("../lib/consultor.svelte.js");
const { definirPraca } = await import("../lib/estado.svelte.js");
const esperar = () => new Promise((r) => setTimeout(r, 0));

describe("consultor", () => {
  beforeEach(() => {
    postar.mockReset();
    novaConversa();
    definirPraca("PE");
    motor = "gemini";
    pronto = true;
  });

  it("o panorama aparece com a IA desligada, e diz que nada sai da máquina", async () => {
    iaLigada = false;
    render(Consultor);
    await esperar();

    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("15 de 60 com data de instalação")).toBeInTheDocument();
    expect(screen.getByText(/sem data de instalação — fora da agenda/)).toBeInTheDocument();
    expect(screen.getByText("Residencial Pontes")).toBeInTheDocument();
    expect(screen.getByText(/nenhum dado sai desta máquina/)).toBeInTheDocument();
    // Sem IA não há campo de pergunta: botão sem ação não entra.
    expect(screen.queryByRole("textbox", { name: "Pergunta para o consultor" })).toBeNull();
  });

  it("com a IA ligada, mostra o chat e as sugestões", async () => {
    iaLigada = true;
    render(Consultor);
    await esperar();

    expect(screen.getByRole("textbox", { name: "Pergunta para o consultor" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Quem está livre esta semana?" })).toBeInTheDocument();
    expect(screen.getByText("Gemini · internet")).toBeInTheDocument();
  });

  it("com o modelo local, diz que nada sai da máquina e pede para carregar o modelo", async () => {
    iaLigada = true;
    motor = "local";
    pronto = false;
    postar.mockResolvedValue({ aquecendo: true });
    render(Consultor);
    await esperar();

    expect(screen.getByText(/Modelo local, nesta máquina — nada sai daqui/)).toBeInTheDocument();
    expect(screen.getByText("Carregando o modelo…")).toBeInTheDocument();
    expect(postar).toHaveBeenCalledWith("/ia/aquecer", {});
  });

  it("com o modelo local já pronto, mostra qual modelo responde", async () => {
    iaLigada = true;
    motor = "local";
    render(Consultor);
    await esperar();

    expect(screen.getByText("Local · Qwen3.5-2B")).toBeInTheDocument();
    expect(postar).not.toHaveBeenCalled();
  });

  it("uma sugestão vira pergunta e a resposta diz o que consultou", async () => {
    iaLigada = true;
    postar.mockResolvedValue({
      conversa_id: 1,
      resposta: "Gleidson está livre na sexta.",
      ferramentas: [{ nome: "agenda_da_semana", resultado: {} }],
    });
    render(Consultor);
    await esperar();

    screen.getByRole("button", { name: "Quem está livre esta semana?" }).click();
    await esperar();
    await esperar();

    expect(postar).toHaveBeenCalledWith("/ia/mensagem", {
      texto: "Quem está livre esta semana?",
      estado: "PE",
    });
    expect(screen.getByText("Gleidson está livre na sexta.")).toBeInTheDocument();
    expect(screen.getByText("Consultou: agenda")).toBeInTheDocument();
  });

  it("respeita a praça selecionada no topo e envia estado ao consultor", async () => {
    iaLigada = true;
    definirPraca("RS");
    postar.mockResolvedValue({
      conversa_id: 2,
      resposta: "1 obra em Porto Alegre.",
      ferramentas: [],
    });
    render(Consultor);
    await esperar();

    expect(screen.getByText(/Praça RS · lê as demandas/)).toBeInTheDocument();
    screen.getByRole("button", { name: /Cobertura/ }).click();
    await esperar();
    expect(screen.getByText(/Praça RS · Calculado nesta máquina/)).toBeInTheDocument();
    screen.getByRole("button", { name: "Quem está livre esta semana?" }).click();
    await esperar();
    await esperar();

    expect(postar).toHaveBeenCalledWith("/ia/mensagem", {
      texto: "Quem está livre esta semana?",
      estado: "RS",
    });
  });

  it("a conversa continua lá depois de trocar de aba no meio da resposta", async () => {
    iaLigada = true;
    let responder;
    postar.mockImplementation(
      () => new Promise((r) => (responder = () => r({ conversa_id: 1, resposta: "Tem 1 obra.", ferramentas: [] }))),
    );
    render(Consultor);
    await esperar();
    screen.getByRole("button", { name: "Quem está livre esta semana?" }).click();
    await esperar();

    cleanup(); // usuário foi para a Agenda: a tela some
    responder(); // a resposta chega com o Consultor fechado
    await esperar();
    render(Consultor); // e ele volta
    await esperar();

    expect(screen.getByText("Quem está livre esta semana?")).toBeInTheDocument();
    expect(screen.getByText("Tem 1 obra.")).toBeInTheDocument();
  });

  it("mover card vira proposta: só anda no clique em Aprovar", async () => {
    iaLigada = true;
    postar.mockImplementation(async (caminho) => {
      if (caminho === "/ia/mensagem")
        return {
          conversa_id: 1,
          resposta: "Preparei: mover 'Luar de Prata' de 'Backlog' para 'Em revisão'.",
          ferramentas: [
            {
              nome: "preparar_mover_card",
              resultado: { proposta: { id: 9, card: "Luar de Prata", numero: null, de: "Backlog", para: "Em revisão" } },
            },
          ],
        };
      return { id: 9, status: "executada" };
    });
    render(Consultor);
    await esperar();

    const campo = screen.getByRole("textbox", { name: "Pergunta para o consultor" });
    await fireEvent.input(campo, { target: { value: "Mova Luar de Prata para Em revisão" } });
    await fireEvent.submit(campo.closest("form"));
    await esperar();
    await esperar();

    expect(screen.getByText("Backlog → Em revisão")).toBeInTheDocument();
    expect(postar).not.toHaveBeenCalledWith("/ia/propostas/9/aprovar", {});

    screen.getByRole("button", { name: "Aprovar" }).click();
    await esperar();
    await esperar();

    expect(postar).toHaveBeenCalledWith("/ia/propostas/9/aprovar", {});
    expect(screen.getByText("Movido para Em revisão")).toBeInTheDocument();
  });

  it("lista longa aparece na tela direto do banco", async () => {
    iaLigada = true;
    const demandas = Array.from({ length: 12 }, (_, i) => ({
      id: i + 1,
      titulo: `Obra ${i + 1}`,
      numero: null,
      coluna: "Concluído",
      responsavel: null,
      instalador: "JF",
      instalacao_inicio: null,
    }));
    postar.mockResolvedValue({
      conversa_id: 1,
      resposta: "São 30 obras concluídas; a lista está abaixo.",
      ferramentas: [
        { nome: "buscar_demandas", resultado: { total_encontradas: 30, mostrando: 12, lista_na_tela: true, demandas } },
      ],
    });
    render(Consultor);
    await esperar();

    screen.getByRole("button", { name: "Quem está livre esta semana?" }).click();
    await esperar();
    await esperar();

    expect(screen.getByText("12 de 30")).toBeInTheDocument();
    expect(screen.getByText("Obra 12")).toBeInTheDocument();
    expect(screen.getByText(/Mostrando as 12 primeiras/)).toBeInTheDocument();
  });

  it("os atalhos do topo mostram o número e abrem o panorama por cima da conversa", async () => {
    iaLigada = true;
    render(Consultor);
    await esperar();

    // Fechado: a conversa ocupa a tela, os números ficam nos atalhos.
    expect(screen.queryByText("15 de 60 com data de instalação")).toBeNull();
    const cobertura = screen.getByRole("button", { name: /Cobertura/ });
    expect(cobertura).toHaveTextContent("25%");
    expect(screen.getByRole("button", { name: /Em aberto/ })).toHaveTextContent("59");
    expect(screen.getByRole("button", { name: /Alertas/ })).toHaveTextContent("1");

    await fireEvent.click(cobertura);
    expect(cobertura).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("15 de 60 com data de instalação")).toBeInTheDocument();
    expect(screen.getByText("Residencial Pontes")).toBeInTheDocument();

    // Esc fecha, e o campo de pergunta continua lá.
    await fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByText("15 de 60 com data de instalação")).toBeNull();
    expect(screen.getByRole("textbox", { name: "Pergunta para o consultor" })).toBeInTheDocument();
  });

  it("Enter envia a pergunta; Shift+Enter não envia", async () => {
    iaLigada = true;
    postar.mockResolvedValue({ conversa_id: 1, resposta: "Ok.", ferramentas: [] });
    render(Consultor);
    await esperar();

    const campo = screen.getByRole("textbox", { name: "Pergunta para o consultor" });
    await fireEvent.input(campo, { target: { value: "Quantas críticas?" } });
    await fireEvent.keyDown(campo, { key: "Enter", shiftKey: true });
    expect(postar).not.toHaveBeenCalled();

    await fireEvent.keyDown(campo, { key: "Enter" });
    await esperar();
    await esperar();
    expect(postar).toHaveBeenCalledWith("/ia/mensagem", { texto: "Quantas críticas?", estado: "PE" });
    expect(screen.getByText("Ok.")).toBeInTheDocument();
  });
});
