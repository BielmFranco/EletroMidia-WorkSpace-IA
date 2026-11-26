<script>
  import { api, postar, consulta } from "../lib/api.js";
  import { app, carregarSaude } from "../lib/estado.svelte.js";
  import { dataLegivel } from "../lib/formato.js";
  import { indiceDestino } from "../lib/arrasto.js";
  import CardKanban from "../componentes/CardKanban.svelte";
  import EditorColuna from "../componentes/EditorColuna.svelte";
  import DialogoCard from "../componentes/DialogoCard.svelte";

  // O filtro inteiro roda no servidor: a rota devolve no máximo 200 cards por
  // coluna, então filtrar no navegador acharia só dentro do que já veio.
  let filtro = $state({
    busca: "",
    prioridade: "",
    instalador: "",
    empresa: "",
    categoria: "",
    torre: "",
    estado: "",
    importacao: "",
    de: "",
    ate: "",
  });

  let colunas = $state([]);
  let opcoes = $state({});
  let importacoes = $state([]);
  let erro = $state("");
  let avisoLote = $state("");
  let pedido = 0;
  let timerBusca = null;

  // Arrasto. Guardar o ticket (e não o nó do DOM) deixa a posição ser
  // calculada sem o componente mexer no DOM que o Svelte governa.
  let arrastando = $state(null);
  let alvo = $state(null); // { colunaId, indice }

  // Modo de seleção, como a seleção de mensagens do WhatsApp.
  let modoSelecao = $state(false);
  let selecionados = $state(new Set());
  let confirmandoLote = $state(false);
  let armadoFiltro = $state(false);

  let menuAberto = $state(null); // id da coluna com o editor aberto
  let dialogo = $state(null);

  const totalDoFiltro = $derived(colunas.reduce((soma, c) => soma + c.total, 0));
  const algumFiltro = $derived(Object.values(filtro).some((v) => v.trim() !== ""));
  const visiveis = $derived(colunas.flatMap((c) => c.tickets.map((t) => t.id)));

  async function carregar() {
    const meu = ++pedido;
    try {
      const dados = await api(`/kanban${consulta(filtro)}`);
      if (meu !== pedido) return; // filtro mudou enquanto isto vinha
      colunas = dados.colunas;
      erro = "";
    } catch (falha) {
      if (meu !== pedido) return;
      erro = `Falha ao carregar o quadro: ${falha.message}`;
    }
  }

  async function carregarOpcoes() {
    try {
      opcoes = await api("/filtros");
    } catch {
      return; // sem opções a barra segue com busca e prioridade
    }
    try {
      // Uma importação só não é escolha: o select não ajuda em nada.
      importacoes = (await api("/importacoes")).itens.filter((i) => i.no_quadro > 0);
    } catch {
      /* idem */
    }
  }

  function buscar() {
    // Busca com um respiro (debounce): não recarrega a cada tecla.
    clearTimeout(timerBusca);
    timerBusca = setTimeout(carregar, 250);
  }

  function limparFiltros() {
    for (const chave of Object.keys(filtro)) filtro[chave] = "";
    carregar();
  }

  // --- Arrasto -------------------------------------------------------------

  function comecarArrasto(ticket, evento) {
    arrastando = { ...ticket, colunaId: colunaDoTicket(ticket.id) };
    evento.dataTransfer.effectAllowed = "move";
  }

  function colunaDoTicket(id) {
    return colunas.find((c) => c.tickets.some((t) => t.id === id))?.id ?? null;
  }

  /** Índice de destino a partir do Y do cursor dentro da coluna.
   *
   * Só lê o DOM; a conta em si fica em lib/arrasto.js, onde dá para testar. */
  function posicaoNaColuna(corpo, y, colunaId) {
    const cards = [...corpo.querySelectorAll(".card")];
    const caixas = cards.map((c) => {
      const r = c.getBoundingClientRect();
      return { top: r.top, height: r.height };
    });
    const origem =
      arrastando?.colunaId === colunaId
        ? cards.findIndex((c) => Number(c.dataset.id) === arrastando.id)
        : -1;
    return indiceDestino(caixas, y, origem);
  }

  function sobre(evento, coluna) {
    if (!arrastando) return;
    evento.preventDefault(); // permite o drop
    alvo = {
      colunaId: coluna.id,
      indice: posicaoNaColuna(evento.currentTarget, evento.clientY, coluna.id),
    };
  }

  async function soltar(evento, coluna) {
    evento.preventDefault();
    const movido = arrastando;
    const destino = alvo;
    arrastando = null;
    alvo = null;
    if (!movido || !destino) return;

    try {
      await postar(`/tickets/${movido.id}/mover`, {
        coluna_id: coluna.id,
        posicao: destino.indice,
      });
      erro = "";
    } catch (falha) {
      erro = `Não foi possível mover o card: ${falha.message}`;
    }
    // Reconcilia contagem e ordem com o servidor. Barato com a paginação.
    carregar();
  }

  // --- Modo de seleção -----------------------------------------------------

  function entrarSelecao() {
    modoSelecao = true;
    selecionados = new Set();
    confirmandoLote = false;
    armadoFiltro = false;
    avisoLote = "";
    menuAberto = null;
  }

  function sairSelecao() {
    modoSelecao = false;
    selecionados = new Set();
    confirmandoLote = false;
    armadoFiltro = false;
  }

  function alternar(ticket) {
    const novo = new Set(selecionados);
    if (novo.has(ticket.id)) novo.delete(ticket.id);
    else novo.add(ticket.id);
    selecionados = novo;
    confirmandoLote = false; // mudou a escolha: o "confirmar" não vale mais
  }

  function selecionarTodos() {
    const todosMarcados = visiveis.length > 0 && selecionados.size >= visiveis.length;
    selecionados = todosMarcados ? new Set() : new Set(visiveis);
    confirmandoLote = false;
  }

  async function mandarParaLixeira(corpo) {
    try {
      const dados = await postar(`/tickets/excluir-em-lote${consulta(filtro)}`, corpo);
      sairSelecao();
      await carregar();
      carregarOpcoes();
      avisoLote = `${dados.excluidos} card(s) na lixeira. Dá para restaurar lá.`;
      erro = "";
    } catch (falha) {
      erro = falha.message;
      confirmandoLote = false;
      armadoFiltro = false;
    }
  }

  /** Primeiro clique arma, segundo manda — como o excluir de um card só. */
  function excluirSelecionados() {
    if (selecionados.size === 0) return;
    if (!confirmandoLote) {
      confirmandoLote = true;
      return;
    }
    mandarParaLixeira({ ids: [...selecionados] });
  }

  /** A saída para conjuntos grandes: tudo que bate no filtro, visível ou não. */
  function excluirDoFiltro() {
    if (!armadoFiltro) {
      armadoFiltro = true;
      return;
    }
    mandarParaLixeira({ esperado: totalDoFiltro });
  }

  // O quadro mostra no máximo 200 por coluna. Quando o filtro acha mais do que
  // está na tela, marcar "todos" não seria todos — por isso a saída aparece
  // só aqui, dizendo o número de verdade.
  const escondidos = $derived(totalDoFiltro - visiveis.length);

  // --- Colunas -------------------------------------------------------------

  async function aposMudarColunas(movidos) {
    menuAberto = null;
    if (movidos) avisoLote = `${movidos} card(s) mudaram de coluna.`;
    await carregar();
    carregarSaude(); // a tela de configurações conta as colunas do quadro
  }

  let nomeNovaColuna = $state("");
  let criandoColuna = $state(false);
  let erroNovaColuna = $state("");

  async function criarColuna(evento) {
    evento.preventDefault();
    const nome = nomeNovaColuna.trim();
    if (!nome) return;
    try {
      await postar("/colunas", { nome });
      nomeNovaColuna = "";
      criandoColuna = false;
      erroNovaColuna = "";
      aposMudarColunas();
    } catch (falha) {
      erroNovaColuna = falha.message;
    }
  }

  // A Agenda pode mandar o usuário para cá já procurando por uma obra.
  $effect(() => {
    if (app.buscaPedida !== null) {
      filtro.busca = app.buscaPedida;
      app.buscaPedida = null;
      carregar();
    }
  });

  carregarOpcoes();
  carregar();
