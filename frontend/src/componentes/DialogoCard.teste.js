import { beforeAll, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/svelte";
import { fireEvent } from "@testing-library/dom";

vi.mock("../lib/api.js", () => ({
  api: vi.fn(),
  postar: vi.fn(async () => ({})),
  corrigir: vi.fn(async () => ({})),
  apagar: vi.fn(async () => ({})),
}));

import { api, corrigir, postar } from "../lib/api.js";
import DialogoCard from "./DialogoCard.svelte";

// Salvar agora passa por uma etapa assíncrona (cadastrar o instalador novo,
// se houver) antes de gravar o card. Isto deixa a fila de promessas andar.
const assentar = () => new Promise((r) => setTimeout(r, 0));

// O jsdom não implementa o modal do <dialog>. Para o teste basta abrir e
// fechar; o comportamento modal é do navegador.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function () {
    this.open = false;
  };
});

const COLUNAS = [
  { id: 1, name: "Backlog", instalacao: false },
  { id: 2, name: "Instalação marcada", instalacao: true },
  { id: 3, name: "Concluído", instalacao: false },
];

// Obra de vários dias: 01 a 05/12.
const TICKET = {
  id: 9,
  title: "Residencial Pontes",
  priority: "media",
  status_id: 1,
  assignee: "OTIS",
  installer: "Alan de Jesus",
  start_date: "2026-12-01",
  end_date: "2026-12-05",
  category: null,
};

async function editarCom(inicio, termino = null) {
  corrigir.mockClear();
  const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
  component.abrirEdicao(TICKET);
  await Promise.resolve();

  const campoInicio = screen.getByLabelText("Início da instalação");
  await fireEvent.input(campoInicio, { target: { value: inicio } });
  if (termino !== null) {
    const campoTermino = screen.getByLabelText("Término (opcional)");
    await fireEvent.input(campoTermino, { target: { value: termino } });
  }
  await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
  await assentar();
  return corrigir.mock.calls[0][1];
}

