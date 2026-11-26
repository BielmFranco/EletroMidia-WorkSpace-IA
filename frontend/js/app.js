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
  agenda: "Agenda",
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
  if (nome === "kanban") {
    // As opções mudam a cada importação: relê ao abrir a aba.
    carregarOpcoesFiltro();
    carregarKanban();
  }
  if (nome === "agenda") abrirAgenda();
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
  { chave: "installer", rotulo: "Instalador", palavras: ["instalador", "tecnico", "montador", "executante", "equipe"] },
  { chave: "tower", rotulo: "Torre / bloco", palavras: ["torre", "bloco"] },
  { chave: "state", rotulo: "Estado (UF)", palavras: ["estado", "uf"] },
  { chave: "start_date", rotulo: "Início do serviço", palavras: ["inicio", "agenda", "agendamento", "programacao", "visita"] },
  { chave: "end_date", rotulo: "Fim do serviço", palavras: ["fim", "termino", "conclusao", "entrega"] },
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
    { classe: "upd", num: previa.atualizados ?? 0, texto: "atualizam" },
    { classe: "dup", num: previa.duplicados.length, texto: "sem mudança" },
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

  // Mudar card de coluna é o efeito menos esperado de uma reimportação:
  // dizer quantos antes do clique, não depois.
  const caixaAtu = el("imp-atualizados");
  const listaAtu = el("imp-atualizados-lista");
  listaAtu.textContent = "";
  for (const item of previa.exemplos_atualizados ?? []) {
    const li = document.createElement("li");
    const campos = item.campos.length ? item.campos.join(", ") : "coluna";
    li.textContent = `${item.titulo}: ${campos}${item.muda_coluna ? " (muda de coluna)" : ""}`;
    listaAtu.append(li);
  }
  if (previa.atualizados) {
    const resumoAtu = el("imp-atualizados-resumo");
    resumoAtu.textContent = previa.mudam_de_coluna
      ? `${previa.atualizados} card(s) já existem e serão atualizados; ${previa.mudam_de_coluna} mudam de coluna.`
      : `${previa.atualizados} card(s) já existem e serão atualizados.`;
    caixaAtu.hidden = false;
  } else {
    caixaAtu.hidden = true;
  }

  // Só atualizar também é trabalho: o botão não pode ficar morto.
  el("imp-importar").disabled = previa.validos === 0 && !previa.atualizados;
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
    const atualizados = resultado.atualizados
      ? `, ${resultado.atualizados} atualizada(s)`
      : "";
    sucesso.textContent = `Importação ${resultado.status}: ${resultado.criados} demanda(s) gravada(s)${atualizados}.`;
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

/** "2026-11-16" vira "16/11/2026". */
function diaMes(iso) {
  return iso ? iso.split("-").reverse().join("/") : "";
}

