// AI Demand Manager — shell da interface.
// Toda chamada à API local leva o token desta execução no cabeçalho.

const TOKEN = document
  .querySelector('meta[name="aidm-token"]')
  ?.getAttribute("content");

const TITULOS = {
  dashboard: "Dashboard",
  kanban: "Kanban",
  importacoes: "Importações",
  analytics: "Analytics",
  configuracoes: "Configurações",
};

/** Chama a API local. Lança com a mensagem do servidor quando ele recusa. */
export async function api(caminho, opcoes = {}) {
  const resposta = await fetch(`/api${caminho}`, {
    ...opcoes,
    headers: {
      "X-AIDM-Token": TOKEN ?? "",
      ...(opcoes.body ? { "Content-Type": "application/json" } : {}),
      ...(opcoes.headers ?? {}),
    },
  });

  if (!resposta.ok) {
    let detalhe = `${resposta.status}`;
    try {
      const corpo = await resposta.json();
      if (corpo?.detail) detalhe = corpo.detail;
    } catch {
      // Resposta sem JSON: o status já diz o suficiente.
    }
    throw new Error(detalhe);
  }

  return resposta.json();
}

function mostrarView(nome) {
  for (const secao of document.querySelectorAll(".view")) {
    secao.hidden = secao.dataset.view !== nome;
  }
  for (const botao of document.querySelectorAll(".nav-item")) {
    const ativo = botao.dataset.view === nome;
    if (ativo) botao.setAttribute("aria-current", "page");
    else botao.removeAttribute("aria-current");
  }
  document.getElementById("titulo-view").textContent = TITULOS[nome] ?? nome;
}

function ligarNavegacao() {
  for (const botao of document.querySelectorAll(".nav-item")) {
    botao.addEventListener("click", () => mostrarView(botao.dataset.view));
  }
}

function aplicarEstado(estado, texto) {
  const alvo = document.getElementById("estado-conexao");
  alvo.dataset.estado = estado;
  alvo.querySelector(".estado-texto").textContent = texto;
}

async function carregarSaude() {
  try {
    const saude = await api("/health");

    aplicarEstado("ok", "Conectado");
    document.getElementById("versao-app").textContent = `v${saude.versao}`;
    document.getElementById("cfg-pasta-dados").textContent = saude.pasta_dados;
    document.getElementById("cfg-versao").textContent = saude.versao;
    document.getElementById("cfg-banco").textContent = `pronto · ${saude.colunas_kanban} colunas no quadro`;
    document.getElementById("cfg-ia").textContent = saude.ia_habilitada
      ? "Habilitado"
      : "Desligado";
    document.getElementById("cfg-ia-nota").textContent = saude.ia_habilitada
      ? "Com o assistente habilitado, os campos das demandas usados em cada consulta são enviados à API do Google."
      : "Nenhum dado sai desta máquina enquanto o assistente estiver desligado.";
  } catch (erro) {
    aplicarEstado("erro", "Sem conexão com o serviço local");
    console.error("Falha ao consultar /api/health:", erro);
  }
}

ligarNavegacao();
carregarSaude();
