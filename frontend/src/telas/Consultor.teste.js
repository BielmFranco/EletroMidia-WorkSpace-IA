import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/svelte";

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
}));

const { default: Consultor } = await import("./Consultor.svelte");
const esperar = () => new Promise((r) => setTimeout(r, 0));

describe("consultor", () => {
  beforeEach(() => {
    postar.mockReset();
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

    expect(postar).toHaveBeenCalledWith("/ia/mensagem", { texto: "Quem está livre esta semana?" });
    expect(screen.getByText("Gleidson está livre na sexta.")).toBeInTheDocument();
    expect(screen.getByText("Consultou: agenda da semana")).toBeInTheDocument();
  });
});
