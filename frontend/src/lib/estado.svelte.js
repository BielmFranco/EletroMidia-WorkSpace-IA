import { api } from "./api.js";

// Estado que mais de uma tela enxerga. O resto do estado vive dentro do
// componente que o usa — subir tudo para cá recriaria, em runes, o monte de
// variáveis soltas no topo do arquivo que esta reescrita veio desfazer.

export const PRACAS_FIXAS = ["PE", "RS", "PR"];
const CHAVE_PRACA = "aidm.praca";

function ufValida(valor) {
  return typeof valor === "string" && /^[A-Z]{2}$/.test(valor);
}

function lerPracaSalva() {
  try {
    if (typeof localStorage !== "undefined" && typeof localStorage?.getItem === "function") {
      const salvo = localStorage.getItem(CHAVE_PRACA);
      if (salvo === "") return ""; // "Todas as praças" escolhido explicitamente
      if (salvo) {
        const limpa = salvo.trim().toUpperCase();
        if (ufValida(limpa)) return limpa;
      }
    }
  } catch {
    /* armazenamento indisponível: cai no padrão */
  }
  // Começa isolado por praça para não misturar estados sem pedido explícito.
  return "PE";
}

function gravarPraca(valor) {
  try {
    if (typeof localStorage !== "undefined" && typeof localStorage?.setItem === "function") {
      localStorage.setItem(CHAVE_PRACA, valor);
    }
  } catch {
    /* idem */
  }
}

export const app = $state({
  view: "kanban",
  saude: null,
  conexao: "verificando",
  textoConexao: "Verificando…",
  // Praça ativa em todo o sistema: "PE", "RS", "PR" (ou "" = Todas as praças).
  praca: lerPracaSalva(),
  pracasExtras: [],
  // Aviso exibido no topo do Kanban ao saltar direto de uma importação.
  avisoQuadro: null,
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
  diario: "Diário",
  agenda: "Agenda",
  lixeira: "Lixeira",
  configuracoes: "Configurações",
};

export function definirPraca(uf) {
  const limpa = (uf ?? "").trim().toUpperCase();
  const proximo = limpa === "" ? "" : ufValida(limpa) ? limpa : app.praca;
  if (proximo === app.praca) return;
  app.praca = proximo;
  gravarPraca(proximo);
}

export function registrarEstadosDoBanco(estados = []) {
  const extras = [];
  for (const bruto of estados ?? []) {
    const uf = String(bruto ?? "").trim().toUpperCase();
    if (ufValida(uf) && !PRACAS_FIXAS.includes(uf) && !extras.includes(uf)) {
      extras.push(uf);
    }
  }
  extras.sort();
  if (extras.join(",") !== app.pracasExtras.join(",")) {
    app.pracasExtras = extras;
  }
}

export function irPara(view) {
  app.view = view;
}

/** Ao terminar uma importação, troca para a praça da planilha e abre o Kanban dela. */
export function irParaQuadroDaImportacao(mensagem, estados = []) {
  const ufs = [
    ...new Set(
      (estados ?? [])
        .map((e) => String(e ?? "").trim().toUpperCase())
        .filter(ufValida),
    ),
  ];
  registrarEstadosDoBanco(ufs);
  if (ufs.length === 1) {
    definirPraca(ufs[0]);
  } else {
    // Planilha com mais de um estado (ou sem UF): mostra visão consolidada
    // para nenhuma linha recém-importada ficar escondida.
    definirPraca("");
  }
  app.avisoQuadro = mensagem || null;
  app.view = "kanban";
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
