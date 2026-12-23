<script>
  import { api, postar, corrigir, apagar } from "../lib/api.js";
  import { PRACAS_FIXAS } from "../lib/estado.svelte.js";
  import { tick } from "svelte";
  import DialogoOrcamento from "./DialogoOrcamento.svelte";

  // `instaladores` é o cadastro (Configurações) mais os nomes que só existem
  // nos cards. O instalador é ESCOLHIDO, não digitado: "Gleidson" e "gleidson"
  // seriam duas linhas na agenda e a obra sumiria da linha certa.
  // `empresas` continua sugestão de texto — a importação traz empresa nova.
  let {
    colunas,
    aoSalvar,
    instaladores = [],
    empresas = [],
    pracaAtiva = "",
  } = $props();

  // O valor atual do card entra na lista mesmo fora do cadastro, senão abrir
  // o card mostraria "Sem instalador" e salvar apagaria o nome.
  const opcoesInstalador = $derived(
    form.installer && !instaladores.includes(form.installer)
      ? [...instaladores, form.installer]
      : instaladores,
  );

  // A coluna que recebe as obras com data de instalação, se houver. O
  // diálogo avisa antes de salvar que o card vai andar para ela.
  const colunaInstalacao = $derived(colunas.find((c) => c.instalacao) ?? null);

  let dialogo = $state(null);
  let dialogoOrcamento = $state(null);
  let edicao = $state(null); // null = criando; senão = id do ticket
  let erro = $state("");
  let armado = $state(false);

  // "+ Adicionar instalador…" na própria lista: troca o select por um campo
  // de texto. Ao salvar, o nome entra no cadastro (o mesmo de Configurações)
  // e no card — a agenda ganha a linha dele na hora.
  const NOVO = "__novo__";
  let adicionando = $state(false);
  let novoInstalador = $state("");
  let campoNovo = $state(null);

  let form = $state({
    title: "",
    priority: "media",
    status_id: "",
    assignee: "",
    installer: "",
    start_date: "",
    end_date: "",
    due_date: "",
    category: "",
    address: "",
    point_code: "",
    screens_count: "",
    state: "",
  });

  const opcoesPraca = $derived(
    form.state && !PRACAS_FIXAS.includes(form.state)
      ? [...PRACAS_FIXAS, form.state]
      : PRACAS_FIXAS,
  );

  function zerarNovo() {
    adicionando = false;
    novoInstalador = "";
  }

  async function escolherInstalador(evento) {
    if (evento.currentTarget.value !== NOVO) return;
    form.installer = "";
    adicionando = true;
    await tick();
    campoNovo?.focus();
  }

  /** O nome a gravar no card. Cadastra o instalador novo antes, se for o caso.
   *
   * Nome que já existe com outra caixa ("gleidson") usa o cadastrado: duas
   * grafias seriam duas linhas na agenda e as obras se dividiriam. */
  async function instaladorFinal() {
    if (!adicionando) return form.installer.trim() || null;
    const nome = novoInstalador.trim().replace(/\s+/g, " ");
    if (!nome) throw new Error("Digite o nome do instalador ou volte para a lista.");
    const igual = (n) => n.toLowerCase() === nome.toLowerCase();
    const existente = instaladores.find(igual);
    if (existente) return existente;
    try {
      return (await postar("/instaladores", { nome })).nome;
    } catch (falha) {
      // Cadastrado por outra tela enquanto este diálogo estava aberto.
      const itens = (await api("/instaladores")).itens ?? [];
      const achado = itens.find((i) => igual(i.nome));
      if (achado) return achado.nome;
      throw falha;
    }
  }

  export function abrirNovo() {
    edicao = null;
    erro = "";
    armado = false;
    zerarNovo();
    form = {
      title: "",
      priority: "media",
      status_id: colunas[0]?.id ?? "",
      assignee: "",
      installer: "",
      start_date: "",
      end_date: "",
      due_date: "",
      category: "",
      address: "",
      point_code: "",
      screens_count: "",
      state: pracaAtiva || "",
    };
    dialogo.showModal();
  }

  export function abrirEdicao(ticket) {
    edicao = ticket.id;
    erro = "";
    armado = false;
    zerarNovo();
    const inicio = ticket.start_date ?? "";
    const fim = ticket.end_date ?? "";
    form = {
      title: ticket.title,
      priority: ticket.priority,
      status_id: ticket.status_id ?? "",
      assignee: ticket.assignee ?? "",
      installer: ticket.installer ?? "",
      start_date: inicio,
      // Obra de 1 dia abre com término vazio: remarcar o início não estica
      // nem quebra o período sem o usuário pedir.
      end_date: fim && fim !== inicio ? fim : "",
      due_date: ticket.due_date ?? "",
      category: ticket.category ?? "",
      address: ticket.address ?? "",
      point_code: ticket.point_code ?? "",
      screens_count: ticket.screens_count != null ? String(ticket.screens_count) : "",
      state: ticket.state ?? "",
    };
    dialogo.showModal();
  }

  function aoMudarInicio() {
    if (!form.start_date || (form.end_date && form.end_date < form.start_date)) {
      form.end_date = "";
    }
  }

  /** O período a gravar a partir do início e do término opcional.
   *
   * Vazio limpa as duas pontas. Término vazio vale por obra de um dia.
   * As datas são "aaaa-mm-dd", então comparar o texto é comparar as datas. */
  function periodo() {
    const inicio = form.start_date || form.end_date || null;
    if (!inicio) return { start_date: null, end_date: null };
    const fim = form.end_date || inicio;
    if (fim < inicio) {
      throw new Error("O término não pode ser anterior ao início.");
    }
    return { start_date: inicio, end_date: fim };
  }

  async function salvar(evento) {
    evento.preventDefault();
    const titulo = form.title.trim();
    if (!titulo) return; // o required do input já sinaliza

    try {
      const instalador = await instaladorFinal();
      const intervalo = periodo();
      const uf = (form.state || "").trim().toUpperCase() || null;
      if (edicao === null) {
        // Criar: só manda os opcionais preenchidos.
        const corpo = { title: titulo, priority: form.priority };
        if (form.status_id) corpo.status_id = Number(form.status_id);
        if (form.assignee.trim()) corpo.assignee = form.assignee.trim();
        if (instalador) corpo.installer = instalador;
        if (intervalo.start_date) Object.assign(corpo, intervalo);
        if (form.due_date) corpo.due_date = form.due_date;
        if (form.category.trim()) corpo.category = form.category.trim();
        if (form.address.trim()) corpo.address = form.address.trim();
        if (form.point_code.trim()) corpo.point_code = form.point_code.trim();
        if (String(form.screens_count).trim()) corpo.screens_count = Number(form.screens_count);
        if (uf) corpo.state = uf;
        await postar("/tickets", corpo);
        dialogo.close();
        aoSalvar({ titulo, ...intervalo, instalador });
        return;
      } else {
        // Editar: manda os campos editáveis; vazio limpa o campo. A coluna
        // não entra aqui — ela muda pelo arrasto.
        await corrigir(`/tickets/${edicao}`, {
          title: titulo,
          priority: form.priority,
          assignee: form.assignee.trim() || null,
          installer: instalador,
          ...intervalo,
          due_date: form.due_date || null,
          category: form.category.trim() || null,
          address: form.address.trim() || null,
          point_code: form.point_code.trim() || null,
          screens_count: String(form.screens_count).trim() ? Number(form.screens_count) : null,
          state: uf,
        });
      }
      dialogo.close();
      // Quem abriu o diálogo recebe o que foi gravado: com data, o quadro
      // oferece ir direto à semana da obra na agenda.
      aoSalvar({ titulo, ...intervalo, instalador });
    } catch (falha) {
      erro = `Não foi possível salvar: ${falha.message}`;
    }
  }

  /** Excluir pede confirmação: primeiro clique arma, segundo exclui. */
  async function excluir() {
    if (edicao === null) return;
    if (!armado) {
      armado = true;
      return;
    }
    try {
      await apagar(`/tickets/${edicao}`);
      dialogo.close();
      aoSalvar();
    } catch (falha) {
      erro = `Não foi possível excluir: ${falha.message}`;
      armado = false;
    }
  }