/** Período do serviço: um dia só mostra uma data; vários mostram o intervalo. */
function textoPeriodo(inicio, fim) {
  if (!inicio) return "";
  if (!fim || fim === inicio) return diaMes(inicio);
  return `${diaMes(inicio)} a ${diaMes(fim)}`;
}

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
  if (ticket.installer) {
    const inst = document.createElement("span");
    inst.className = "card-inst";
    inst.textContent = ticket.installer;
    meta.append(inst);
  }
  if (ticket.start_date) {
    const periodo = document.createElement("span");
    periodo.className = "card-periodo";
    periodo.textContent = textoPeriodo(ticket.start_date, ticket.end_date);
    periodo.title = "Período do serviço";
    meta.append(periodo);
  }
  if (ticket.due_date) {
    const prazo = document.createElement("span");
    prazo.className = "card-prazo";
    prazo.textContent = `Prazo ${diaMes(ticket.due_date)}`;
    prazo.title = "Prazo de contrato";
    meta.append(prazo);
  }
  if (ticket.category) {
    const cat = document.createElement("span");
    cat.className = "card-cat";
    cat.textContent = ticket.category;
    meta.append(cat);
  }
  if (ticket.state) {
    const uf = document.createElement("span");
    uf.className = "card-uf";
    uf.textContent = ticket.state;
    meta.append(uf);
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
  if (modoSelecao) {
    // Arrastar e selecionar no mesmo gesto se atrapalhariam: no modo de
    // seleção o card não arrasta. A bolinha fica ao LADO do card, como a do
    // Instagram: o card continua com a cara de sempre e o alvo do clique é
    // visível antes de clicar.
    card.draggable = false;
    card.classList.add("selecionavel");
    const marcado = selecionados.has(ticket.id);
    card.classList.toggle("selecionado", marcado);

    const marca = document.createElement("button");
    marca.type = "button";
    marca.className = "card-marca";
    marca.setAttribute("aria-pressed", String(marcado));
    marca.setAttribute("aria-label", `Selecionar: ${ticket.title}`);

    const linha = document.createElement("div");
    linha.className = "card-linha";
    linha.append(marca, card);

    // O card inteiro também marca: a bolinha é o alvo visível, não o único.
    const alternar = () => alternarSelecao(ticket.id, card, marca);
    marca.addEventListener("click", alternar);
    card.addEventListener("click", alternar);
    return linha;
  }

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

// --- Colunas do quadro ------------------------------------------------------
// O quadro deixou de ser fixo: dá para renomear, reordenar, criar e excluir
// coluna, como no Jira. Tudo mora no cabeçalho de cada coluna, atrás do "⋯",
// para o quadro continuar sendo quadro quando ninguém está editando.

/** Fecha qualquer editor de coluna aberto. Só um por vez fica aberto. */
function fecharEditoresColuna() {
  for (const painel of document.querySelectorAll(".coluna-editor")) {
    painel.hidden = true;
  }
  for (const menu of document.querySelectorAll(".coluna-menu")) {
    menu.setAttribute("aria-expanded", "false");
  }
}

/** Recarrega o que depende das colunas depois de mexer no quadro. */
async function aposMudarColunas() {
  await carregarKanban();
  carregarSaude(); // a tela de configurações conta as colunas do quadro
}

function avisoColuna(painel, texto, ruim = true) {
  const aviso = painel.querySelector(".coluna-aviso");
  aviso.textContent = texto;
  aviso.classList.toggle("ruim", ruim);
  aviso.hidden = !texto;
}

/** Painel de edição de uma coluna: renomear, mover e excluir. */
function montarEditorColuna(coluna, indice, total) {
  const painel = document.createElement("div");
  painel.className = "coluna-editor";
  painel.hidden = true;

  const linhaNome = document.createElement("div");
  linhaNome.className = "coluna-editor-linha";
  const campo = document.createElement("input");
  campo.type = "text";
  campo.className = "coluna-input";
  campo.value = coluna.name;
  campo.maxLength = 80;
  campo.setAttribute("aria-label", "Nome da coluna");
  const salvar = document.createElement("button");
  salvar.type = "button";
  salvar.className = "botao botao-mini";
  salvar.textContent = "Salvar";
  linhaNome.append(campo, salvar);

  const linhaAcoes = document.createElement("div");
  linhaAcoes.className = "coluna-editor-linha";
  const esquerda = document.createElement("button");
  esquerda.type = "button";
  esquerda.className = "botao botao-mini";
  esquerda.textContent = "\u2190";
  esquerda.title = "Mover a coluna para a esquerda";
  esquerda.disabled = indice === 0;
  const direita = document.createElement("button");
  direita.type = "button";
  direita.className = "botao botao-mini";
  direita.textContent = "\u2192";
  direita.title = "Mover a coluna para a direita";
  direita.disabled = indice === total - 1;
  const excluir = document.createElement("button");
  excluir.type = "button";
  excluir.className = "botao botao-mini botao-perigo";
  excluir.textContent = "Excluir";
  linhaAcoes.append(esquerda, direita, excluir);

  // Só aparece quando a coluna tem card: é onde o usuário diz para onde eles
  // vão. Excluir coluna nunca apaga card.
  const linhaDestino = document.createElement("div");
  linhaDestino.className = "coluna-editor-linha";
  linhaDestino.hidden = true;
  const destino = document.createElement("select");
  destino.className = "coluna-input";
  destino.setAttribute("aria-label", "Coluna de destino dos cards");
  const confirmar = document.createElement("button");
  confirmar.type = "button";
  confirmar.className = "botao botao-mini botao-perigo confirmando";
  confirmar.textContent = "Mover e excluir";
  linhaDestino.append(destino, confirmar);

  const aviso = document.createElement("p");
  aviso.className = "coluna-aviso";
  aviso.hidden = true;

  painel.append(linhaNome, linhaAcoes, linhaDestino, aviso);

  async function renomear() {
    const nome = campo.value.trim();
    if (!nome || nome === coluna.name) {
      fecharEditoresColuna();
      return;
    }
    try {
      await api(`/colunas/${coluna.id}`, {
        method: "PATCH",
        body: JSON.stringify({ nome }),
      });
      await aposMudarColunas();
    } catch (erro) {
      avisoColuna(painel, erro.message);
    }
  }

  salvar.addEventListener("click", renomear);
  campo.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter") {
      evento.preventDefault();
      renomear();
    }
    if (evento.key === "Escape") fecharEditoresColuna();
  });

  async function mover(posicao) {
    try {
      await api(`/colunas/${coluna.id}/mover`, {
        method: "POST",
        body: JSON.stringify({ posicao }),
      });
      await aposMudarColunas();
    } catch (erro) {
      avisoColuna(painel, erro.message);
    }
  }
  esquerda.addEventListener("click", () => mover(indice - 1));
  direita.addEventListener("click", () => mover(indice + 1));

  async function apagar(destinoId) {
    const consulta = destinoId ? `?destino=${destinoId}` : "";
    try {
      const dados = await api(`/colunas/${coluna.id}${consulta}`, {
        method: "DELETE",
      });
      await aposMudarColunas();
      if (dados.movidos) {
        const nota = el("kanban-lote-erro");
        nota.textContent = `${dados.movidos} card(s) mudaram de coluna.`;
        nota.hidden = false;
      }
    } catch (erro) {
      // O backend recusa coluna com card e diz quantos são: é aqui que o
      // seletor de destino aparece, com o número que veio dele.
      avisoColuna(painel, erro.message);
      if (erro.message.includes("card(s)")) {
        preencherDestinos(destino, coluna.id);
        linhaDestino.hidden = false;
      }
    }
  }

  let armado = false;
  excluir.addEventListener("click", () => {
    if (!armado) {
      armado = true;
      excluir.classList.add("confirmando");
      excluir.textContent = "Confirmar";
      avisoColuna(painel, "A coluna sai; os cards não são apagados.", false);
      return;
    }
    armado = false;
    excluir.classList.remove("confirmando");
    excluir.textContent = "Excluir";
    apagar(null);
  });
  confirmar.addEventListener("click", () => apagar(destino.value));

  return painel;
}

