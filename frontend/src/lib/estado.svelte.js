import { api } from "./api.js";

// Estado que mais de uma tela enxerga. O resto do estado vive dentro do
// componente que o usa — subir tudo para cá recriaria, em runes, o monte de
// variáveis soltas no topo do arquivo que esta reescrita veio desfazer.

export const app = $state({
  view: "dashboard",
  saude: null,
  conexao: "verificando",
  textoConexao: "Verificando…",
  // A Agenda manda o usuário ao quadro já filtrado nesta busca. É o único
  // caminho que atravessa telas, e por isso é o único que mora aqui.
  buscaPedida: null,
});

export const TITULOS = {
  dashboard: "Dashboard",
  kanban: "Kanban",
  importacoes: "Importações",
  analytics: "Analytics",
  assistente: "Assistente",
  agenda: "Agenda",
  lixeira: "Lixeira",
  configuracoes: "Configurações",
};

export function irPara(view) {
  app.view = view;
}

/** Leva ao quadro já procurando por este texto. */
export function verNoQuadro(busca) {
  app.buscaPedida = busca;
  app.view = "kanban";
}

export async function carregarSaude() {
  try {
    app.saude = await api("/health");
    app.conexao = "ok";
    app.textoConexao = "Conectado";
  } catch {
    app.conexao = "erro";
    app.textoConexao = "Sem conexão com o servidor local";
  }
}