</script>

<dialog class="dialogo" bind:this={dialogo}>
  <form class="form" onsubmit={salvar}>
    <h3>{edicao === null ? "Novo card" : "Editar card"}</h3>

    <label>
      Título
      <input class="campo" type="text" maxlength="300" required bind:value={form.title} />
    </label>

    <div class="par">
      <label>
        Prioridade
        <select class="campo" bind:value={form.priority}>
          <option value="baixa">Baixa</option>
          <option value="media">Média</option>
          <option value="alta">Alta</option>
          <option value="critica">Crítica</option>
        </select>
      </label>

      {#if edicao === null}
        <!-- Criar escolhe a coluna; editar não, porque coluna muda no arrasto. -->
        <label>
          Coluna
          <select class="campo" bind:value={form.status_id}>
            {#each colunas as coluna (coluna.id)}
              <option value={coluna.id}>{coluna.name}</option>
            {/each}
          </select>
        </label>
      {:else}
        <div class="acao-orcamento">
          <span class="rotulo-acao">Orçamento</span>
          <button
            class="botao botao-orcamento"
            type="button"
            onclick={() => dialogoOrcamento?.abrir(edicao)}
          >
            Enviar orçamento
          </button>
        </div>
      {/if}
    </div>

    <!-- Empresa é o `assignee` do banco: a empresa de elevadores dona da
         obra, a mesma regra da importação. Instalador é a pessoa que vai a
         campo — é por ele que a agenda agrupa. -->
    <div class="par">
      <label>
        Empresa de elevador
        <input
          class="campo"
          type="text"
          maxlength="160"
          list="sugestoes-empresa"
          bind:value={form.assignee}
        />
      </label>
      {#if adicionando}
        <label>
          Novo instalador
          <span class="novo">
            <input
              class="campo"
              type="text"
              maxlength="160"
              placeholder="Nome do instalador ou da equipe"
              bind:this={campoNovo}
              bind:value={novoInstalador}
            />
            <button
              class="botao botao-discreto botao-mini"
              type="button"
              title="Voltar para a lista"
              onclick={zerarNovo}>Lista</button
            >
          </span>
        </label>
      {:else}
        <label>
          Instalador
          <select class="campo" bind:value={form.installer} onchange={escolherInstalador}>
            <option value="">Sem instalador</option>
            {#each opcoesInstalador as nome (nome)}
              <option value={nome}>{nome}</option>
            {/each}
            <option value={NOVO}>+ Adicionar instalador…</option>
          </select>
        </label>
      {/if}
    </div>

    <div class="par">
      <label>
        Início da instalação
        <input class="campo" type="date" bind:value={form.start_date} oninput={aoMudarInicio} />
      </label>
      <label>
        Término (opcional)
        <input
          class="campo"
          type="date"
          min={form.start_date || undefined}
          bind:value={form.end_date}
        />
      </label>
    </div>

    <label>
      Endereço
      <input
        class="campo"
        type="text"
        maxlength="300"
        placeholder="Rua, número, bairro…"
        bind:value={form.address}
      />
    </label>

    <div class="par">
      <label>
        Data limite
        <input class="campo" type="date" bind:value={form.due_date} />
      </label>
      <label>
        Praça (UF)
        <select class="campo" bind:value={form.state}>
          <option value="">Sem praça</option>
          {#each opcoesPraca as sigla (sigla)}
            <option value={sigla}>{sigla}</option>
          {/each}
        </select>
      </label>
    </div>

    <div class="par">
      <label>
        Cód. Ponto (NF)
        <input class="campo" type="text" maxlength="40" placeholder="Ex.: 79234" bind:value={form.point_code} />
      </label>
      <label>
        Telas / Elevadores
        <input class="campo" type="number" min="0" max="99" placeholder="Ex.: 3" bind:value={form.screens_count} />
      </label>
    </div>

    <label>
      Categoria
      <input class="campo" type="text" maxlength="80" bind:value={form.category} />
    </label>

    <!-- Dito antes de salvar, não depois: com data, o card vai para a agenda
         e anda para a coluna de instalação marcada. -->
    {#if form.start_date || form.end_date}
      <p class="form-nota">
        {form.start_date && form.end_date && form.end_date > form.start_date
          ? "Ocupa todos os dias desse período na agenda"
          : "Entra na agenda nesse dia (término vazio = 1 dia)"}{(
          adicionando ? novoInstalador : form.installer
        ).trim()
          ? `, na linha de ${(adicionando ? novoInstalador : form.installer).trim()}`
          : ""}.
        {#if colunaInstalacao}
          Se estiver numa coluna anterior, vai para <strong>{colunaInstalacao.name}</strong>.
        {/if}
      </p>
    {/if}

    <datalist id="sugestoes-empresa">
      {#each empresas as nome (nome)}<option value={nome}></option>{/each}
    </datalist>
    {#if adicionando && novoInstalador.trim()}
      <p class="form-nota">
        Ao salvar, <strong>{novoInstalador.trim()}</strong> entra na lista de
        instaladores e ganha uma linha na agenda.
      </p>
    {/if}

    {#if erro}<p class="form-erro">{erro}</p>{/if}

    <div class="acoes">
      {#if edicao !== null}
        <button
          class="botao botao-perigo"
          class:confirmando={armado}
          type="button"
          onclick={excluir}
        >
          {armado ? "Confirmar: vai para a lixeira" : "Excluir"}
        </button>
      {/if}
      <span class="espaco"></span>
      <button class="botao" type="button" onclick={() => dialogo.close()}>Cancelar</button>
      <button class="botao botao-primario" type="submit">
        {edicao === null ? "Criar" : "Salvar"}
      </button>
    </div>
  </form>
</dialog>

<DialogoOrcamento bind:this={dialogoOrcamento} />

<style>
  .acao-orcamento {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }

  .rotulo-acao {
    font-size: var(--t-sm);
    color: var(--text-2);
  }

  .botao-orcamento {
    height: var(--altura-controle);
    width: 100%;
    border-color: var(--brand-linha);
    color: var(--brand-ink);
    background: var(--brand-soft);
    font-weight: 600;
  }

  .botao-orcamento:hover {
    background: var(--brand);
    border-color: var(--brand);
    color: var(--brand-contrast);
  }

  .form {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 20px;
  }

  .form h3 {
    margin: 0 0 2px;
    font-size: var(--t-lg);
    font-weight: 600;
  }

  .form label {
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: var(--t-sm);
    font-weight: 500;
    color: var(--text-2);
  }

  .par {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
  }

  .form-nota {
    margin: -4px 0 0;
    font-size: var(--t-sm);
    line-height: 1.5;
    color: var(--text-3);
  }

  .form-nota strong {
    color: var(--text-2);
    font-weight: 500;
  }

  /* Item de grade não encolhe abaixo do conteúdo por padrão: sem isto, o
     campo do instalador novo empurrava o botão "Lista" para fora do diálogo. */
  .par > label {
    min-width: 0;
  }

  .novo {
    display: flex;
    gap: 4px;
  }

  .novo .campo {
    flex: 1;
    min-width: 0;
  }

  .form-erro {
    margin: 0;
    color: var(--red);
    font-size: 12px;
  }

  .acoes {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 6px -20px -20px;
    padding: 12px 20px;
    border-top: 1px solid var(--border);
  }

  .espaco {
    flex: 1;
  }
</style>