/** Opções de destino: todas as colunas do quadro, menos a que vai sair. */
function preencherDestinos(select, excetoId) {
  select.textContent = "";
  for (const coluna of colunasKanban) {
    if (coluna.id === excetoId) continue;
    const opcao = document.createElement("option");
    opcao.value = coluna.id;
    opcao.textContent = coluna.name;
    select.append(opcao);
  }
}

/** Bloco "+ Nova coluna" no fim do quadro, onde o Trello põe o dele. */
function montarNovaColuna(quantas) {
  const bloco = document.createElement("section");
  bloco.className = "coluna coluna-nova";

  const abrir = document.createElement("button");
  abrir.type = "button";
  abrir.className = "coluna-nova-abrir";
  abrir.textContent = "+ Nova coluna";

  const form = document.createElement("form");
  form.className = "coluna-nova-form";
  form.hidden = true;
  const campo = document.createElement("input");
  campo.type = "text";
  campo.className = "coluna-input";
  campo.maxLength = 80;
  campo.required = true;
  campo.placeholder = "Nome da coluna";
  campo.setAttribute("aria-label", "Nome da nova coluna");
  const criar = document.createElement("button");
  criar.type = "submit";
  criar.className = "botao botao-mini botao-primario";
  criar.textContent = "Criar";
  const nota = document.createElement("p");
  nota.className = "coluna-aviso";
  // Dito antes do clique, não depois: a coluna do fim é a que marca conclusão.
  nota.textContent =
    quantas > 0
      ? "Entra no fim do quadro e passa a ser a coluna que conclui."
      : "Primeira coluna do quadro.";
  form.append(campo, criar, nota);

  abrir.addEventListener("click", () => {
    abrir.hidden = true;
    form.hidden = false;
    campo.focus();
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const nome = campo.value.trim();
    if (!nome) return;
    try {
      await api("/colunas", { method: "POST", body: JSON.stringify({ nome }) });
      await aposMudarColunas();
    } catch (erro) {
      nota.textContent = erro.message;
      nota.classList.add("ruim");
    }
  });

  bloco.append(abrir, form);
  return bloco;
}

function montarColuna(coluna, indice, total) {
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

  // A última coluna é a que marca conclusão (o backend lê isso pela posição).
  // Sem o selo, reordenar o quadro mudaria o cálculo de lead time em silêncio.
  if (indice === total - 1) {
    const selo = document.createElement("span");
    selo.className = "coluna-selo";
    selo.textContent = "conclui";
    selo.title = "Card que chega nesta coluna é marcado como concluído";
    cabecalho.append(selo);
  }

  let painel = null;
  if (!modoSelecao) {
    const menu = document.createElement("button");
    menu.type = "button";
    menu.className = "coluna-menu";
    menu.setAttribute("aria-label", `Editar a coluna ${coluna.name}`);
    menu.setAttribute("aria-expanded", "false");
    menu.textContent = "⋯"; // reticências na horizontal
    cabecalho.append(menu);

    painel = montarEditorColuna(coluna, indice, total);
    menu.addEventListener("click", () => {
      const abrir = painel.hidden;
      fecharEditoresColuna();
      painel.hidden = !abrir;
      menu.setAttribute("aria-expanded", String(abrir));
      if (abrir) painel.querySelector(".coluna-input")?.focus();
    });
  }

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

  bloco.append(cabecalho);
  if (painel) bloco.append(painel);
  bloco.append(corpo);
  return bloco;
}

function renderQuadro(colunas) {
  const quadro = el("quadro");
  quadro.textContent = "";
  colunas.forEach((coluna, indice) =>
    quadro.append(montarColuna(coluna, indice, colunas.length)),
  );
  // No modo de seleção o quadro é só alvo de clique: mexer na estrutura dele
  // no meio de uma seleção perderia o que já está marcado.
  if (!modoSelecao) quadro.append(montarNovaColuna(colunas.length));
}

// Campo da tela -> parâmetro da rota. O filtro inteiro roda no servidor: a
// rota devolve no máximo 200 cards por coluna, então filtrar no navegador
// acharia só dentro do que já veio.
const FILTROS_KANBAN = [
  ["kanban-busca", "busca"],
  ["kanban-prioridade", "prioridade"],
  ["kanban-instalador", "instalador"],
  ["kanban-empresa", "empresa"],
  ["kanban-categoria", "categoria"],
  ["kanban-torre", "torre"],
  ["kanban-estado", "estado"],
  ["kanban-importacao", "importacao"],
  ["kanban-de", "de"],
  ["kanban-ate", "ate"],
];

/** Monta a query string a partir de todos os campos de filtro preenchidos. */
function paramsFiltro() {
  const p = new URLSearchParams();
  for (const [id, parametro] of FILTROS_KANBAN) {
    const valor = el(id)?.value.trim();
    if (valor) p.set(parametro, valor);
  }
  const q = p.toString();
  return q ? `?${q}` : "";
}

/** Há algum filtro preenchido? Decide o "Limpar filtros" e a contagem. */
function algumFiltroAtivo() {
  return FILTROS_KANBAN.some(([id]) => el(id)?.value.trim());
}

function limparFiltros() {
  for (const [id] of FILTROS_KANBAN) {
    const campo = el(id);
    if (campo) campo.value = "";
  }
  carregarKanban();
}