describe("diálogo do card", () => {
  it("fala a língua da operação: empresa, instalador e período de instalação", async () => {
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirEdicao(TICKET);
    await Promise.resolve();

    expect(screen.getByLabelText("Empresa de elevador")).toHaveValue("OTIS");
    expect(screen.getByLabelText("Instalador")).toHaveValue("Alan de Jesus");
    expect(screen.getByLabelText("Início da instalação")).toHaveValue("2026-12-01");
    expect(screen.getByLabelText("Término (opcional)")).toHaveValue("2026-12-05");
    expect(screen.queryByText("Prazo")).not.toBeInTheDocument();
    expect(screen.queryByText("Responsável")).not.toBeInTheDocument();
  });

  // Trocar o dia da instalação não pode encolher a obra para um dia só sem pedir.
  it("mantém o fim do período quando a nova data ainda cabe nele", async () => {
    const corpo = await editarCom("2026-12-03");

    expect(corpo.start_date).toBe("2026-12-03");
    expect(corpo.end_date).toBe("2026-12-05");
  });

  it("permite alterar o término de uma obra prolongada", async () => {
    const encurtado = await editarCom("2026-12-01", "2026-12-03");
    expect(encurtado.start_date).toBe("2026-12-01");
    expect(encurtado.end_date).toBe("2026-12-03");
  });

  it("limpar o término reduz a obra prolongada para um dia", async () => {
    const umDia = await editarCom("2026-12-01", "");
    expect(umDia.start_date).toBe("2026-12-01");
    expect(umDia.end_date).toBe("2026-12-01");
  });

  it("obra de um dia abre com término vazio para facilitar remarcar", async () => {
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirEdicao({ ...TICKET, start_date: "2026-12-04", end_date: "2026-12-04" });
    await Promise.resolve();

    expect(screen.getByLabelText("Início da instalação")).toHaveValue("2026-12-04");
    expect(screen.getByLabelText("Término (opcional)")).toHaveValue("");
  });

  it("recusa término anterior ao início", async () => {
    corrigir.mockClear();
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirEdicao(TICKET);
    await Promise.resolve();

    await fireEvent.input(screen.getByLabelText("Início da instalação"), {
      target: { value: "2026-12-05" },
    });
    const campoTermino = screen.getByLabelText("Término (opcional)");
    expect(campoTermino).toHaveAttribute("min", "2026-12-05");
    await fireEvent.input(campoTermino, {
      target: { value: "2026-12-02" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await assentar();

    expect(campoTermino.validity.valid).toBe(false);
    expect(corrigir).not.toHaveBeenCalled();
  });

  it("data depois do fim antigo vira serviço de um dia", async () => {
    const corpo = await editarCom("2026-12-10");

    expect(corpo.start_date).toBe("2026-12-10");
    expect(corpo.end_date).toBe("2026-12-10");
  });

  it("apagar a data tira a obra da agenda", async () => {
    const corpo = await editarCom("");

    expect(corpo.start_date).toBeNull();
    expect(corpo.end_date).toBeNull();
  });

  it("manda o instalador e a data limite do contrato quando preenchida", async () => {
    corrigir.mockClear();
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirEdicao({ ...TICKET, due_date: "2026-12-28" });
    await Promise.resolve();

    expect(screen.getByLabelText("Data limite")).toHaveValue("2026-12-28");
    await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await assentar();

    const corpo = corrigir.mock.calls[0][1];
    expect(corpo.installer).toBe("Alan de Jesus");
    expect(corpo.due_date).toBe("2026-12-28");
  });

  it("avisa antes de salvar para qual coluna o card vai", async () => {
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirEdicao(TICKET);
    await Promise.resolve();

    expect(screen.getByText("Instalação marcada")).toBeInTheDocument();
  });

  // O instalador é escolhido do cadastro, não digitado: nome escrito diferente
  // viraria outra linha na agenda.
  it("instalador é uma seleção com o cadastro", async () => {
    const { component } = render(DialogoCard, {
      colunas: COLUNAS,
      aoSalvar: vi.fn(),
      instaladores: ["Gleidson", "JF Serviços"],
    });
    component.abrirNovo();
    await Promise.resolve();

    const campo = screen.getByLabelText("Instalador");
    expect(campo.tagName).toBe("SELECT");
    const opcoes = [...campo.options].map((o) => o.textContent);
    expect(opcoes).toEqual([
      "Sem instalador",
      "Gleidson",
      "JF Serviços",
      "+ Adicionar instalador…",
    ]);
  });

  // Abrir um card importado com instalador fora do cadastro não pode
  // mostrar "Sem instalador" — salvar apagaria o nome.
  it("mantém o instalador do card mesmo fora do cadastro", async () => {
    const corpo = await editarCom("2026-12-03");

    expect(corpo.installer).toBe("Alan de Jesus");
  });

  it("depois de salvar, conta ao quadro a data e o instalador", async () => {
    const aoSalvar = vi.fn();
    const { component } = render(DialogoCard, {
      colunas: COLUNAS,
      aoSalvar,
      instaladores: ["Gleidson"],
    });
    component.abrirEdicao({ ...TICKET, installer: "Gleidson" });
    await Promise.resolve();

    await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await assentar();
    await Promise.resolve();

    expect(aoSalvar).toHaveBeenCalledWith({
      titulo: "Residencial Pontes",
      start_date: "2026-12-01",
      end_date: "2026-12-05",
      instalador: "Gleidson",
    });
  });

  // "+ Adicionar instalador…": digita o nome, salva, e ele vai para o
  // cadastro e para o card na mesma ação.
  it("adicionar instalador cadastra o nome e grava no card", async () => {
    postar.mockReset();
    postar.mockImplementation(async (caminho, corpo) =>
      caminho === "/instaladores" ? { id: 3, nome: corpo.nome } : {},
    );
    corrigir.mockClear();
    const { component } = render(DialogoCard, {
      colunas: COLUNAS,
      aoSalvar: vi.fn(),
      instaladores: ["Gleidson"],
    });
    component.abrirEdicao({ ...TICKET, installer: null });
    await Promise.resolve();

    await fireEvent.change(screen.getByLabelText("Instalador"), {
      target: { value: "__novo__" },
    });
    await fireEvent.input(screen.getByLabelText("Novo instalador"), {
      target: { value: "  Equipe   Norte " },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await assentar();
    await Promise.resolve();
    await Promise.resolve();

    expect(postar).toHaveBeenCalledWith("/instaladores", { nome: "Equipe Norte" });
    expect(corrigir.mock.calls[0][1].installer).toBe("Equipe Norte");
  });

  // Duas grafias do mesmo nome seriam duas linhas na agenda.
  it("nome que já existe com outra caixa usa o cadastrado, sem cadastrar de novo", async () => {
    postar.mockReset();
    postar.mockImplementation(async () => ({}));
    corrigir.mockClear();
    const { component } = render(DialogoCard, {
      colunas: COLUNAS,
      aoSalvar: vi.fn(),
      instaladores: ["Gleidson"],
    });
    component.abrirEdicao({ ...TICKET, installer: null });
    await Promise.resolve();

    await fireEvent.change(screen.getByLabelText("Instalador"), {
      target: { value: "__novo__" },
    });
    await fireEvent.input(screen.getByLabelText("Novo instalador"), {
      target: { value: "gleidson" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await assentar();
    await Promise.resolve();
    await Promise.resolve();

    expect(postar).not.toHaveBeenCalledWith("/instaladores", expect.anything());
    expect(corrigir.mock.calls[0][1].installer).toBe("Gleidson");
  });

  it("campo novo vazio não salva e explica", async () => {
    corrigir.mockClear();
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirEdicao(TICKET);
    await Promise.resolve();

    await fireEvent.change(screen.getByLabelText("Instalador"), {
      target: { value: "__novo__" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await assentar();
    await Promise.resolve();

    expect(corrigir).not.toHaveBeenCalled();
    expect(screen.getByText(/Digite o nome do instalador/)).toBeInTheDocument();
  });

  it("card novo com data manda o período inteiro", async () => {
    postar.mockClear();
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirNovo();
    await Promise.resolve();

    await fireEvent.input(screen.getByLabelText("Título"), { target: { value: "Obra nova" } });
    await fireEvent.input(screen.getByLabelText("Início da instalação"), {
      target: { value: "2026-12-04" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Criar" }));
    await assentar();

    const corpo = postar.mock.calls[0][1];
    expect(corpo.start_date).toBe("2026-12-04");
    expect(corpo.end_date).toBe("2026-12-04");
  });

  it("card novo com início e término grava obra de vários dias", async () => {
    postar.mockClear();
    const { component } = render(DialogoCard, { colunas: COLUNAS, aoSalvar: vi.fn() });
    component.abrirNovo();
    await Promise.resolve();

    await fireEvent.input(screen.getByLabelText("Título"), { target: { value: "Obra longa" } });
    await fireEvent.input(screen.getByLabelText("Início da instalação"), {
      target: { value: "2026-12-04" },
    });
    await fireEvent.input(screen.getByLabelText("Término (opcional)"), {
      target: { value: "2026-12-09" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Criar" }));
    await assentar();

    const corpo = postar.mock.calls[0][1];
    expect(corpo.start_date).toBe("2026-12-04");
    expect(corpo.end_date).toBe("2026-12-09");
  });

  it("novo card herda a praça ativa para não sumir nem misturar estados", async () => {
    postar.mockClear();
    const { component } = render(DialogoCard, {
      colunas: COLUNAS,
      aoSalvar: vi.fn(),
      pracaAtiva: "RS",
    });
    component.abrirNovo();
    await Promise.resolve();

    expect(screen.getByLabelText("Praça (UF)")).toHaveValue("RS");
    await fireEvent.input(screen.getByLabelText("Título"), { target: { value: "Obra Canoas" } });
    await fireEvent.click(screen.getByRole("button", { name: "Criar" }));
    await assentar();

    expect(postar.mock.calls[0][1].state).toBe("RS");
  });
});
