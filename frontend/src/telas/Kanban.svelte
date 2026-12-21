<script>
  import { api, postar, consulta } from "../lib/api.js";
  import {
    app,
    carregarSaude,
    irPara,
    registrarEstadosDoBanco,
    verNaAgenda,
  } from "../lib/estado.svelte.js";
  import { dataLegivel, rotuloDia } from "../lib/formato.js";
  import { indiceDestino, velocidadeBorda } from "../lib/arrasto.js";
  import CardKanban from "../componentes/CardKanban.svelte";
  import EditorColuna from "../componentes/EditorColuna.svelte";
  import IconeStatus from "../componentes/IconeStatus.svelte";
  import Icone from "../componentes/Icone.svelte";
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
    importacao: "",
  });

  function paramsQuadro() {
    return { ...filtro, estado: app.praca };
  }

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

  // Card salvo com data de instalação: a obra já está na agenda, e o aviso
  // leva até ela. { titulo, start_date, instalador } | null
  let naAgenda = $state(null);

  // Alertas do panorama (os mesmos do Consultor), numa faixa fina acima do
  // quadro. Fechar esconde até a próxima vez que a tela abrir.
  let alertas = $state([]);
  let alertasFechados = $state(false);

  async function carregarAlertas() {
    try {
      alertas = (await api(`/painel${consulta({ estado: app.praca })}`)).alertas;
    } catch {
      alertas = []; // faixa de aviso não derruba o quadro
    }
  }

  function aposSalvar(salvo) {
    naAgenda = salvo?.start_date ? salvo : null;
    carregar();
    carregarOpcoes();
  }
  let dialogo = $state(null);

  const totalDoFiltro = $derived(colunas.reduce((soma, c) => soma + c.total, 0));
  const algumFiltro = $derived(Object.values(filtro).some((v) => v.trim() !== ""));
  const visiveis = $derived(colunas.flatMap((c) => c.tickets.map((t) => t.id)));

  async function carregar() {
    const meu = ++pedido;
    try {
      const dados = await api(`/kanban${consulta(paramsQuadro())}`);
      if (meu !== pedido) return; // filtro mudou enquanto isto vinha
      colunas = dados.colunas;
      erro = "";
      carregarAlertas();
    } catch (falha) {
      if (meu !== pedido) return;
      erro = `Falha ao carregar o quadro: ${falha.message}`;
    }
  }

  async function carregarOpcoes() {
    const q = consulta({ estado: app.praca });
    try {
      opcoes = await api(`/filtros${q}`);
      registrarEstadosDoBanco(opcoes.estados);
      // Trocar de praça invalida escolhas de empresa/categoria/torre que só
      // existiam na praça anterior.
      for (const [chave, lista] of [
        ["empresa", opcoes.empresas],
        ["categoria", opcoes.categorias],
        ["torre", opcoes.torres],
      ]) {
        if (filtro[chave] && !(lista ?? []).includes(filtro[chave])) {
          filtro[chave] = "";
        }
      }
    } catch {
      return; // sem opções a barra segue com busca e prioridade
    }
    try {
      // Uma importação só não é escolha: o select não ajuda em nada.
      importacoes = (await api(`/importacoes${q}`)).itens.filter((i) => i.no_quadro > 0);
      if (
        filtro.importacao &&
        !importacoes.some((i) => String(i.id) === filtro.importacao)
      ) {
        filtro.importacao = "";
      }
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

  // --- Rolagem automática --------------------------------------------------
  // Enquanto um card é arrastado, um laço por quadro (requestAnimationFrame)
  // rola o quadro na horizontal e a coluna sob o cursor na vertical, quando o
  // cursor encosta numa borda. A posição vem do `dragover` da janela, que o
  // navegador dispara mesmo com o mouse parado.
  let quadroEl = $state(null);
  let ponteiro = null; // { x, y } do último dragover
  let laco = 0;

  function rastrear(evento) {
    if (arrastando) ponteiro = { x: evento.clientX, y: evento.clientY };
  }

  function rolarSozinho() {
    if (!arrastando || !quadroEl) {
      laco = 0;
      return;
    }
    if (ponteiro) {
      const area = quadroEl.getBoundingClientRect();
      const vx = velocidadeBorda(ponteiro.x, area.left, area.right);
      if (vx) quadroEl.scrollLeft += vx;

      // A coluna sob o cursor rola na vertical do mesmo jeito: coluna de 59
      // cards também esconde o fim dela.
      const corpo = document
        .elementFromPoint(ponteiro.x, ponteiro.y)
        ?.closest(".coluna-corpo");
      if (corpo) {
        const caixa = corpo.getBoundingClientRect();
        const vy = velocidadeBorda(ponteiro.y, caixa.top, caixa.bottom);
        if (vy) corpo.scrollTop += vy;
      }
    }
    laco = requestAnimationFrame(rolarSozinho);
  }

  function pararRolagem() {
    if (laco) cancelAnimationFrame(laco);
    laco = 0;
    ponteiro = null;
  }

  function comecarArrasto(ticket, evento) {
    arrastando = { ...ticket, colunaId: colunaDoTicket(ticket.id) };
    evento.dataTransfer.effectAllowed = "move";
    ponteiro = { x: evento.clientX, y: evento.clientY };
    if (!laco) laco = requestAnimationFrame(rolarSozinho);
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
    pararRolagem();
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
    destinoLote = "";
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
      const dados = await postar(`/tickets/excluir-em-lote${consulta(paramsQuadro())}`, corpo);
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

  // Mover os marcados para uma coluna. Reversível (é só mover de volta), então
  // não pede confirmação como a lixeira pede.
  let destinoLote = $state("");

  async function moverSelecionados() {
    if (!destinoLote || selecionados.size === 0) return;
    const nome = colunas.find((c) => c.id === Number(destinoLote))?.name ?? "";
    try {
      const dados = await postar("/tickets/mover-em-lote", {
        ids: [...selecionados],
        coluna_id: Number(destinoLote),
      });
      sairSelecao();
      await carregar();
      avisoLote = `${dados.movidos} card(s) movido(s) para ${nome}.`;
      erro = "";
    } catch (falha) {
      erro = `Não foi possível mover: ${falha.message}`;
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

  // Reage à troca de praça no topo (e roda na abertura) e a buscas vindas da Agenda/lateral.
  let pracaAnterior = undefined;
  $effect(() => {
    const pracaAtual = app.praca;
    const buscaExterna = app.buscaPedida;
    const avisoImport = app.avisoQuadro;

    if (avisoImport) {
      avisoLote = avisoImport;
      app.avisoQuadro = null;
    }
    if (buscaExterna !== null) {
      filtro.busca = buscaExterna;
      app.buscaPedida = null;
    }
    if (pracaAtual !== pracaAnterior) {
      if (pracaAnterior !== undefined) {
        sairSelecao();
        naAgenda = null;
        alertasFechados = false;
      }
      pracaAnterior = pracaAtual;
      carregarOpcoes();
      carregar();
      return;
    }
    if (buscaExterna !== null) {
      carregar();
    }
  });
</script>

<svelte:window ondragover={rastrear} />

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
      {#each [["instalador", "Todos os instaladores", opcoes.instaladores], ["empresa", "Todas as empresas", opcoes.empresas], ["categoria", "Todas as categorias", opcoes.categorias], ["torre", "Todas as torres", opcoes.torres]] as [chave, rotulo, lista] (chave)}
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

  {#if alertas.length && !alertasFechados}
    {@const pior = alertas.find((a) => a.nivel === "risco") ?? alertas[0]}
    <div class="faixa-alertas {pior.nivel}" role="status">
      <i aria-hidden="true"></i>
      <span class="faixa-texto">
        {pior.texto}{#if alertas.length > 1}<em> · e mais {alertas.length - 1} alerta(s)</em>{/if}
      </span>
      <button class="botao botao-mini" type="button" onclick={() => irPara("consultor")}>
        Ver no Consultor
      </button>
      <button
        class="botao botao-mini botao-discreto"
        type="button"
        aria-label="Fechar alertas"
        onclick={() => (alertasFechados = true)}>✕</button
      >
    </div>
  {/if}

  {#if naAgenda}
    <div class="na-agenda" role="status">
      <span>
        <strong>{naAgenda.titulo}</strong> está na agenda em {rotuloDia(naAgenda.start_date)}{naAgenda.instalador
          ? `, na linha de ${naAgenda.instalador}`
          : ", na linha Sem instalador"}.
      </span>
      <button class="botao botao-mini" type="button" onclick={() => verNaAgenda(naAgenda.start_date)}>
        Ver na agenda
      </button>
      <button
        class="botao botao-mini botao-discreto"
        type="button"
        aria-label="Fechar aviso"
        onclick={() => (naAgenda = null)}>✕</button
      >
    </div>
  {/if}

  <div class="quadro" aria-label="Quadro Kanban" bind:this={quadroEl}>
    {#each colunas as coluna, indice (coluna.id)}
      <section class="coluna">
        <header class="coluna-cabecalho">
          <!-- A última coluna é a que marca conclusão (o backend lê isso pela
               posição). O ícone de status mostra isso — check cheio na
               última — e sem ele reordenar o quadro mudaria o cálculo de lead
               time em silêncio. -->
          <IconeStatus {indice} total={colunas.length} />
          <span class="coluna-nome" title={coluna.name}>{coluna.name}</span>
          <span class="coluna-contagem">{coluna.total}</span>
          {#if coluna.instalacao}
            <!-- A coluna que recebe sozinha as obras com data. Sem o aviso,
                 o card "pularia" de coluna sem explicação. -->
            <span
              class="coluna-instalacao"
              title="Obra com data de instalação vem para esta coluna e aparece na agenda"
            >
              <Icone nome="agenda" tamanho={13} />
              <span class="sr-only">Recebe as obras com data de instalação</span>
            </span>
          {/if}
          <span class="coluna-espaco"></span>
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
              concluido={coluna.id === colunas[colunas.length - 1]?.id}
              aoAbrir={(t) => dialogo.abrirEdicao(t)}
              aoAlternar={alternar}
              aoArrastar={comecarArrasto}
              aoSoltar={() => { arrastando = null; alvo = null; pararRolagem(); }}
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
      <!-- Mover os marcados: escolhe a coluna e confirma no botão ao lado. -->
      <span class="mover">
        <select
          class="campo"
          bind:value={destinoLote}
          disabled={selecionados.size === 0}
          aria-label="Coluna para onde mover os cards marcados"
        >
          <option value="">Mover para…</option>
          {#each colunas as c (c.id)}
            <option value={String(c.id)}>{c.name}</option>
          {/each}
        </select>
        <button
          class="botao"
          type="button"
          disabled={!destinoLote || selecionados.size === 0}
          onclick={moverSelecionados}
        >
          Mover{selecionados.size ? ` ${selecionados.size}` : ""}
        </button>
      </span>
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

  <DialogoCard
    bind:this={dialogo}
    {colunas}
    aoSalvar={aposSalvar}
    instaladores={opcoes.instaladores ?? []}
    empresas={opcoes.empresas ?? []}
    pracaAtiva={app.praca}
  />
</section>

<style>
  .tela {
    display: flex;
    flex-direction: column;
    gap: 14px;
    /* Âncora da barra flutuante do modo de seleção. */
    position: relative;
  }

  /* Barra de visão, como a do Linear: uma fileira rente, sem moldura. Os
     filtros são controles da tela, não um formulário dentro de uma caixa. */
  .barra {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex: none;
  }

  .filtros {
    display: flex;
    align-items: center;
    gap: 6px;
    flex: 1;
    min-width: 0;
    flex-wrap: wrap;
  }

  .busca {
    flex: 0 1 260px;
    min-width: 200px;
  }

  /* Um select fica tão largo quanto a maior opção dele, e nomes de empresa
     esticavam a barra inteira. */
  .filtros select.campo {
    max-width: 176px;
    color: var(--text-2);
  }

  .achados {
    font-size: var(--t-sm);
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
  }

  .aviso-ok {
    color: var(--green);
  }

  .faixa-alertas {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    padding: 4px 6px 4px 12px;
    border-radius: var(--raio);
    font-size: var(--t-md);
    color: var(--text);
  }

  .faixa-alertas i {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex: none;
  }

  .faixa-alertas.risco {
    background: color-mix(in srgb, var(--red) 11%, transparent);
    border: 1px solid color-mix(in srgb, var(--red) 26%, transparent);
  }

  .faixa-alertas.risco i {
    background: var(--red);
  }

  .faixa-alertas.atencao {
    background: color-mix(in srgb, var(--amber) 9%, transparent);
    border: 1px solid color-mix(in srgb, var(--amber) 24%, transparent);
  }

  .faixa-alertas.atencao i {
    background: var(--amber);
  }

  .faixa-texto {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .faixa-texto em {
    font-style: normal;
    color: var(--text-3);
  }

  .na-agenda {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    align-self: flex-start;
    padding: 6px 6px 6px 14px;
    border: 1px solid var(--border-forte);
    border-radius: var(--raio);
    background: var(--surface-2);
    font-size: var(--t-md);
    color: var(--text-2);
  }

  .na-agenda strong {
    color: var(--text);
    font-weight: 500;
  }

  /* position: relative faz o quadro conter também os elementos absolutos
     dos cards (textos para leitor de tela, marcas). Um contêiner de rolagem
     sem posição deixa absoluto escapar, e a tela inteira passava a rolar
     de lado. */
  .quadro {
    position: relative;
    display: flex;
    gap: 10px;
    align-items: flex-start;
    flex: 1;
    min-height: 0;
    overflow-x: auto;
    padding-bottom: 6px;
  }

  /* Coluna é uma raia, não uma caixa: fundo um tom acima, sem borda. A borda
     fica para o card, que é o objeto de verdade. */
  .coluna {
    flex: 0 0 292px;
    display: flex;
    flex-direction: column;
    max-height: 100%;
    background: var(--tinta);
    border-radius: var(--raio-g);
  }

  .coluna-cabecalho {
    display: flex;
    align-items: center;
    gap: 8px;
    height: 40px;
    padding: 0 8px 0 12px;
  }

  .coluna-nome {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-weight: 500;
    font-size: var(--t-md);
  }

  .coluna-contagem {
    font-size: var(--t-md);
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
  }

  .coluna-espaco {
    flex: 1;
  }

  .coluna-instalacao {
    display: inline-flex;
    color: var(--text-3);
  }

  .coluna-menu {
    appearance: none;
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border: none;
    background: transparent;
    color: var(--text-3);
    font-size: 15px;
    line-height: 1;
    border-radius: var(--raio-pequeno);
    cursor: pointer;
    opacity: 0.6;
    transition: opacity 0.12s ease, background 0.12s ease, color 0.12s ease;
  }

  /* O menu da coluna aparece inteiro só quando a raia está em uso: em
     repouso, sete "⋯" no alto do quadro são ruído. Com teclado ele aparece
     no foco, então nada fica escondido de quem não usa mouse. */
  .coluna:hover .coluna-menu,
  .coluna-menu:focus-visible,
  .coluna-menu[aria-expanded="true"] {
    opacity: 1;
  }

  .coluna-menu:hover {
    color: var(--text);
    background: var(--hover);
  }

  .coluna-corpo {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 2px 6px 8px;
    overflow-y: auto;
    min-height: 64px;
    flex: 1;
  }

  /* Onde o card vai cair. Uma linha, não um buraco: o quadro não dança
     enquanto o cursor se move. */
  .marca-drop {
    height: 2px;
    background: var(--brand);
    border-radius: var(--pill);
    margin: -2px 2px;
  }

  .coluna-vazia {
    margin: 0;
    text-align: center;
    color: var(--text-3);
    font-size: var(--t-sm);
    padding: 14px 0;
  }

  .coluna-mais {
    margin: 2px 0 0;
    text-align: center;
    color: var(--text-3);
    font-size: var(--t-xs);
  }

  /* Ainda não é uma coluna: é o convite para criar uma. */
  .coluna-nova {
    flex: 0 0 220px;
    background: transparent;
    border: 1px dashed var(--border-forte);
  }

  .nova-abrir {
    appearance: none;
    width: 100%;
    height: 40px;
    border: none;
    background: transparent;
    color: var(--text-3);
    font: inherit;
    font-weight: 500;
    padding: 0 14px;
    text-align: left;
    border-radius: var(--raio-g);
    cursor: pointer;
    transition: color 0.12s ease, background 0.12s ease;
  }

  .nova-abrir:hover {
    color: var(--text);
    background: var(--hover);
  }

  .nova-form {
    display: grid;
    gap: 8px;
    padding: 10px;
  }

  .nova-nota {
    margin: 0;
    font-size: var(--t-xs);
    line-height: 1.45;
    color: var(--text-3);
  }

  .nova-nota.ruim {
    color: var(--red);
  }

  /* Barra de ação em lote, flutuando como a do Linear ao marcar issues. */
  .selecao {
    position: absolute;
    bottom: 16px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 5;
    display: flex;
    align-items: center;
    gap: 4px;
    width: max-content;
    max-width: calc(100% - 32px);
    flex-wrap: wrap;
    justify-content: center;
    padding: 6px 6px 6px 14px;
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-g);
    background: var(--surface-3);
    box-shadow: var(--sombra-2);
  }

  .mover {
    display: inline-flex;
    gap: 4px;
    padding-right: 6px;
    margin-right: 2px;
    border-right: 1px solid var(--border-forte);
  }

  .mover select.campo {
    max-width: 180px;
  }

  .selecao-contagem {
    font-size: var(--t-md);
    font-weight: 500;
    color: var(--text);
    margin-right: 8px;
    font-variant-numeric: tabular-nums;
  }
</style>
