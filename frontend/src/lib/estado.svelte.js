import { api } from "./api.js";

// Estado que mais de uma tela enxerga. O resto do estado vive dentro do
// componente que o usa — subir tudo para cá recriaria, em runes, o monte de
// variáveis soltas no topo do arquivo que esta reescrita veio desfazer.

export const app = $state({
  view: "kanban",
  saude: null,
  conexao: "verificando",
  textoConexao: "Verificando…",
  // Os dois pedidos abaixo são os únicos caminhos que atravessam telas, e por
  // isso são os únicos que moram aqui. A Agenda manda ao quadro já filtrado
  // nesta busca.
  buscaPedida: null,
  // O quadro manda o usuário à agenda já na semana da obra que ele acabou de
  // salvar. Mesmo caminho da busca, no sentido contrário.
  semanaPedida: null,
});

export const TITULOS = {
  kanban: "Kanban",
  importacoes: "Importações",
  consultor: "Consultor",
  agenda: "Agenda",
  lixeira: "Lixeira",
  configuracoes: "Configurações",
};

export function irPara(view) {
  app.view = view;
}

/** Abre a agenda na semana deste dia ("aaaa-mm-dd"). */
export function verNaAgenda(dia) {
  app.semanaPedida = dia;
  app.view = "agenda";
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