</script>

<section class="view tela">
  <div class="barra">
    <div class="filtros">
      <input
        class="campo busca"
        type="search"
        placeholder="Buscar por título, responsável, Nº, Estado…"
        bind:value={filtro.busca}
        oninput={buscar}
      />
      <select class="campo" bind:value={filtro.prioridade} onchange={carregar}>
        <option value="">Todas as prioridades</option>
        <option value="critica">Crítica</option>
        <option value="alta">Alta</option>
        <option value="media">Média</option>
        <option value="baixa">Baixa</option>
      </select>

      <!-- Os selects abaixo saem dos valores que existem no banco; sem valor
           nenhum, a tela os esconde. Lista fixa seria dado inventado. -->
      {#each [["instalador", "Todos os instaladores", opcoes.instaladores], ["empresa", "Todas as empresas", opcoes.empresas], ["categoria", "Todas as categorias", opcoes.categorias], ["torre", "Todas as torres", opcoes.torres], ["estado", "Todos os estados", opcoes.estados]] as [chave, rotulo, lista] (chave)}
        {#if lista?.length}
          <select class="campo" bind:value={filtro[chave]} onchange={carregar}>
            <option value="">{rotulo}</option>
            {#each lista as valor (valor)}
              <option value={valor}>{valor}</option>
            {/each}
          </select>
        {/if}
      {/each}

      {#if importacoes.length > 1}
        <select class="campo" bind:value={filtro.importacao} onchange={carregar}>
          <option value="">Todas as importações</option>
          {#each importacoes as imp (imp.id)}
            <option value={String(imp.id)}>
              {imp.arquivo} — {dataLegivel(imp.quando).split(",")[0]} ({imp.no_quadro})
            </option>
          {/each}
        </select>
      {/if}

      <label class="data"><span>De</span>
        <input class="campo" type="date" bind:value={filtro.de} onchange={carregar} />
      </label>
      <label class="data"><span>Até</span>
        <input class="campo" type="date" bind:value={filtro.ate} onchange={carregar} />
      </label>

      {#if algumFiltro}
        <button class="botao" type="button" onclick={limparFiltros}>Limpar filtros</button>
        <span class="achados">{totalDoFiltro} card(s) no filtro</span>
      {/if}

      <button
        class="botao"
        class:botao-ativo={modoSelecao}
        type="button"
        aria-pressed={modoSelecao}
        onclick={() => (modoSelecao ? sairSelecao() : entrarSelecao())}
      >Selecionar</button>
    </div>

    <button class="botao botao-primario" type="button" onclick={() => dialogo.abrirNovo()}>
      + Novo card
    </button>
  </div>

  {#if erro}<p class="erro">{erro}</p>{/if}
  {#if avisoLote}<p class="erro aviso-ok">{avisoLote}</p>{/if}

  <div class="quadro" aria-label="Quadro Kanban">
    {#each colunas as coluna, indice (coluna.id)}
      <section class="coluna">
        <header class="coluna-cabecalho">
          <span class="coluna-nome" title={coluna.name}>{coluna.name}</span>
          <span class="coluna-contagem">{coluna.total}</span>
          <!-- A última coluna é a que marca conclusão (o backend lê isso pela
               posição). Sem o selo, reordenar o quadro mudaria o cálculo de
               lead time em silêncio. -->
          {#if indice === colunas.length - 1}
            <span class="coluna-selo" title="Card que chega nesta coluna é marcado como concluído">
              conclui
            </span>
          {/if}
          {#if !modoSelecao}
            <button
              class="coluna-menu"
              type="button"
              aria-label="Editar a coluna {coluna.name}"
              aria-expanded={menuAberto === coluna.id}
              onclick={() => (menuAberto = menuAberto === coluna.id ? null : coluna.id)}
            >⋯</button>
          {/if}
        </header>

        {#if menuAberto === coluna.id}
          {#key coluna.id}
            <EditorColuna {coluna} {indice} total={colunas.length} {colunas} aoMudar={aposMudarColunas} />
          {/key}
        {/if}

        <div
          class="coluna-corpo"
          role="list"
          ondragover={(e) => sobre(e, coluna)}
          ondrop={(e) => soltar(e, coluna)}
        >
          {#each coluna.tickets as ticket, i (ticket.id)}
            {#if alvo?.colunaId === coluna.id && alvo.indice === i}
              <div class="marca-drop"></div>
            {/if}
            <CardKanban
              {ticket}
              {modoSelecao}
              selecionado={selecionados.has(ticket.id)}
              aoAbrir={(t) => dialogo.abrirEdicao(t)}
              aoAlternar={alternar}
              aoArrastar={comecarArrasto}
              aoSoltar={() => { arrastando = null; alvo = null; }}
            />
          {/each}
          {#if alvo?.colunaId === coluna.id && alvo.indice >= coluna.tickets.length}
            <div class="marca-drop"></div>
          {/if}

          {#if coluna.total === 0}
            <p class="coluna-vazia">Vazia</p>
          {/if}
          <!-- Quando há mais cards do que o quadro mostra, avisa quantos
               ficaram de fora. -->
          {#if coluna.total > coluna.tickets.length}
            <p class="coluna-mais">+ {coluna.total - coluna.tickets.length} não mostrados</p>
          {/if}
        </div>
      </section>
    {/each}

    <!-- Bloco "+ Nova coluna" no fim do quadro, onde o Trello põe o dele. -->
    {#if !modoSelecao}
      <section class="coluna coluna-nova">
        {#if criandoColuna}
          <form class="nova-form" onsubmit={criarColuna}>
            <input
              class="campo"
              type="text"
              maxlength="80"
              required
              placeholder="Nome da coluna"
              aria-label="Nome da nova coluna"
              bind:value={nomeNovaColuna}
            />
            <button class="botao botao-mini botao-primario" type="submit">Criar</button>
            <!-- Dito antes do clique, não depois: a coluna do fim é a que
                 marca conclusão. -->
            <p class="nova-nota" class:ruim={erroNovaColuna}>
              {erroNovaColuna ||
                (colunas.length
                  ? "Entra no fim do quadro e passa a ser a coluna que conclui."
                  : "Primeira coluna do quadro.")}
            </p>
          </form>
        {:else}
          <button class="nova-abrir" type="button" onclick={() => (criandoColuna = true)}>
            + Nova coluna
          </button>
        {/if}
      </section>
    {/if}
  </div>

  <!-- Barra do modo de seleção. Flutua sobre o quadro, como a que o WhatsApp
       mostra ao marcar mensagens: aparecer e sumir não pode empurrar o filtro
       nem encolher o quadro. -->
  {#if modoSelecao}
    <div class="selecao">
      <span class="selecao-contagem">
        {selecionados.size === 0
          ? "Marque os cards pela bolinha ao lado"
          : `${selecionados.size} selecionado(s)`}
      </span>
      <button class="botao botao-discreto" type="button" onclick={selecionarTodos}>
        {selecionados.size >= visiveis.length && visiveis.length > 0
          ? "Desmarcar todos"
          : `Selecionar os ${visiveis.length} da tela`}
      </button>
      {#if escondidos > 0}
        <button
          class="botao botao-discreto"
          class:confirmando={armadoFiltro}
          type="button"
          onclick={excluirDoFiltro}
        >
          {armadoFiltro
            ? `Confirmar: ${totalDoFiltro} card(s) para a lixeira`
            : `Mandar os ${totalDoFiltro} do filtro, inclusive os ${escondidos} fora da tela`}
        </button>
      {/if}
      <button
        class="botao botao-perigo"
        class:confirmando={confirmandoLote}
        type="button"
        disabled={selecionados.size === 0}
        onclick={excluirSelecionados}
      >
        {confirmandoLote
          ? `Confirmar: ${selecionados.size} para a lixeira`
          : selecionados.size
            ? `Enviar ${selecionados.size} para a lixeira`
            : "Enviar para a lixeira"}
      </button>
      <button class="botao botao-discreto" type="button" onclick={sairSelecao}>Cancelar</button>
    </div>
  {/if}

  <DialogoCard bind:this={dialogo} {colunas} aoSalvar={carregar} />
</section>

<style>
  .tela {
    display: flex;
    flex-direction: column;
    gap: 16px;
    /* Âncora da barra flutuante do modo de seleção. */
    position: relative;
  }

  .barra {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    flex: none;
  }

  .filtros {
    display: flex;
    align-items: center;
    gap: 10px;
    flex: 1;
    min-width: 0;
    flex-wrap: wrap;
  }

  .busca {
    min-width: 230px;
  }

  .data {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--text-2);
  }

  .achados {
    font-size: 12px;
    color: var(--text-2);
    align-self: center;
  }

  .aviso-ok {
    color: var(--green);
  }

  .quadro {
    display: flex;
    gap: 16px;
    align-items: flex-start;
    flex: 1;
    min-height: 0;
    overflow-x: auto;
    padding-bottom: 8px;
  }

  .coluna {
    flex: 0 0 272px;
    display: flex;
    flex-direction: column;
    max-height: 100%;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--raio);
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.28);
  }

  .coluna-cabecalho {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 7px;
    padding: 13px 14px;
    border-bottom: 1px solid var(--border);
  }

  .coluna-nome {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-weight: 600;
    font-size: 13px;
  }

  .coluna-contagem {
    min-width: 22px;
    text-align: center;
    font-size: 12px;
    color: var(--text-2);
    background: var(--surface-2);
    border-radius: 999px;
    padding: 1px 8px;
    font-variant-numeric: tabular-nums;
  }

  .coluna-selo {
    font-size: 9px;
    font-weight: 650;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-3);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 1px 6px;
  }

  .coluna-menu {
    appearance: none;
    border: none;
    background: transparent;
    color: var(--text-3);
    font-size: 16px;
    line-height: 1;
    padding: 2px 4px;
    border-radius: var(--raio-pequeno);
    cursor: pointer;
  }

  .coluna-menu:hover {
    color: var(--text);
    background: var(--surface-2);
  }

  .coluna-menu:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  .coluna-corpo {
    display: flex;
    flex-direction: column;
    gap: 9px;
    padding: 12px;
    overflow-y: auto;
    min-height: 80px;
    flex: 1;
  }

  /* Onde o card vai cair. Uma linha, não um buraco: o quadro não dança
     enquanto o cursor se move. */
  .marca-drop {
    height: 2px;
    background: var(--brand);
    border-radius: 999px;
    margin: -4px 0;
  }

  .coluna-vazia {
    margin: 0;
    text-align: center;
    color: var(--text-3);
    font-size: 12px;
    padding: 12px 0;
  }

  .coluna-mais {
    margin: 0;
    text-align: center;
    color: var(--text-3);
    font-size: 11px;
  }

  /* Tracejado porque ainda não é uma coluna: é o convite para criar uma. */
  .coluna-nova {
    flex: 0 0 212px;
    background: transparent;
    border-style: dashed;
    box-shadow: none;
  }

  .nova-abrir {
    appearance: none;
    width: 100%;
    border: none;
    background: transparent;
    color: var(--text-2);
    font: inherit;
    font-weight: 550;
    font-size: 13px;
    padding: 15px 12px;
    text-align: left;
    border-radius: var(--raio);
    cursor: pointer;
  }

  .nova-abrir:hover {
    color: var(--text);
    background: var(--surface);
  }

  .nova-form {
    display: grid;
    gap: 8px;
    padding: 12px;
  }

  .nova-nota {
    margin: 0;
    font-size: 11px;
    line-height: 1.4;
    color: var(--text-2);
  }

  .nova-nota.ruim {
    color: var(--red);
  }

  .selecao {
    position: absolute;
    bottom: 18px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 5;
    display: flex;
    align-items: center;
    gap: 6px;
    width: max-content;
    max-width: calc(100% - 32px);
    flex-wrap: wrap;
    justify-content: center;
    padding: 7px 8px 7px 16px;
    border: 1px solid var(--border-forte);
    border-radius: 999px;
    background: var(--surface);
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.5);
  }

  .selecao-contagem {
    font-size: 12.5px;
    font-weight: 550;
    color: var(--text-2);
    margin-right: 6px;
    font-variant-numeric: tabular-nums;
  }

  .selecao .botao-perigo {
    padding: 7px 14px;
    font-size: 12.5px;
  }
</style>