/** Enche um select com os valores que existem no banco. Vazio fica escondido. */
function encherSelect(id, rotulo, valores) {
  const select = el(id);
  if (!select) return;
  const anterior = select.value;
  select.textContent = "";
  const vazio = document.createElement("option");
  vazio.value = "";
  vazio.textContent = rotulo;
  select.append(vazio);
  for (const valor of valores) {
    const opcao = document.createElement("option");
    opcao.value = valor;
    opcao.textContent = valor;
    select.append(opcao);
  }
  // Select sem opção nenhuma é botão sem ação: não entra na tela.
  select.hidden = valores.length === 0;
  if (valores.includes(anterior)) select.value = anterior;
}

// ---------- Modo de seleção ----------
// Marcar card por card, como a seleção de mensagens do WhatsApp: entra no
// modo, clica nos que quer, e a barra diz quantos estão marcados. O botão que
// manda o filtro inteiro continua existindo, mas agora como uma opção DENTRO
// do modo — ele é a saída para quando o conjunto é grande demais para marcar
// a mão, não o caminho normal.

let modoSelecao = false;
const selecionados = new Set();
let totalDoFiltro = 0;
let confirmandoLote = false;

function entrarModoSelecao() {
  modoSelecao = true;
  selecionados.clear();
  confirmandoLote = false;
  el("selecao-barra").hidden = false;
  // O botão fica, pressionado: escondê-lo reposicionaria a barra de filtros
  // inteira no instante em que o usuário entra no modo.
  el("kanban-selecionar").setAttribute("aria-pressed", "true");
  el("kanban-selecionar").classList.add("botao-ativo");
  el("kanban-lote-erro").hidden = true;
  renderQuadro(colunasKanban);
  atualizarBarraSelecao();
}

function sairModoSelecao() {
  modoSelecao = false;
  selecionados.clear();
  confirmandoLote = false;
  el("selecao-barra").hidden = true;
  el("kanban-selecionar").setAttribute("aria-pressed", "false");
  el("kanban-selecionar").classList.remove("botao-ativo");
  renderQuadro(colunasKanban);
}

function alternarSelecao(id, card, marca) {
  const marcado = !selecionados.has(id);
  if (marcado) selecionados.add(id);
  else selecionados.delete(id);
  card.classList.toggle("selecionado", marcado);
  marca?.setAttribute("aria-pressed", String(marcado));
  // Mudou a escolha: o "confirmar" anterior não vale mais.
  confirmandoLote = false;
  atualizarBarraSelecao();
}

/** Quantos cards o quadro está mostrando agora (o filtro pode achar mais). */
function idsVisiveis() {
  return colunasKanban.flatMap((coluna) => coluna.tickets.map((t) => t.id));
}

function atualizarBarraSelecao() {
  const quantos = selecionados.size;
  el("selecao-contagem").textContent =
    quantos === 0
      ? "Marque os cards pela bolinha ao lado"
      : `${quantos} selecionado(s)`;

  const excluir = el("selecao-excluir");
  excluir.disabled = quantos === 0;
  excluir.classList.toggle("confirmando", confirmandoLote);
  excluir.textContent = confirmandoLote
    ? `Confirmar: ${quantos} para a lixeira`
    : quantos
      ? `Enviar ${quantos} para a lixeira`
      : "Enviar para a lixeira";

  const visiveis = idsVisiveis().length;
  el("selecao-todos").textContent =
    quantos >= visiveis && visiveis > 0
      ? "Desmarcar todos"
      : `Selecionar os ${visiveis} da tela`;

  // O quadro mostra no máximo 200 por coluna. Quando o filtro acha mais do que
  // está na tela, marcar "todos" não seria todos — por isso a saída aparece
  // só aqui, dizendo o número de verdade.
  const atalho = el("selecao-filtro");
  const escondidos = totalDoFiltro - visiveis;
  if (escondidos > 0) {
    atalho.textContent = `Mandar os ${totalDoFiltro} do filtro, inclusive os ${escondidos} fora da tela`;
    atalho.hidden = false;
  } else {
    atalho.hidden = true;
  }
}

function cliqueSelecionarTodos() {
  const visiveis = idsVisiveis();
  const todosMarcados = visiveis.length > 0 && selecionados.size >= visiveis.length;
  selecionados.clear();
  if (!todosMarcados) for (const id of visiveis) selecionados.add(id);
  for (const linha of document.querySelectorAll("#quadro .card-linha")) {
    const card = linha.querySelector(".card");
    const marcado = selecionados.has(Number(card.dataset.id));
    card.classList.toggle("selecionado", marcado);
    linha.querySelector(".card-marca").setAttribute("aria-pressed", String(marcado));
  }
  confirmandoLote = false;
  atualizarBarraSelecao();
}

async function enviarParaLixeira(corpo, quantos) {
  const erro = el("kanban-lote-erro");
  try {
    const dados = await api(`/tickets/excluir-em-lote${paramsFiltro()}`, {
      method: "POST",
      body: JSON.stringify(corpo),
    });
    sairModoSelecao();
    await carregarKanban();
    carregarOpcoesFiltro();
    carregarDashboard();
    erro.textContent = `${dados.excluidos} card(s) na lixeira. Dá para restaurar lá.`;
    erro.hidden = false;
  } catch (falha) {
    erro.textContent = falha.message;
    erro.hidden = false;
    confirmandoLote = false;
    atualizarBarraSelecao();
  }
}

