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
  assistente: "Assistente",
  lixeira: "Lixeira",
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
      if (typeof corpo?.detail === "string") {
        detalhe = corpo.detail;
      } else if (corpo?.detail) {
        // 422 do Pydantic traz uma lista de erros; mostra de forma legível.
        detalhe = JSON.stringify(corpo.detail);
      }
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
  // Recarrega ao abrir a aba, para refletir dados recentes.
  if (nome === "kanban") carregarKanban();
  if (nome === "dashboard") carregarDashboard();
  if (nome === "analytics") carregarAnalytics();
  // O aviso verde é o resultado da última ação, não um estado da tela: reabrir
  // a aba não pode mostrar "restaurado" de cinco minutos atrás.
  if (nome === "lixeira") {
    limparAviso("lix-ok");
    carregarLixeira();
  }
  if (nome === "configuracoes") {
    limparAviso("bkp-ok");
    carregarBackups();
  }
  if (nome === "assistente") carregarAssistente();
}

/** Esconde um aviso de sucesso. Usado ao trocar de aba. */
function limparAviso(id) {
  const alvo = document.getElementById(id);
  if (alvo) alvo.hidden = true;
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

// ---------- Importação de planilhas ----------

// Campos do ticket que o usuário pode alimentar da planilha. `obrigatorio`
// marca o título; `palavras` tenta adivinhar a coluna pelo nome do cabeçalho.
const CAMPOS_IMPORTACAO = [
  { chave: "title", rotulo: "Título *", obrigatorio: true, palavras: ["titulo", "title", "demanda", "assunto", "tarefa"] },
  { chave: "priority", rotulo: "Prioridade", palavras: ["prioridade", "priority", "prio"] },
  { chave: "due_date", rotulo: "Prazo", palavras: ["prazo", "data", "vencimento", "due"] },
  { chave: "assignee", rotulo: "Responsável", palavras: ["responsavel", "assignee", "owner", "resp"] },
  { chave: "category", rotulo: "Categoria", palavras: ["categoria", "category", "tipo"] },
  { chave: "status", rotulo: "Situação (define a coluna)", palavras: ["status", "situacao", "etapa", "fase", "andamento"] },
  { chave: "description", rotulo: "Descrição", palavras: ["descricao", "description", "detalhe", "obs"] },
  { chave: "external_id", rotulo: "ID externo (dedup)", palavras: ["id", "ext", "external", "codigo", "chave"] },
];

const arquivo = { nome: null, conteudo_b64: null, cabecalhos: [] };
let presetMapa = null; // mapa do preset reconhecido (traz o priority_map)

const el = (id) => document.getElementById(id);

/** Mesma chave de comparação do backend: sem acento, só alfanumérico. */
function chaveValor(texto) {
  return semAcento(texto).replace(/[^a-z0-9]/g, "");
}

function semAcento(texto) {
  return texto.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

/** Lê o arquivo escolhido e devolve o conteúdo em base64. */
async function lerBase64(file) {
  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binario = "";
  for (const b of bytes) binario += String.fromCharCode(b);
  return btoa(binario);
}

function mostrarErroImp(mensagem) {
  const alvo = el("imp-erro");
  alvo.textContent = mensagem;
  alvo.hidden = false;
}

function limparErroImp() {
  el("imp-erro").hidden = true;
}

/** Procura, para um campo, o cabeçalho cujo nome mais combina.
 *
 * Casa por palavra inteira (token), não por substring: "id" não pode casar
 * com "prior-id-ade". Só palavras longas (4+) casam como pedaço, para pegar
 * "prioridade" a partir de "prio".
 */
function adivinharColuna(campo) {
  for (const header of arquivo.cabecalhos) {
    const nome = semAcento(header);
    const tokens = nome.split(/[^a-z0-9]+/).filter(Boolean);
    const combina = campo.palavras.some(
      (p) => tokens.includes(p) || nome === p || (p.length >= 4 && nome.includes(p)),
    );
    if (combina) return header;
  }
  return "";
}

/** Monta um <select> de cabeçalhos para um campo do ticket. */
function montarSelect(campo) {
  const select = document.createElement("select");
  select.dataset.campo = campo.chave;

  const vazio = document.createElement("option");
  vazio.value = "";
  vazio.textContent = campo.obrigatorio ? "— escolher —" : "— não importar —";
  select.append(vazio);

  for (const header of arquivo.cabecalhos) {
    const opcao = document.createElement("option");
    opcao.value = header;
    opcao.textContent = header;
    select.append(opcao);
  }

  select.value = adivinharColuna(campo);
  if (campo.chave === "status") {
    // Trocar a coluna de situação muda os valores do de/para: recarrega.
    select.addEventListener("change", carregarValoresStatus);
  }
  return select;
}

function montarMapeamento() {
  const lista = el("imp-campos");
  lista.textContent = "";
  for (const campo of CAMPOS_IMPORTACAO) {
    const dt = document.createElement("dt");
    dt.textContent = campo.rotulo;
    const dd = document.createElement("dd");
    dd.append(montarSelect(campo));
    lista.append(dt, dd);
  }
  el("imp-mapeamento").hidden = false;
}

/** O select de um campo do mapeamento, pelo nome do campo. */
function selectDoCampo(campo) {
  return el("imp-campos").querySelector(`select[data-campo="${campo}"]`);
}

/** Monta um select com as colunas do quadro para uma situação da planilha. */
function montarSelectColuna(valor, colunas) {
  const select = document.createElement("select");
  select.dataset.valor = valor;

  const vazio = document.createElement("option");
  vazio.value = "";
  vazio.textContent = "— primeira coluna —";
  select.append(vazio);

  for (const nome of colunas) {
    const opcao = document.createElement("option");
    opcao.value = nome;
    opcao.textContent = nome;
    select.append(opcao);
  }

  // Pré-seleciona quando a planilha já escreve o nome da coluna ("Concluído"),
  // ou quando um preset trouxe o de/para pronto.
  const doPreset = presetMapa?.status_map?.[valor];
  const igual = colunas.find((n) => chaveValor(n) === chaveValor(valor));
  select.value = doPreset ?? igual ?? "";
  return select;
}

/** Busca os valores distintos da coluna de situação e monta o de/para. */
async function carregarValoresStatus() {
  const box = el("imp-status-box");
  const mapaDePara = el("imp-status-mapa");
  mapaDePara.textContent = "";
  box.hidden = true;

  const coluna = selectDoCampo("status")?.value;
  if (!coluna || !arquivo.conteudo_b64) return;

  let dados;
  try {
    dados = await api("/importacoes/valores", {
      method: "POST",
      body: JSON.stringify({
        nome: arquivo.nome,
        conteudo_b64: arquivo.conteudo_b64,
        coluna,
      }),
    });
  } catch (erro) {
    mostrarErroImp(`Não foi possível ler os valores de "${coluna}": ${erro.message}`);
    return;
  }

  if (!dados.valores.length) {
    el("imp-status-nota").textContent =
      `A coluna "${coluna}" está vazia em todas as linhas. Todos os cards entram na primeira coluna do quadro.`;
    box.hidden = false;
    return;
  }

  for (const item of dados.valores) {
    const dt = document.createElement("dt");
    dt.textContent = `${item.valor} (${item.linhas})`;
    const dd = document.createElement("dd");
    dd.append(montarSelectColuna(item.valor, dados.colunas_kanban));
    mapaDePara.append(dt, dd);
  }

  const sobrando = dados.distintos - dados.valores.length;
  el("imp-status-nota").textContent = sobrando
    ? `A coluna "${coluna}" tem ${dados.distintos} valores diferentes; aparecem os ${dados.valores.length} mais frequentes. Os demais entram na primeira coluna.`
    : `Entre parênteses, quantas linhas trazem cada situação. O que ficar em "primeira coluna" entra no começo do quadro.`;
  box.hidden = false;
}

/** Lê os selects e monta o objeto de mapeamento para a API. */
function lerMapa() {
  const mapa = {};
  for (const select of el("imp-campos").querySelectorAll("select")) {
    if (select.value) mapa[select.dataset.campo] = select.value;
  }
  // Se o preset derivou prioridade e a coluna dela não foi trocada, leva junto
  // o mapa de valores (ex.: "Vencido" -> crítica).
  if (presetMapa?.priority_map && mapa.priority === presetMapa.priority) {
    mapa.priority_map = presetMapa.priority_map;
  }
  if (mapa.status) {
    const dePara = {};
    for (const select of el("imp-status-mapa").querySelectorAll("select")) {
      if (select.value) dePara[select.dataset.valor] = select.value;
    }
    if (Object.keys(dePara).length) mapa.status_map = dePara;
  }
  return mapa;
}

async function analisar() {
  limparErroImp();
  el("imp-mapeamento").hidden = true;
  el("imp-previa-box").hidden = true;
  el("imp-sucesso").hidden = true;

  const file = el("imp-arquivo").files[0];
  if (!file) {
    mostrarErroImp("Escolha um arquivo .xlsx ou .csv primeiro.");
    return;
  }

  try {
    arquivo.nome = file.name;
    arquivo.conteudo_b64 = await lerBase64(file);
    const dados = await api("/importacoes/analise", {
      method: "POST",
      body: JSON.stringify({ nome: arquivo.nome, conteudo_b64: arquivo.conteudo_b64 }),
    });
    arquivo.cabecalhos = dados.cabecalhos;
    montarMapeamento();
    aplicarPreset(dados.preset);
    // Trocar valores programaticamente não dispara `change`: pede o de/para à
    // mão, já que o palpite (ou o preset) pode ter escolhido a coluna.
    await carregarValoresStatus();
  } catch (erro) {
    mostrarErroImp(`Não foi possível ler o arquivo: ${erro.message}`);
  }
}

/** Reconheceu o formato: preenche o mapeamento sozinho e avisa o usuário. */
function aplicarPreset(preset) {
  const aviso = el("imp-preset");
  presetMapa = preset ? preset.mapa : null;
  if (!preset) {
    aviso.hidden = true;
    return;
  }
  for (const select of el("imp-campos").querySelectorAll("select")) {
    select.value = preset.mapa[select.dataset.campo] ?? "";
  }
  aviso.textContent = `Formato reconhecido: ${preset.nome}. Mapeamento preenchido automaticamente — é só ver a prévia e importar.`;
  aviso.hidden = false;
}

function montarResumo(previa) {
  const resumo = el("imp-resumo");
  resumo.textContent = "";
  const itens = [
    { classe: "ok", num: previa.validos, texto: "entram" },
    { classe: "dup", num: previa.duplicados.length, texto: "duplicadas" },
    { classe: "rej", num: previa.rejeitados.length, texto: "recusadas" },
  ];
  for (const item of itens) {
    const li = document.createElement("li");
    li.className = item.classe;
    const num = document.createElement("span");
    num.className = "num";
    num.textContent = item.num;
    li.append(num, document.createTextNode(item.texto));
    resumo.append(li);
  }

  const caixa = el("imp-rejeitados");
  const lista = el("imp-rejeitados-lista");
  lista.textContent = "";
  if (previa.rejeitados.length) {
    for (const r of previa.rejeitados) {
      const li = document.createElement("li");
      li.textContent = `Linha ${r.linha}: ${r.motivo}`;
      lista.append(li);
    }
    caixa.hidden = false;
  } else {
    caixa.hidden = true;
  }

  // Situações que não casaram com coluna nenhuma: dizer antes de gravar, não
  // deixar o usuário descobrir no quadro.
  const ignorados = previa.status_ignorados ?? [];
  const caixaIgn = el("imp-ignorados");
  const listaIgn = el("imp-ignorados-lista");
  listaIgn.textContent = "";
  for (const item of ignorados) {
    const li = document.createElement("li");
    li.textContent = `${item.valor}: ${item.linhas} card(s)`;
    listaIgn.append(li);
  }
  caixaIgn.hidden = ignorados.length === 0;

  el("imp-importar").disabled = previa.validos === 0;
}

async function verPrevia() {
  limparErroImp();
  el("imp-sucesso").hidden = true;

  const mapa = lerMapa();
  if (!mapa.title) {
    mostrarErroImp("Escolha a coluna do título antes de ver a prévia.");
    return;
  }

  try {
    const previa = await api("/importacoes/previa", {
      method: "POST",
      body: JSON.stringify({
        nome: arquivo.nome,
        conteudo_b64: arquivo.conteudo_b64,
        mapa,
      }),
    });
    montarResumo(previa);
    el("imp-previa-box").hidden = false;
  } catch (erro) {
    mostrarErroImp(erro.message);
  }
}

async function importar() {
  limparErroImp();
  const mapa = lerMapa();

  try {
    const resultado = await api("/importacoes", {
      method: "POST",
      body: JSON.stringify({
        nome: arquivo.nome,
        conteudo_b64: arquivo.conteudo_b64,
        mapa,
      }),
    });
    const sucesso = el("imp-sucesso");
    sucesso.textContent = `Importação ${resultado.status}: ${resultado.criados} demanda(s) gravada(s).`;
    sucesso.hidden = false;
    el("imp-importar").disabled = true;
    // Atualiza o indicador do banco e esconde a prévia já consumida.
    el("imp-previa-box").hidden = true;
    carregarSaude();
  } catch (erro) {
    mostrarErroImp(erro.message);
  }
}

function ligarImportacao() {
  el("imp-analisar")?.addEventListener("click", analisar);
  el("imp-previa")?.addEventListener("click", verPrevia);
  el("imp-importar")?.addEventListener("click", importar);
}

// ---------- Kanban ----------

// Rótulo curto de cada prioridade no card.
const ROTULO_PRIO = {
  critica: "Crítica",
  alta: "Alta",
  media: "Média",
  baixa: "Baixa",
};

let arrastando = null; // elemento do card em arrasto
let houveDrag = false; // distingue arrastar de clicar no card
let colunasKanban = []; // colunas atuais, para o seletor do formulário
let edicao = null; // null = criando; senão = id do ticket em edição
let confirmandoExcluir = false; // segundo clique no Excluir confirma

/** Monta o elemento de um card. textContent em tudo: título é dado do usuário. */
function montarCard(ticket) {
  const card = document.createElement("article");
  card.className = "card";
  card.draggable = true;
  card.dataset.id = ticket.id;

  const titulo = document.createElement("p");
  titulo.className = "card-titulo";
  titulo.textContent = ticket.title;
  card.append(titulo);

  const meta = document.createElement("div");
  meta.className = "card-meta";
  const prio = document.createElement("span");
  prio.className = `prio prio-${ticket.priority}`;
  prio.textContent = ROTULO_PRIO[ticket.priority] ?? ticket.priority;
  meta.append(prio);
  if (ticket.assignee) {
    const resp = document.createElement("span");
    resp.className = "card-resp";
    resp.textContent = ticket.assignee;
    meta.append(resp);
  }
  if (ticket.due_date) {
    const prazo = document.createElement("span");
    prazo.className = "card-prazo";
    prazo.textContent = ticket.due_date.split("-").reverse().join("/");
    meta.append(prazo);
  }
  if (ticket.category) {
    const cat = document.createElement("span");
    cat.className = "card-cat";
    cat.textContent = ticket.category;
    meta.append(cat);
  }
  if (ticket.external_id) {
    const ref = document.createElement("span");
    ref.className = "card-ref";
    ref.textContent = `Nº ${ticket.external_id}`;
    meta.append(ref);
  }
  card.append(meta);

  card.addEventListener("dragstart", () => {
    arrastando = card;
    houveDrag = true;
    requestAnimationFrame(() => card.classList.add("arrastando"));
  });
  card.addEventListener("dragend", () => {
    card.classList.remove("arrastando");
    arrastando = null;
    // Solta a trava do clique só depois do clique "fantasma" que segue o drop.
    setTimeout(() => {
      houveDrag = false;
    }, 50);
  });
  // Clicar (sem arrastar) abre a edição do card.
  card.addEventListener("click", () => {
    if (houveDrag) return;
    abrirEditarCard(ticket);
  });
  return card;
}

/** Card antes do qual soltar, dado o Y do cursor na coluna. */
function cardDeReferencia(corpo, y) {
  const cards = [...corpo.querySelectorAll(".card:not(.arrastando)")];
  return cards.find((card) => {
    const r = card.getBoundingClientRect();
    return y < r.top + r.height / 2;
  });
}

/** Grava o arrasto: lê coluna e índice do DOM e chama a API; recarrega o quadro. */
async function soltarEm(corpo) {
  if (!arrastando) return;
  const colunaId = Number(corpo.dataset.colunaId);
  const indice = [...corpo.querySelectorAll(".card")].indexOf(arrastando);
  const id = arrastando.dataset.id;

  try {
    await api(`/tickets/${id}/mover`, {
      method: "POST",
      body: JSON.stringify({ coluna_id: colunaId, posicao: indice }),
    });
    el("kanban-erro").hidden = true;
  } catch (erro) {
    el("kanban-erro").textContent = `Não foi possível mover o card: ${erro.message}`;
    el("kanban-erro").hidden = false;
  }
  // Reconcilia contagem e ordem com o servidor. Barato com a paginação.
  carregarKanban();
}

function montarColuna(coluna) {
  const bloco = document.createElement("section");
  bloco.className = "coluna";

  const cabecalho = document.createElement("header");
  cabecalho.className = "coluna-cabecalho";
  const nome = document.createElement("span");
  nome.className = "coluna-nome";
  nome.textContent = coluna.name;
  const contagem = document.createElement("span");
  contagem.className = "coluna-contagem";
  contagem.textContent = coluna.total; // contagem real, não só os renderizados
  cabecalho.append(nome, contagem);

  const corpo = document.createElement("div");
  corpo.className = "coluna-corpo";
  corpo.dataset.colunaId = coluna.id;
  // Um fragmento só evita reflow a cada card.
  const fragmento = document.createDocumentFragment();
  for (const ticket of coluna.tickets) fragmento.append(montarCard(ticket));
  corpo.append(fragmento);

  const vazia = document.createElement("p");
  vazia.className = "coluna-vazia";
  vazia.textContent = "Vazia";
  vazia.hidden = coluna.total > 0;
  corpo.append(vazia);

  // Quando há mais cards do que o quadro mostra, avisa quantos ficaram de fora.
  if (coluna.total > coluna.tickets.length) {
    const mais = document.createElement("p");
    mais.className = "coluna-mais";
    mais.textContent = `+ ${coluna.total - coluna.tickets.length} não mostrados`;
    corpo.append(mais);
  }

  corpo.addEventListener("dragover", (evento) => {
    evento.preventDefault(); // permite o drop
    if (!arrastando) return;
    const referencia = cardDeReferencia(corpo, evento.clientY);
    if (referencia) corpo.insertBefore(arrastando, referencia);
    else corpo.insertBefore(arrastando, vazia); // antes do rótulo "Vazia"
  });
  corpo.addEventListener("drop", (evento) => {
    evento.preventDefault();
    soltarEm(corpo);
  });

  bloco.append(cabecalho, corpo);
  return bloco;
}

function renderQuadro(colunas) {
  const quadro = el("quadro");
  quadro.textContent = "";
  for (const coluna of colunas) quadro.append(montarColuna(coluna));
}

/** Monta a query string do filtro (busca + prioridade) a partir dos campos. */
function paramsFiltro() {
  const p = new URLSearchParams();
  const busca = el("kanban-busca")?.value.trim();
  const prioridade = el("kanban-prioridade")?.value;
  if (busca) p.set("busca", busca);
  if (prioridade) p.set("prioridade", prioridade);
  const q = p.toString();
  return q ? `?${q}` : "";
}

async function carregarKanban() {
  try {
    const dados = await api(`/kanban${paramsFiltro()}`);
    colunasKanban = dados.colunas;
    renderQuadro(dados.colunas);
    el("kanban-erro").hidden = true;
  } catch (erro) {
    el("kanban-erro").textContent = `Falha ao carregar o quadro: ${erro.message}`;
    el("kanban-erro").hidden = false;
  }
}

let timerBusca = null;
function ligarFiltros() {
  // Busca com um respiro (debounce): não recarrega a cada tecla.
  el("kanban-busca")?.addEventListener("input", () => {
    clearTimeout(timerBusca);
    timerBusca = setTimeout(carregarKanban, 250);
  });
  el("kanban-prioridade")?.addEventListener("change", carregarKanban);
}

// ---------- Novo card (criação manual) ----------

function resetExcluir() {
  confirmandoExcluir = false;
  const botao = el("novo-excluir");
  botao.textContent = "Excluir";
  botao.classList.remove("confirmando");
}

function abrirNovoCard() {
  edicao = null;
  el("form-titulo").textContent = "Novo card";
  el("novo-salvar").textContent = "Criar";
  el("novo-coluna-campo").hidden = false; // criar escolhe a coluna
  el("novo-excluir").hidden = true;
  resetExcluir();

  const seletor = el("novo-coluna");
  seletor.textContent = "";
  for (const coluna of colunasKanban) {
    const opcao = document.createElement("option");
    opcao.value = coluna.id;
    opcao.textContent = coluna.name;
    seletor.append(opcao);
  }
  el("form-card").reset();
  el("novo-priority").value = "media";
  el("novo-erro").hidden = true;
  el("dialogo-card").showModal();
  el("novo-title").focus();
}

function abrirEditarCard(ticket) {
  edicao = ticket.id;
  el("form-titulo").textContent = "Editar card";
  el("novo-salvar").textContent = "Salvar";
  el("novo-coluna-campo").hidden = true; // coluna muda pelo arrasto, não aqui
  el("novo-excluir").hidden = false;
  resetExcluir();

  el("form-card").reset();
  el("novo-title").value = ticket.title;
  el("novo-priority").value = ticket.priority;
  el("novo-assignee").value = ticket.assignee ?? "";
  el("novo-due").value = ticket.due_date ?? "";
  el("novo-category").value = ticket.category ?? "";
  el("novo-erro").hidden = true;
  el("dialogo-card").showModal();
  el("novo-title").focus();
}

async function salvarCard(evento) {
  evento.preventDefault();
  const titulo = el("novo-title").value.trim();
  if (!titulo) {
    el("novo-title").focus();
    return; // o required do input já sinaliza; não chama a API à toa
  }

  try {
    if (edicao === null) {
      // Criar: só manda os opcionais preenchidos.
      const corpo = { title: titulo, priority: el("novo-priority").value };
      const coluna = el("novo-coluna").value;
      if (coluna) corpo.status_id = Number(coluna);
      const assignee = el("novo-assignee").value.trim();
      if (assignee) corpo.assignee = assignee;
      const due = el("novo-due").value;
      if (due) corpo.due_date = due;
      const categoria = el("novo-category").value.trim();
      if (categoria) corpo.category = categoria;
      await api("/tickets", { method: "POST", body: JSON.stringify(corpo) });
    } else {
      // Editar: manda os campos editáveis; vazio limpa o campo. Coluna não entra.
      const corpo = {
        title: titulo,
        priority: el("novo-priority").value,
        assignee: el("novo-assignee").value.trim() || null,
        due_date: el("novo-due").value || null,
        category: el("novo-category").value.trim() || null,
      };
      await api(`/tickets/${edicao}`, {
        method: "PATCH",
        body: JSON.stringify(corpo),
      });
    }
    el("dialogo-card").close();
    carregarKanban();
  } catch (erro) {
    const alvo = el("novo-erro");
    alvo.textContent = `Não foi possível salvar: ${erro.message}`;
    alvo.hidden = false;
  }
}

/** Excluir pede confirmação: primeiro clique arma, segundo clique exclui. */
async function cliqueExcluir() {
  if (edicao === null) return;
  if (!confirmandoExcluir) {
    confirmandoExcluir = true;
    const botao = el("novo-excluir");
    botao.textContent = "Confirmar: vai para a lixeira";
    botao.classList.add("confirmando");
    return;
  }
  try {
    await api(`/tickets/${edicao}`, { method: "DELETE" });
    el("dialogo-card").close();
    carregarKanban();
  } catch (erro) {
    el("novo-erro").textContent = `Não foi possível excluir: ${erro.message}`;
    el("novo-erro").hidden = false;
    resetExcluir();
  }
}

function ligarNovoCard() {
  el("btn-novo-card")?.addEventListener("click", abrirNovoCard);
  el("novo-cancelar")?.addEventListener("click", () => el("dialogo-card").close());
  el("form-card")?.addEventListener("submit", salvarCard);
  el("novo-excluir")?.addEventListener("click", cliqueExcluir);
}

// ---------- Dashboard ----------

/** Uma barra horizontal por item. Largura relativa ao maior valor. */
function barrasHorizontais(container, itens, classeFill) {
  container.textContent = "";
  if (!itens.length) {
    const vazio = document.createElement("p");
    vazio.className = "barras-vazio";
    vazio.textContent = "Sem dados.";
    container.append(vazio);
    return;
  }
  const maior = Math.max(1, ...itens.map((i) => i.total));
  for (const item of itens) {
    const linha = document.createElement("div");
    linha.className = "barra-linha";

    const rotulo = document.createElement("span");
    rotulo.className = "barra-rotulo";
    rotulo.textContent = item.rotulo;

    const trilho = document.createElement("div");
    trilho.className = "barra-trilho";
    const fill = document.createElement("div");
    fill.className = "barra-fill" + (classeFill ? ` ${classeFill(item)}` : "");
    fill.style.width = `${(item.total / maior) * 100}%`;
    trilho.append(fill);

    const num = document.createElement("span");
    num.className = "barra-num";
    num.textContent = item.total;

    linha.append(rotulo, trilho, num);
    container.append(linha);
  }
}

/** Colunas verticais para a série temporal (criados por dia). */
function colunasTempo(container, itens) {
  container.textContent = "";
  if (!itens.length) {
    const vazio = document.createElement("p");
    vazio.className = "barras-vazio";
    vazio.textContent = "Sem dados.";
    container.append(vazio);
    return;
  }
  const maior = Math.max(1, ...itens.map((i) => i.total));
  for (const item of itens) {
    const col = document.createElement("div");
    col.className = "tempo-col";
    const barra = document.createElement("div");
    barra.className = "tempo-barra";
    barra.style.height = `${(item.total / maior) * 100}%`;
    barra.title = `${item.dia}: ${item.total}`;
    const data = document.createElement("span");
    data.className = "tempo-data";
    data.textContent = `${item.dia.slice(8, 10)}/${item.dia.slice(5, 7)}`;
    col.append(barra, data);
    container.append(col);
  }
}

function montarTile(rotulo, valor) {
  const tile = document.createElement("div");
  tile.className = "tile";
  const n = document.createElement("span");
  n.className = "tile-num";
  n.textContent = valor;
  const r = document.createElement("span");
  r.className = "tile-rotulo";
  r.textContent = rotulo;
  tile.append(n, r);
  return tile;
}

function montarDashboard(dados) {
  const acha = (lista, chave, valor) =>
    (lista.find((x) => x[chave] === valor)?.total) ?? 0;

  const tiles = el("dash-tiles");
  tiles.textContent = "";
  tiles.append(
    montarTile("Total de demandas", dados.total),
    montarTile("Em andamento", acha(dados.por_coluna, "coluna", "Em andamento")),
    montarTile("Concluído", acha(dados.por_coluna, "coluna", "Concluído")),
    montarTile("Críticas", acha(dados.por_prioridade, "prioridade", "critica")),
  );

  barrasHorizontais(
    el("dash-prioridade"),
    dados.por_prioridade.map((p) => ({
      rotulo: ROTULO_PRIO[p.prioridade] ?? p.prioridade,
      total: p.total,
      prioridade: p.prioridade,
    })),
    (item) => `fill-prio-${item.prioridade}`,
  );

  barrasHorizontais(
    el("dash-coluna"),
    dados.por_coluna.map((c) => ({ rotulo: c.coluna, total: c.total })),
  );

  barrasHorizontais(
    el("dash-responsavel"),
    dados.por_responsavel.map((r) => ({ rotulo: r.responsavel, total: r.total })),
  );

  colunasTempo(el("dash-dia"), dados.por_dia);
}

async function carregarDashboard() {
  try {
    const dados = await api("/dashboard");
    const vazio = dados.total === 0;
    el("dash-vazio").hidden = !vazio;
    el("dash").hidden = vazio;
    if (!vazio) montarDashboard(dados);
    el("dash-erro").hidden = true;
  } catch (erro) {
    el("dash-erro").textContent = `Falha ao carregar os indicadores: ${erro.message}`;
    el("dash-erro").hidden = false;
  }
}

// ---------- Analytics ----------

function montarAnalytics(dados) {
  const lt = dados.lead_time;
  const tiles = el("analytics-tiles");
  tiles.textContent = "";
  tiles.append(
    montarTile("Concluídas", dados.concluidos),
    montarTile("Taxa de conclusão", `${Math.round(dados.taxa_conclusao * 100)}%`),
    montarTile("Lead time médio", lt.media_dias == null ? "—" : `${lt.media_dias} d`),
    montarTile("Mediana", lt.mediana_dias == null ? "—" : `${lt.mediana_dias} d`),
  );

  // Mínimo, mediana, média e máximo na mesma escala de dias.
  barrasHorizontais(
    el("analytics-leadtime"),
    lt.amostra === 0
      ? []
      : [
          { rotulo: "Mínimo", total: lt.min_dias },
          { rotulo: "Mediana", total: lt.mediana_dias },
          { rotulo: "Média", total: lt.media_dias },
          { rotulo: "Máximo", total: lt.max_dias },
        ],
  );

  colunasTempo(el("analytics-dia"), dados.concluidos_por_dia);
}

async function carregarAnalytics() {
  try {
    const dados = await api("/analytics");
    const vazio = dados.concluidos === 0;
    el("analytics-vazio").hidden = !vazio;
    el("analytics").hidden = vazio;
    if (!vazio) montarAnalytics(dados);
    el("analytics-erro").hidden = true;
  } catch (erro) {
    el("analytics-erro").textContent = `Falha ao carregar as métricas: ${erro.message}`;
    el("analytics-erro").hidden = false;
  }
}

// ---------- Cópias de segurança ----------

/** Nome do arquivo cuja restauração está aguardando o segundo clique. */
let confirmandoRestauro = null;

function tamanhoLegivel(bytes) {
  const mb = bytes / (1024 * 1024);
  return mb >= 1 ? `${mb.toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function dataLegivel(iso) {
  if (!iso) return "data desconhecida";
  const data = new Date(iso);
  return Number.isNaN(data.getTime()) ? "data desconhecida" : data.toLocaleString("pt-BR");
}

function montarItemBackup(item) {
  const li = document.createElement("li");
  li.className = "bkp-item";

  const texto = document.createElement("div");
  texto.className = "bkp-texto";
  const quando = document.createElement("strong");
  quando.textContent = dataLegivel(item.criado_em);
  const detalhe = document.createElement("span");
  detalhe.textContent = `${tamanhoLegivel(item.bytes)} · ${item.nome}`;
  texto.append(quando, detalhe);

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "botao botao-perigo";
  botao.textContent = "Restaurar";
  // Dois cliques, como o excluir do card: restaurar descarta o estado atual.
  botao.addEventListener("click", () => cliqueRestaurar(item.nome, botao));

  li.append(texto, botao);
  return li;
}

function resetRestauro() {
  confirmandoRestauro = null;
  for (const botao of document.querySelectorAll("#bkp-lista .botao-perigo")) {
    botao.textContent = "Restaurar";
    botao.classList.remove("confirmando");
  }
}

async function cliqueRestaurar(nome, botao) {
  if (confirmandoRestauro !== nome) {
    resetRestauro();
    confirmandoRestauro = nome;
    botao.textContent = "Confirmar: substitui os dados atuais";
    botao.classList.add("confirmando");
    return;
  }
  botao.disabled = true;
  try {
    const dados = await api("/backups/restaurar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nome }),
    });
    el("bkp-erro").hidden = true;
    el("bkp-ok").textContent =
      `Restaurado de ${dados.restaurado}. O estado anterior foi guardado em ${dados.copia_anterior}.`;
    el("bkp-ok").hidden = false;
    await carregarBackups();
    // A tela ainda mostra os dados antigos: recarrega o quadro e o resumo do
    // banco, senão o "N colunas no quadro" fica mentindo até o próximo F5.
    carregarKanban();
    carregarSaude();
  } catch (erro) {
    el("bkp-erro").textContent = `Não foi possível restaurar: ${erro.message}`;
    el("bkp-erro").hidden = false;
  } finally {
    botao.disabled = false;
    resetRestauro();
  }
}

async function carregarBackups() {
  const lista = el("bkp-lista");
  try {
    const dados = await api("/backups");
    el("bkp-pasta").textContent = `Guardadas em ${dados.pasta}`;
    el("bkp-erro").hidden = true;
    lista.textContent = "";
    if (dados.itens.length === 0) {
      const vazio = document.createElement("li");
      vazio.className = "bkp-vazio";
      vazio.textContent = "Nenhuma cópia ainda. A primeira sai na próxima abertura do app.";
      lista.append(vazio);
      return;
    }
    for (const item of dados.itens) lista.append(montarItemBackup(item));
  } catch (erro) {
    el("bkp-erro").textContent = `Falha ao listar as cópias: ${erro.message}`;
    el("bkp-erro").hidden = false;
  }
}

async function backupAgora() {
  const botao = el("bkp-agora");
  botao.disabled = true;
  try {
    const dados = await api("/backups", { method: "POST" });
    el("bkp-erro").hidden = true;
    el("bkp-ok").textContent = `Cópia criada: ${dados.nome} (${tamanhoLegivel(dados.bytes)}).`;
    el("bkp-ok").hidden = false;
    await carregarBackups();
  } catch (erro) {
    el("bkp-erro").textContent = `Não foi possível fazer o backup: ${erro.message}`;
    el("bkp-erro").hidden = false;
  } finally {
    botao.disabled = false;
  }
}

function ligarBackups() {
  el("bkp-agora")?.addEventListener("click", backupAgora);
}

// ---------- Assistente de IA ----------

let iaConversa = null; // id da conversa atual
let iaOcupado = false;

// Nome curto de cada ferramenta para o chip "Consultou:".
const NOME_FERRAMENTA = {
  resumo_demandas: "resumo",
  listar_colunas: "colunas",
  buscar_demandas: "busca",
};

function escaparHtml(s) {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// Trechos em linha: `código` e **negrito**. Recebe texto JÁ escapado.
function formatarInline(s) {
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

/**
 * Converte um subconjunto seguro de markdown em HTML. O texto do modelo é
 * escapado ANTES de qualquer tag entrar, então nunca interpolamos HTML cru —
 * trato a resposta como dado não confiável.
 */
function markdownSeguro(texto) {
  const linhas = escaparHtml(texto).split(/\r?\n/);
  const partes = [];
  let lista = null; // "ul" | "ol" | null
  const fecharLista = () => {
    if (lista) {
      partes.push(`</${lista}>`);
      lista = null;
    }
  };

  for (const bruta of linhas) {
    const linha = bruta.trimEnd();
    let m;
    if ((m = linha.match(/^\s*[-*]\s+(.*)$/))) {
      if (lista !== "ul") {
        fecharLista();
        partes.push("<ul>");
        lista = "ul";
      }
      partes.push(`<li>${formatarInline(m[1])}</li>`);
    } else if ((m = linha.match(/^\s*\d+\.\s+(.*)$/))) {
      if (lista !== "ol") {
        fecharLista();
        partes.push("<ol>");
        lista = "ol";
      }
      partes.push(`<li>${formatarInline(m[1])}</li>`);
    } else if ((m = linha.match(/^\s*#{1,3}\s+(.*)$/))) {
      fecharLista();
      partes.push(`<p class="md-titulo">${formatarInline(m[1])}</p>`);
    } else if (linha.trim() === "") {
      fecharLista();
    } else {
      fecharLista();
      partes.push(`<p>${formatarInline(linha)}</p>`);
    }
  }
  fecharLista();
  return partes.join("");
}

function rolarFim() {
  const c = el("ia-mensagens");
  c.scrollTop = c.scrollHeight;
}

/** Um turno de conversa: cabeçalho com autor + área de conteúdo. */
function montarTurno(papel) {
  const turno = document.createElement("div");
  turno.className = `ia-turno ia-turno-${papel}`;

  const autor = document.createElement("div");
  autor.className = "ia-autor";
  const avatar = document.createElement("span");
  avatar.className = "ia-avatar";
  avatar.textContent = papel === "assistente" ? "IA" : "Eu";
  const nome = document.createElement("span");
  nome.className = "ia-autor-nome";
  nome.textContent = papel === "assistente" ? "Assistente" : "Você";
  autor.append(avatar, nome);

  const conteudo = document.createElement("div");
  conteudo.className = "ia-conteudo";

  turno.append(autor, conteudo);
  el("ia-mensagens").append(turno);
  rolarFim();
  return { turno, conteudo };
}

/** Preenche o conteúdo do assistente: cartão (se houve resumo), texto, rodapé. */
function preencherResposta(conteudo, dados) {
  conteudo.textContent = "";
  const usadas = dados.ferramentas ?? [];
  const resumo = usadas.find((f) => f.nome === "resumo_demandas")?.resultado;
  if (resumo) conteudo.append(montarCartaoResumo(resumo));

  const corpo = document.createElement("div");
  corpo.className = "ia-corpo ia-markdown";
  corpo.innerHTML = markdownSeguro(dados.resposta || "");
  conteudo.append(corpo);

  const rodape = document.createElement("div");
  rodape.className = "ia-rodape";

  const copiar = document.createElement("button");
  copiar.type = "button";
  copiar.className = "ia-acao";
  copiar.textContent = "Copiar";
  copiar.addEventListener("click", () => {
    navigator.clipboard?.writeText(dados.resposta || "");
    copiar.textContent = "Copiado";
    setTimeout(() => (copiar.textContent = "Copiar"), 1500);
  });
  rodape.append(copiar);

  if (usadas.length) {
    const chip = document.createElement("span");
    chip.className = "ia-ferramentas";
    const nomes = [...new Set(usadas.map((f) => f.nome))].map(
      (n) => NOME_FERRAMENTA[n] ?? n,
    );
    chip.textContent = `Consultou: ${nomes.join(", ")}`;
    rodape.append(chip);
  }
  conteudo.append(rodape);
  rolarFim();
}

/** Cartão com os números crus do banco (zero alucinação): total + prioridades. */
function montarCartaoResumo(resumo) {
  const card = document.createElement("div");
  card.className = "ia-cartao";

  const criticas =
    resumo.por_prioridade?.find((p) => p.prioridade === "critica")?.total ?? 0;
  const tiles = document.createElement("div");
  tiles.className = "ia-cartao-tiles";
  tiles.append(montarTile("Total", resumo.total), montarTile("Críticas", criticas));
  card.append(tiles);

  if (resumo.por_prioridade?.length) {
    const bloco = document.createElement("div");
    bloco.className = "ia-cartao-bloco";
    const titulo = document.createElement("span");
    titulo.className = "ia-cartao-titulo";
    titulo.textContent = "Por prioridade";
    const barras = document.createElement("div");
    bloco.append(titulo, barras);
    card.append(bloco);
    barrasHorizontais(
      barras,
      resumo.por_prioridade.map((p) => ({
        rotulo: ROTULO_PRIO[p.prioridade] ?? p.prioridade,
        total: p.total,
        prioridade: p.prioridade,
      })),
      (item) => `fill-prio-${item.prioridade}`,
    );
  }
  return card;
}

async function carregarAssistente() {
  try {
    const estado = await api("/ia/estado");
    el("ia-desligada").hidden = estado.habilitada;
    el("ia-chat").hidden = !estado.habilitada;
  } catch (erro) {
    el("ia-desligada").hidden = false;
    el("ia-chat").hidden = true;
  }
}

async function enviarIA(texto) {
  texto = texto.trim();
  if (!texto || iaOcupado) return;
  iaOcupado = true;
  el("ia-erro").hidden = true;
  el("ia-texto").value = "";
  const usuario = montarTurno("usuario");
  usuario.conteudo.textContent = texto;
  const assistente = montarTurno("assistente");
  assistente.conteudo.innerHTML = '<span class="ia-reticencias">…</span>';

  try {
    const corpo = { texto };
    if (iaConversa) corpo.conversa_id = iaConversa;
    const dados = await api("/ia/mensagem", {
      method: "POST",
      body: JSON.stringify(corpo),
    });
    iaConversa = dados.conversa_id;
    preencherResposta(assistente.conteudo, dados);
  } catch (erro) {
    assistente.turno.remove();
    el("ia-erro").textContent = `Não foi possível responder: ${erro.message}`;
    el("ia-erro").hidden = false;
  } finally {
    iaOcupado = false;
    rolarFim();
  }
}

function ligarAssistente() {
  el("ia-form")?.addEventListener("submit", (evento) => {
    evento.preventDefault();
    enviarIA(el("ia-texto").value);
  });
  for (const botao of document.querySelectorAll(".ia-sugestao")) {
    botao.addEventListener("click", () => enviarIA(botao.textContent));
  }
}

// ---------- Lixeira ----------
// Excluir um card nunca apagou nada: a linha fica no banco com `excluido_em`.
// Esta tela é o que torna isso visível e reversível — e o único lugar da
// interface que apaga de verdade.

let confirmandoApagar = null; // id do card com o apagar armado
let confirmandoEsvaziar = false;

function resetApagar() {
  confirmandoApagar = null;
  confirmandoEsvaziar = false;
  for (const botao of el("lix-lista").querySelectorAll(".botao-perigo")) {
    botao.textContent = "Apagar de vez";
    botao.classList.remove("confirmando");
  }
  const esvaziar = el("lix-esvaziar");
  esvaziar.textContent = "Esvaziar lixeira";
  esvaziar.classList.remove("confirmando");
}

function mostrarErroLix(mensagem) {
  el("lix-erro").textContent = mensagem;
  el("lix-erro").hidden = false;
}

function montarItemLixeira(item) {
  const li = document.createElement("li");
  li.className = "bkp-item";

  const texto = document.createElement("div");
  texto.className = "bkp-texto";
  const titulo = document.createElement("strong");
  titulo.textContent = item.title;
  const detalhe = document.createElement("span");
  const numero = item.external_id ? ` · Nº ${item.external_id}` : "";
  detalhe.textContent = `${item.coluna}${numero} · excluído em ${dataLegivel(item.excluido_em)}`;
  texto.append(titulo, detalhe);

  const acoes = document.createElement("div");
  acoes.className = "lix-acoes";

  const restaurar = document.createElement("button");
  restaurar.className = "botao";
  restaurar.type = "button";
  restaurar.textContent = "Restaurar";
  restaurar.addEventListener("click", () => cliqueRestaurarCard(item.id));

  const apagar = document.createElement("button");
  apagar.className = "botao botao-perigo";
  apagar.type = "button";
  apagar.textContent = "Apagar de vez";
  apagar.addEventListener("click", () => cliqueApagar(item.id, apagar));

  acoes.append(restaurar, apagar);
  li.append(texto, acoes);
  return li;
}

async function carregarLixeira() {
  const lista = el("lix-lista");
  lista.textContent = "";
  el("lix-erro").hidden = true;
  resetApagar();

  let dados;
  try {
    dados = await api("/lixeira");
  } catch (erro) {
    mostrarErroLix(`Não foi possível ler a lixeira: ${erro.message}`);
    return;
  }

  el("lix-esvaziar").hidden = dados.total === 0;

  if (!dados.itens.length) {
    const vazio = document.createElement("li");
    vazio.className = "bkp-vazio";
    vazio.textContent = "A lixeira está vazia. Nenhum card foi excluído.";
    lista.append(vazio);
    return;
  }

  for (const item of dados.itens) lista.append(montarItemLixeira(item));

  // A lista é limitada, como o quadro: dizer que há mais evita a impressão de
  // que o resto sumiu.
  if (dados.total > dados.itens.length) {
    const rodape = document.createElement("li");
    rodape.className = "bkp-vazio";
    rodape.textContent = `Mostrando ${dados.itens.length} de ${dados.total} cards excluídos.`;
    lista.append(rodape);
  }
}

async function cliqueRestaurarCard(id) {
  el("lix-erro").hidden = true;
  try {
    const ticket = await api(`/tickets/${id}/restaurar`, { method: "POST" });
    el("lix-ok").textContent = `"${ticket.title}" voltou para o quadro.`;
    el("lix-ok").hidden = false;
    await carregarLixeira();
    // O card reapareceu no quadro e nos indicadores: recarrega os dois.
    carregarKanban();
    carregarDashboard();
  } catch (erro) {
    mostrarErroLix(`Não foi possível restaurar: ${erro.message}`);
  }
}

/** Apagar de vez pede confirmação: o primeiro clique arma, o segundo apaga. */
async function cliqueApagar(id, botao) {
  if (confirmandoApagar !== id) {
    resetApagar();
    confirmandoApagar = id;
    botao.textContent = "Confirmar: apaga para sempre";
    botao.classList.add("confirmando");
    return;
  }
  botao.disabled = true;
  try {
    await api(`/lixeira/${id}`, { method: "DELETE" });
    el("lix-erro").hidden = true;
    el("lix-ok").textContent = "Card apagado em definitivo.";
    el("lix-ok").hidden = false;
    await carregarLixeira();
  } catch (erro) {
    mostrarErroLix(`Não foi possível apagar: ${erro.message}`);
  } finally {
    botao.disabled = false;
    resetApagar();
  }
}

async function cliqueEsvaziar() {
  const botao = el("lix-esvaziar");
  if (!confirmandoEsvaziar) {
    resetApagar();
    confirmandoEsvaziar = true;
    botao.textContent = "Confirmar: apaga tudo para sempre";
    botao.classList.add("confirmando");
    return;
  }
  botao.disabled = true;
  try {
    const dados = await api("/lixeira", { method: "DELETE" });
    el("lix-erro").hidden = true;
    el("lix-ok").textContent = `${dados.apagados} card(s) apagados em definitivo.`;
    el("lix-ok").hidden = false;
    await carregarLixeira();
  } catch (erro) {
    mostrarErroLix(`Não foi possível esvaziar: ${erro.message}`);
  } finally {
    botao.disabled = false;
    resetApagar();
  }
}

function ligarLixeira() {
  el("lix-esvaziar")?.addEventListener("click", cliqueEsvaziar);
}

ligarNavegacao();
ligarImportacao();
ligarNovoCard();
ligarFiltros();
ligarAssistente();
ligarBackups();
ligarLixeira();
carregarSaude();
carregarDashboard(); // Dashboard é a aba inicial.