/** Primeiro clique arma, segundo manda — como o excluir de um card só. */
async function cliqueExcluirSelecionados() {
  if (selecionados.size === 0) return;
  if (!confirmandoLote) {
    confirmandoLote = true;
    atualizarBarraSelecao();
    return;
  }
  el("selecao-excluir").disabled = true;
  await enviarParaLixeira({ ids: [...selecionados] }, selecionados.size);
}

/** A saída para conjuntos grandes: tudo que bate no filtro, visível ou não. */
async function cliqueExcluirFiltro() {
  const atalho = el("selecao-filtro");
  if (!atalho.dataset.armado) {
    atalho.dataset.armado = "1";
    atalho.classList.add("confirmando");
    atalho.textContent = `Confirmar: ${totalDoFiltro} card(s) para a lixeira`;
    return;
  }
  delete atalho.dataset.armado;
  atalho.classList.remove("confirmando");
  await enviarParaLixeira({ esperado: totalDoFiltro }, totalDoFiltro);
}

function ligarSelecao() {
  el("kanban-selecionar")?.addEventListener("click", () => {
    if (modoSelecao) sairModoSelecao();
    else entrarModoSelecao();
  });
  el("selecao-cancelar")?.addEventListener("click", sairModoSelecao);
  el("selecao-todos")?.addEventListener("click", cliqueSelecionarTodos);
  el("selecao-excluir")?.addEventListener("click", cliqueExcluirSelecionados);
  el("selecao-filtro")?.addEventListener("click", cliqueExcluirFiltro);
}

/** Importações feitas, para o filtro "veio deste arquivo". */
async function carregarImportacoes() {
  let dados;
  try {
    dados = await api("/importacoes");
  } catch {
    return;
  }
  const rotulos = dados.itens
    .filter((i) => i.no_quadro > 0)
    .map((i) => ({
      valor: String(i.id),
      texto: `${i.arquivo} — ${dataLegivel(i.quando).split(",")[0]} (${i.no_quadro})`,
    }));
  const select = el("kanban-importacao");
  if (!select) return;
  const anterior = select.value;
  select.textContent = "";
  const vazio = document.createElement("option");
  vazio.value = "";
  vazio.textContent = "Todas as importações";
  select.append(vazio);
  for (const item of rotulos) {
    const opcao = document.createElement("option");
    opcao.value = item.valor;
    opcao.textContent = item.texto;
    select.append(opcao);
  }
  // Uma importação só não é escolha: o select não ajuda em nada.
  select.hidden = rotulos.length < 2;
  if (rotulos.some((r) => r.valor === anterior)) select.value = anterior;
}

async function carregarOpcoesFiltro() {
  let dados;
  try {
    dados = await api("/filtros");
  } catch {
    return; // sem opções a barra segue com busca e prioridade
  }
  encherSelect("kanban-instalador", "Todos os instaladores", dados.instaladores);
  encherSelect("kanban-empresa", "Todas as empresas", dados.empresas);
  encherSelect("kanban-categoria", "Todas as categorias", dados.categorias);
  encherSelect("kanban-torre", "Todas as torres", dados.torres);
  encherSelect("kanban-estado", "Todos os estados", dados.estados);
  carregarImportacoes();
}

let pedidoKanban = 0;

async function carregarKanban() {
  const meu = ++pedidoKanban;
  try {
    const dados = await api(`/kanban${paramsFiltro()}`);
    if (meu !== pedidoKanban) return; // filtro mudou enquanto isto vinha
    colunasKanban = dados.colunas;
    renderQuadro(dados.colunas);
    el("kanban-erro").hidden = true;

    const ativo = algumFiltroAtivo();
    el("kanban-limpar").hidden = !ativo;
    const achados = el("kanban-achados");
    const total = dados.colunas.reduce((soma, c) => soma + c.total, 0);
    achados.textContent = `${total} card(s) no filtro`;
    achados.hidden = !ativo;
    totalDoFiltro = total;
    if (modoSelecao) atualizarBarraSelecao();
  } catch (erro) {
    if (meu !== pedidoKanban) return;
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
  for (const [id] of FILTROS_KANBAN) {
    if (id === "kanban-busca") continue; // já tem o debounce acima
    el(id)?.addEventListener("change", carregarKanban);
  }
  el("kanban-limpar")?.addEventListener("click", limparFiltros);
  el("kanban-excluir-lote")?.addEventListener("click", cliqueExcluirLote);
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

  // De onde saiu a conta: sem isto o número parece saber mais do que sabe.
  const base = el("analytics-base");
  const partes = [];
  const semData = lt.amostra - (lt.com_data_do_servico ?? 0);
  if (lt.com_data_do_servico) {
    partes.push(`${lt.com_data_do_servico} com a data real do serviço`);
  }
  if (semData > 0) {
    partes.push(`${semData} contada(s) a partir da entrada no sistema`);
  }
  if (lt.inconsistentes) {
    partes.push(`${lt.inconsistentes} fora da média por data incoerente`);
  }
  base.textContent = partes.length ? `Base: ${partes.join(" · ")}.` : "";
  base.hidden = partes.length === 0;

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

// ---------- Agenda ----------
// Responde "em quais dias existe obra registrada", e nunca "em quais dias
// alguém está livre": o sistema não conhece férias, folga, feriado nem
// serviço combinado fora da planilha. Uma obra ocupa todos os dias do seu
// período, e a agenda não tem hora porque a planilha não tem.
//
// A tela abre com a semana inteira montada. Escolher instalador, data inicial
// e data final só para ver uma linha de cada vez era trabalho de planilha: a
// pergunta real ("quem está onde nesta semana?") agora se responde olhando.

const DIAS_SEMANA = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const MES_CURTO = [
  "jan", "fev", "mar", "abr", "mai", "jun",
  "jul", "ago", "set", "out", "nov", "dez",
];

/** Data ISO para "seg 16/11", sem passar por fuso horário. */
function rotuloDia(iso) {
  const [ano, mes, dia] = iso.split("-").map(Number);
  const d = new Date(ano, mes - 1, dia);
  return `${DIAS_SEMANA[d.getDay()]} ${String(dia).padStart(2, "0")}/${String(mes).padStart(2, "0")}`;
}

function isoHoje(somaDias = 0) {
  const d = new Date();
  d.setDate(d.getDate() + somaDias);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function somarDias(iso, quantos) {
  const [ano, mes, dia] = iso.split("-").map(Number);
  const d = new Date(ano, mes - 1, dia + quantos);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function diaDoMes(iso) {
  return Number(iso.split("-")[2]);
}

function mesCurto(iso) {
  return MES_CURTO[Number(iso.split("-")[1]) - 1];
}

// Estado da tela. Fica aqui e não na URL porque a janela é local e não tem
// histórico de navegação para preservar.
let semanaDe = null; // segunda-feira da semana mostrada
let agruparPor = "instalador";
let dadosSemana = null;
let pedidoSemana = 0; // descarta resposta de consulta que já foi substituída

function mostrarErroAgenda(mensagem) {
  el("agenda-erro").textContent = mensagem;
  el("agenda-erro").hidden = false;
}

function paramsSemana() {
  const p = new URLSearchParams();
  if (semanaDe) p.set("de", semanaDe);
  p.set("agrupar", agruparPor);
  const inst = el("agenda-instalador")?.value;
  const emp = el("agenda-empresa")?.value;
  if (inst) p.set("instalador", inst);
  if (emp) p.set("empresa", emp);
  return p;
}

// --- Cabeçalho: o período e a navegação ------------------------------------

function escreverPeriodo(dados) {
  const de = dados.de;
  const ate = dados.ate;
  const mesmoMes = mesCurto(de) === mesCurto(ate);
  const texto = mesmoMes
    ? `${diaDoMes(de)} – ${diaDoMes(ate)} de ${mesCurto(ate)}`
    : `${diaDoMes(de)} ${mesCurto(de)} – ${diaDoMes(ate)} ${mesCurto(ate)}`;
  el("agenda-periodo").textContent = texto;
}

// --- Visão geral: o que a tela diz antes de qualquer clique ----------------

function montarTileAgenda(valor, rotulo, estado) {
  const tile = document.createElement("div");
  tile.className = "ag-tile";
  if (estado) tile.classList.add(`ag-tile-${estado}`);
  const n = document.createElement("strong");
  n.className = "ag-tile-valor";
  n.textContent = valor;
  const r = document.createElement("span");
  r.className = "ag-tile-rotulo";
  r.textContent = rotulo;
  tile.append(n, r);
  return tile;
}

function montarVisaoGeral(dados) {
  const alvo = el("agenda-visao");
  alvo.textContent = "";
  const r = dados.resumo;

  alvo.append(montarTileAgenda(r.obras, "obras na semana"));
  alvo.append(montarTileAgenda(r.pessoas, `${r.rotulo_pessoas} em campo`));
  alvo.append(
    montarTileAgenda(
      r.dia_cheio ? rotuloDia(r.dia_cheio) : "—",
      r.dia_cheio ? `dia mais cheio · ${r.dia_cheio_obras} obras` : "nenhum dia com obra",
    ),
  );
  // Os dois seguintes só existem quando há o que resolver. Tile zerado vira
  // ruído e ensina a ignorar a faixa inteira.
  if (r.sem_responsavel) {
    alvo.append(
      montarTileAgenda(
        r.sem_responsavel,
        agruparPor === "instalador" ? "sem instalador" : "sem empresa",
        "alerta",
      ),
    );
  }
  if (r.conflitos) {
    alvo.append(montarTileAgenda(r.conflitos, "dias com duas obras", "atencao"));
  }
  if (r.sem_data) {
    alvo.append(montarTileAgenda(r.sem_data, "obras sem data", "atencao"));
  }
}

// --- A grade ---------------------------------------------------------------

function montarChipObra(obra, conflito) {
  const chip = document.createElement("button");
  chip.type = "button";
  chip.className = "ag-obra";
  if (conflito) chip.classList.add("ag-obra-conflito");

  const titulo = document.createElement("span");
  titulo.className = "ag-obra-titulo";
  titulo.textContent = obra.title;
  chip.append(titulo);

  if (obra.tipo) {
    const tipo = document.createElement("span");
    tipo.className = "ag-obra-tipo";
    tipo.textContent = obra.tipo;
    chip.append(tipo);
  }
  const abaixo = [];
  if (obra.tower) abaixo.push(`Torre ${obra.tower}`);
  if (obra.state) abaixo.push(obra.state);
  if (abaixo.length) {
    const linha = document.createElement("span");
    linha.className = "ag-obra-meta";
    linha.textContent = abaixo.join(" · ");
    chip.append(linha);
  }

  chip.addEventListener("click", () => abrirObra(obra));
  return chip;
}

function montarGrade(dados) {
  const grade = el("agenda-grade");
  grade.textContent = "";
  grade.style.setProperty("--colunas", dados.dias.length);

  // Canto vazio do cabeçalho: a coluna dos nomes não tem título próprio.
  const canto = document.createElement("div");
  canto.className = "ag-canto";
  canto.textContent = agruparPor === "instalador" ? "Instalador" : "Empresa";
  grade.append(canto);

  for (const dia of dados.dias) {
    const cabecalho = document.createElement("div");
    cabecalho.className = "ag-dia";
    if (dia.fim_de_semana) cabecalho.classList.add("ag-fds");
    if (dia.hoje) cabecalho.classList.add("ag-hoje");

    const nome = document.createElement("span");
    nome.className = "ag-dia-nome";
    nome.textContent = rotuloDia(dia.data).split(" ")[0];
    const numero = document.createElement("strong");
    numero.className = "ag-dia-numero";
    numero.textContent = String(diaDoMes(dia.data)).padStart(2, "0");
    cabecalho.append(nome, numero);

    if (dia.dia_de_envio) {
      // A regra da operação é mandar a agenda na quinta. Marcar o dia é o que
      // o sistema pode fazer com honestidade: ele não envia nada sozinho.
      const envio = document.createElement("span");
      envio.className = "ag-dia-envio";
      envio.textContent = "envio";
      envio.title = "Dia de enviar a agenda da semana";
      cabecalho.append(envio);
    }
    const carga = document.createElement("span");
    carga.className = "ag-dia-carga";
    carga.textContent = dia.obras ? `${dia.obras} obra(s)` : "—";
    cabecalho.append(carga);

    grade.append(cabecalho);
  }

  if (!dados.linhas.length) {
    const vazio = document.createElement("p");
    vazio.className = "ag-vazio";
    vazio.textContent =
      dados.resumo.sem_data > 0
        ? "Nenhuma obra com data nesta semana. As obras sem data não entram na agenda."
        : "Nenhuma obra registrada nesta semana.";
    grade.append(vazio);
    return;
  }

  for (const linha of dados.linhas) {
    const pessoa = document.createElement("div");
    pessoa.className = "ag-pessoa";
    if (linha.sem_responsavel) pessoa.classList.add("ag-pessoa-alerta");
    const nome = document.createElement("span");
    nome.className = "ag-pessoa-nome";
    nome.textContent = linha.nome;
    const sub = document.createElement("span");
    sub.className = "ag-pessoa-carga";
    sub.textContent = `${linha.obras} obra(s) · ${linha.dias_com_obra} dia(s)`;
    pessoa.append(nome, sub);
    grade.append(pessoa);

    for (const celula of linha.celulas) {
      const caixa = document.createElement("div");
      caixa.className = "ag-celula";
      if (celula.conflito) caixa.classList.add("ag-celula-conflito");
      if (!celula.obras.length) caixa.classList.add("ag-celula-vazia");
      for (const obra of celula.obras) {
        caixa.append(montarChipObra(obra, celula.conflito));
      }
      grade.append(caixa);
    }
  }
}

// --- Painel da obra --------------------------------------------------------

function linhaDetalhe(rotulo, valor) {
  if (!valor) return null;
  const item = document.createElement("div");
  item.className = "ag-det-linha";
  const r = document.createElement("span");
  r.className = "ag-det-rotulo";
  r.textContent = rotulo;
  const v = document.createElement("span");
  v.className = "ag-det-valor";
  v.textContent = valor;
  item.append(r, v);
  return item;
}

function abrirObra(obra) {
  el("ag-det-titulo").textContent = obra.title;

  const selos = el("ag-det-selos");
  selos.textContent = "";
  if (obra.tipo) {
    const tipo = document.createElement("span");
    tipo.className = "ag-det-tipo";
    tipo.textContent = obra.tipo;
    selos.append(tipo);
  }
  const prio = document.createElement("span");
  prio.className = `prio prio-${obra.priority}`;
  prio.textContent = ROTULO_PRIO[obra.priority] ?? obra.priority;
  selos.append(prio);
  if (obra.coluna) {
    const coluna = document.createElement("span");
    coluna.className = "ag-det-coluna";
    coluna.textContent = obra.coluna;
    selos.append(coluna);
  }

  const corpo = el("ag-det-corpo");
  corpo.textContent = "";
  const periodo =
    obra.start_date === obra.end_date
      ? rotuloDia(obra.start_date)
      : `${rotuloDia(obra.start_date)} a ${rotuloDia(obra.end_date)}`;
  const linhas = [
    linhaDetalhe("Quando", periodo),
    linhaDetalhe("Instalador", obra.installer),
    linhaDetalhe("Empresa", obra.assignee),
    linhaDetalhe("Torre", obra.tower),
    linhaDetalhe("Estado", obra.state),
    linhaDetalhe("Categoria", obra.category),
    linhaDetalhe("Nº", obra.external_id),
  ].filter(Boolean);
  for (const linha of linhas) corpo.append(linha);

  // Leva ao card no quadro, já filtrado. Sem isso o painel seria um beco: dá
  // a informação e não deixa agir sobre ela.
  el("ag-det-abrir").onclick = () => {
    el("ag-det").close();
    el("kanban-busca").value = obra.external_id || obra.title;
    mostrarView("kanban");
    carregarKanban();
  };

  el("ag-det").showModal();
}

// --- Carga e ações ---------------------------------------------------------

async function carregarSemana() {
  const meu = ++pedidoSemana;
  el("agenda-erro").hidden = true;
  let dados;
  try {
    dados = await api(`/agenda/semana?${paramsSemana().toString()}`);
  } catch (erro) {
    if (meu === pedidoSemana) mostrarErroAgenda(erro.message);
    return;
  }
  if (meu !== pedidoSemana) return; // chegou atrasada; outra já respondeu

  dadosSemana = dados;
  semanaDe = dados.de;
  escreverPeriodo(dados);
  montarVisaoGeral(dados);
  montarGrade(dados);
}

async function carregarListasAgenda() {
  const pares = [
    ["agenda-instalador", "/agenda/instaladores", "Todos os instaladores"],
    ["agenda-empresa", "/agenda/empresas", "Todas as empresas"],
  ];
  for (const [id, rota, rotulo] of pares) {
    const select = el(id);
    if (!select) continue;
    let itens = [];
    try {
      itens = (await api(rota)).itens;
    } catch {
      // Lista é conveniência: sem ela a agenda ainda abre inteira.
    }
    const escolhido = select.value;
    select.textContent = "";
    const todos = document.createElement("option");
    todos.value = "";
    todos.textContent = rotulo;
    select.append(todos);
    for (const item of itens) {
      const opcao = document.createElement("option");
      opcao.value = item.nome;
      opcao.textContent = `${item.nome} (${item.obras})`;
      select.append(opcao);
    }
    select.value = escolhido;
    select.hidden = itens.length === 0;
  }
}

/** Avisa quando há card sem data mas com a data escrita no título. */
async function conferirDatasNoTitulo() {
  const faixa = el("agenda-datas");
  if (!faixa) return;
  let cards = 0;
  try {
    cards = (await api("/agenda/datas-no-titulo")).cards;
  } catch {
    faixa.hidden = true;
    return;
  }
  if (!cards) {
    faixa.hidden = true;
    return;
  }
  el("agenda-datas-texto").textContent =
    `${cards} obra(s) estão fora da agenda por não ter data, mas têm a data escrita no título.`;
  el("agenda-datas-botao").textContent = `Usar a data do título em ${cards}`;
  faixa.hidden = false;
}

async function cliquePreencherDatas() {
  const botao = el("agenda-datas-botao");
  botao.disabled = true;
  try {
    const dados = await api("/agenda/datas-no-titulo", { method: "POST" });
    el("agenda-datas-texto").textContent = `${dados.preenchidos} obra(s) ganharam data e já entram na agenda.`;
    botao.hidden = true;
    await carregarSemana();
    carregarListasAgenda();
  } catch (erro) {
    mostrarErroAgenda(erro.message);
  } finally {
    botao.disabled = false;
  }
}

/** Abre a semana em texto, pronta para ler e colar. */
async function cliqueCopiarAgenda() {
  let dados;
  try {
    dados = await api(`/agenda/texto?${paramsSemana().toString()}`);
  } catch (erro) {
    mostrarErroAgenda(`Não foi possível montar o texto: ${erro.message}`);
    return;
  }
  el("ag-texto-corpo").value = dados.texto;
  el("ag-texto-aviso").textContent = "";
  el("ag-texto").showModal();
  el("ag-texto-corpo").select();
}

/** Copia o texto do diálogo. A área de transferência pode ser negada pelo
 *  navegador; nesse caso o texto fica selecionado e o aviso diz o atalho. */
async function cliqueCopiarTexto() {
  const campo = el("ag-texto-corpo");
  campo.select();
  const aviso = el("ag-texto-aviso");
  try {
    await navigator.clipboard.writeText(campo.value);
    aviso.textContent = "Copiado.";
  } catch {
    aviso.textContent = "Texto selecionado — use Ctrl+C.";
  }
}

function trocarAgrupamento(valor) {
  agruparPor = valor;
  for (const botao of document.querySelectorAll("#agenda-agrupar button")) {
    const ativo = botao.dataset.agrupar === valor;
    botao.classList.toggle("botao-ativo", ativo);
    botao.setAttribute("aria-pressed", String(ativo));
  }
  carregarSemana();
}

function abrirAgenda() {
  carregarListasAgenda();
  conferirDatasNoTitulo();
  carregarSemana();
}

function ligarAgenda() {
  el("agenda-anterior")?.addEventListener("click", () => {
    semanaDe = somarDias(semanaDe || isoHoje(), -7);
    carregarSemana();
  });
  el("agenda-proxima")?.addEventListener("click", () => {
    semanaDe = somarDias(semanaDe || isoHoje(), 7);
    carregarSemana();
  });
  el("agenda-hoje")?.addEventListener("click", () => {
    semanaDe = null;
    carregarSemana();
  });
  for (const botao of document.querySelectorAll("#agenda-agrupar button")) {
    botao.addEventListener("click", () => trocarAgrupamento(botao.dataset.agrupar));
  }
  el("agenda-instalador")?.addEventListener("change", carregarSemana);
  el("agenda-empresa")?.addEventListener("change", carregarSemana);
  el("agenda-copiar")?.addEventListener("click", cliqueCopiarAgenda);
  el("agenda-datas-botao")?.addEventListener("click", cliquePreencherDatas);
  el("ag-det-fechar")?.addEventListener("click", () => el("ag-det").close());
  el("ag-texto-fechar")?.addEventListener("click", () => el("ag-texto").close());
  el("ag-texto-copiar")?.addEventListener("click", cliqueCopiarTexto);
}

ligarNavegacao();
ligarImportacao();
ligarNovoCard();
ligarFiltros();
ligarSelecao();
ligarAssistente();
ligarBackups();
ligarLixeira();
ligarAgenda();
carregarSaude();
carregarDashboard(); // Dashboard é a aba inicial.
