<script>
  import { api, postar, corrigir, apagar, consulta } from "../lib/api.js";
  import { app, irPara, verNaAgenda } from "../lib/estado.svelte.js";
  import { isoHoje, rotuloDia } from "../lib/formato.js";
  import PastaCaderno from "../componentes/diario/PastaCaderno.svelte";
  import EditorDiario from "../componentes/diario/EditorDiario.svelte";
  import ListaEntradasDiario from "../componentes/diario/ListaEntradasDiario.svelte";

  const CADERNOS = [
    {
      id: "painel_geral",
      titulo: "Painel Geral",
      etiquetaPrevia: "Resumo operacional",
    },
    {
      id: "anotacoes",
      titulo: "Anotações do dia",
      etiquetaPrevia: "Registros diários",
    },
    {
      id: "pauta",
      titulo: "Pauta de reunião",
      etiquetaPrevia: "Reuniões e decisões",
    },
    {
      id: "lembretes",
      titulo: "Importante / Lembretes",
      etiquetaPrevia: "Lembretes prioritários",
    },
  ];

  // null = grade de 4 pastas; string = visão dedicada do caderno aberto
  let cadernoAberto = $state(null);
  let escrevendo = $state(false);
  let busca = $state("");
  let resumo = $state(null);
  let entradas = $state([]);
  let erro = $state("");
  let aviso = $state("");
  let salvando = $state(false);
  let segundos = $state(0);
  let diasContexto = $state(7);
  let editandoId = $state(null);
  let editor = $state(null);

  let form = $state({
    data_referencia: isoHoje(),
    titulo: "",
    conteudo: "",
    topicos: "",
    decisoes: "",
    pendencias: "",
    prioritario: true,
  });

  const visao = $derived(resumo?.panorama ?? null);
  const hoje = $derived(resumo?.hoje ?? null);
  const ia = $derived(resumo?.ia ?? null);
  const contagens = $derived(resumo?.contagens ?? {});
  const previas = $derived(resumo?.previas ?? {});
  const cadernoInfo = $derived(
    CADERNOS.find((c) => c.id === cadernoAberto) ?? CADERNOS[0],
  );

  const entradasFiltradas = $derived.by(() => {
    const termo = busca.trim().toLowerCase();
    if (!termo) return entradas;
    return entradas.filter((item) => {
      const campos = [
        item.titulo,
        item.conteudo,
        item.data_referencia,
        item.detalhes?.topicos,
        item.detalhes?.decisoes,
        item.detalhes?.pendencias,
        item.resposta_ia,
      ];
      return campos.some((valor) => valor && String(valor).toLowerCase().includes(termo));
    });
  });

  $effect(() => {
    if (!salvando || cadernoAberto !== "painel_geral") {
      segundos = 0;
      return;
    }
    const inicio = Date.now();
    const relogio = setInterval(
      () => (segundos = Math.floor((Date.now() - inicio) / 1000)),
      1000,
    );
    return () => clearInterval(relogio);
  });

  function limparForm(paraCaderno = cadernoAberto) {
    editandoId = null;
    form = {
      data_referencia: paraCaderno === "lembretes" ? "" : isoHoje(),
      titulo: "",
      conteudo: "",
      topicos: "",
      decisoes: "",
      pendencias: "",
      prioritario: paraCaderno === "lembretes",
    };
  }

  async function carregarResumo() {
    try {
      const dados = await api(`/diario/resumo${consulta({ estado: app.praca })}`);
      resumo = dados;
      if (dados.ia?.motor === "local" && !dados.ia?.pronto) {
        postar("/ia/aquecer", {}).catch(() => {});
      }
    } catch (falha) {
      erro = `Falha ao carregar o resumo do Diário: ${falha.message}`;
    }
  }

  async function carregarEntradas(alvo = cadernoAberto) {
    if (!alvo) return;
    try {
      const dados = await api(
        `/diario/entradas${consulta({ caderno: alvo, estado: app.praca })}`,
      );
      entradas = dados.itens ?? [];
      erro = "";
    } catch (falha) {
      erro = `Falha ao carregar entradas: ${falha.message}`;
    }
  }

  function abrirCaderno(id, abrirEditor = false) {
    cadernoAberto = id;
    escrevendo = abrirEditor;
    busca = "";
    aviso = "";
    erro = "";
    limparForm(id);
    carregarEntradas(id);
    if (abrirEditor) {
      queueMicrotask(() => editor?.focar());
    }
  }

  function voltarParaDiario() {
    cadernoAberto = null;
    escrevendo = false;
    busca = "";
    editandoId = null;
    aviso = "";
    erro = "";
    carregarResumo();
  }

  function abrirNovaEntrada() {
    aviso = "";
    erro = "";
    limparForm(cadernoAberto);
    escrevendo = true;
    queueMicrotask(() => editor?.focar());
  }

  function iniciarEdicao(item) {
    editandoId = item.id;
    aviso = "";
    erro = "";
    form = {
      data_referencia: item.data_referencia ?? "",
      titulo: item.titulo ?? "",
      conteudo: item.conteudo ?? "",
      topicos: item.detalhes?.topicos ?? "",
      decisoes: item.detalhes?.decisoes ?? "",
      pendencias: item.detalhes?.pendencias ?? "",
      prioritario: Boolean(item.prioritario),
    };
    escrevendo = true;
    queueMicrotask(() => editor?.focar());
  }

  function cancelarEscrita() {
    limparForm(cadernoAberto);
    escrevendo = false;
  }

  async function salvar(evento) {
    evento.preventDefault();
    if (!cadernoAberto) return;
    erro = "";
    aviso = "";
    salvando = true;
    try {
      const detalhes =
        cadernoAberto === "pauta"
          ? {
              topicos: form.topicos.trim() || null,
              decisoes: form.decisoes.trim() || null,
              pendencias: form.pendencias.trim() || null,
            }
          : null;

      if (editandoId !== null) {
        await corrigir(`/diario/entradas/${editandoId}`, {
          data_referencia: form.data_referencia || null,
          titulo: form.titulo.trim() || null,
          conteudo: form.conteudo.trim(),
          detalhes,
          prioritario: cadernoAberto === "lembretes" ? form.prioritario : undefined,
        });
        aviso = "Registro atualizado.";
      } else {
        const corpo = {
          caderno: cadernoAberto,
          data_referencia: form.data_referencia || null,
          titulo: form.titulo.trim() || null,
          conteudo: form.conteudo.trim(),
          detalhes,
          prioritario: cadernoAberto === "lembretes" ? form.prioritario : false,
          state: app.praca || null,
          gerar_cruzamento: cadernoAberto === "painel_geral",
          dias_contexto: Number(diasContexto) || 7,
        };
        const criado = await postar("/diario/entradas", corpo);
        aviso =
          cadernoAberto === "painel_geral" && criado.resposta_ia
            ? "Anotação salva com leitura cruzada."
            : "Registro salvo no Diário.";
      }
      limparForm(cadernoAberto);
      escrevendo = false;
      await Promise.all([carregarEntradas(cadernoAberto), carregarResumo()]);
    } catch (falha) {
      erro = falha.message;
    } finally {
      salvando = false;
    }
  }

  async function alternarConcluido(item) {
    try {
      await corrigir(`/diario/entradas/${item.id}`, { concluido: !item.concluido });
      await Promise.all([carregarEntradas(cadernoAberto), carregarResumo()]);
    } catch (falha) {
      erro = falha.message;
    }
  }

  async function remover(id) {
    try {
      await apagar(`/diario/entradas/${id}`);
      if (editandoId === id) {
        limparForm(cadernoAberto);
        escrevendo = false;
      }
      aviso = "Registro excluído.";
      await Promise.all([carregarEntradas(cadernoAberto), carregarResumo()]);
    } catch (falha) {
      erro = falha.message;
    }
  }

  function seguirAlerta(alerta) {
    if (alerta.destino === "agenda") verNaAgenda(isoHoje());
    else irPara("kanban");
  }

  $effect(() => {
    void app.praca;
    aviso = "";
    erro = "";
    carregarResumo();
    if (cadernoAberto) carregarEntradas(cadernoAberto);
  });
</script>

<section class="view diario">
  {#if cadernoAberto === null}
    <!-- Tela inicial do Diário: grade de 4 pastas digitais -->
    <header class="diario-topo">
      <div>
        <h2>Diário operacional</h2>
        <p class="sub">
          {app.praca ? `Praça ${app.praca}` : "Todas as praças"} · Clique em uma pasta para abrir o caderno
        </p>
      </div>
      <div class="topo-acoes">
        <span class="selo-local">Dados locais</span>
        <button class="botao botao-mini" type="button" onclick={carregarResumo}>
          Atualizar
        </button>
      </div>
    </header>

    {#if erro}<p class="erro">{erro}</p>{/if}

    <div class="grade-pastas" aria-label="Cadernos do Diário">
      {#each CADERNOS as c (c.id)}
        <PastaCaderno
          caderno={c}
          ativo={false}
          quantidade={contagens[c.id] ?? 0}
          previa={previas[c.id] ?? null}
          visao={c.id === "painel_geral" ? visao : null}
          hoje={c.id === "painel_geral" ? hoje : null}
          aoSelecionar={(id) => abrirCaderno(id, false)}
          aoAdicionar={(id) => abrirCaderno(id, true)}
        />
      {/each}
    </div>
  {:else}
    <!-- Visão dedicada do caderno aberto (estilo bloco de notas / referência) -->
    <div class="caderno-visao">
      <header class="caderno-topo">
        <div class="caderno-titulo-grupo">
          <h2 class="caderno-titulo">{cadernoInfo.titulo}</h2>
          <span class="caderno-sub">
            {app.praca ? `Praça ${app.praca}` : "Todas as praças"} ·
            {entradas.length === 1 ? "1 entrada" : `${entradas.length} entradas`}
          </span>
        </div>

        <div class="caderno-acoes">
          <button class="btn-voltar" type="button" onclick={voltarParaDiario}>
            <span aria-hidden="true">←</span> Diário
          </button>
          <button
            class="btn-nova-entrada"
            type="button"
            onclick={abrirNovaEntrada}
            disabled={escrevendo && editandoId === null}
          >
            + Nova entrada
          </button>
        </div>
      </header>

      {#if !escrevendo}
        <div class="barra-busca">
          <input
            class="campo-busca"
            type="search"
            aria-label="Buscar em {cadernoInfo.titulo}"
            placeholder="Buscar em {cadernoInfo.titulo}…"
            bind:value={busca}
          />
          {#if busca}
            <button
              class="btn-limpar-busca"
              type="button"
              aria-label="Limpar busca"
              onclick={() => (busca = "")}
            >
              ×
            </button>
          {/if}
        </div>
      {/if}

      {#if erro}<p class="erro">{erro}</p>{/if}
      {#if aviso}<p class="aviso-ok">{aviso}</p>{/if}

      {#if cadernoAberto === "painel_geral" && visao}
        <section class="bloco-contexto" aria-label="Resumo automático do Kanban e Agenda">
          <div class="bloco-cab">
            <h3>Resumo ao vivo (Kanban + Agenda)</h3>
            <span class="selo-leitura">
              {ia?.habilitada
                ? ia.motor === "local"
                  ? `Local · ${ia.modelo || "modelo"}`
                  : "Gemini · internet"
                : "IA desligada"}
            </span>
          </div>

          <div class="kpis">
            <div class="kpi">
              <span class="kpi-rotulo">Em aberto</span>
              <strong class="kpi-valor">{visao.abertas}</strong>
              <span class="kpi-sub">de {visao.total} no total</span>
            </div>
            <div class="kpi">
              <span class="kpi-rotulo">Críticas em aberto</span>
              <strong class="kpi-valor" class:txt-risco={visao.criticas_abertas > 0}>
                {visao.criticas_abertas}
              </strong>
              <span class="kpi-sub">{visao.prazo_vencido} com prazo vencido</span>
            </div>
            <div class="kpi">
              <span class="kpi-rotulo">Instalações na semana</span>
              <strong class="kpi-valor">{visao.instalacoes_semana}</strong>
              <span class="kpi-sub">{visao.sem_data} obra(s) sem data</span>
            </div>
            <div class="kpi">
              <span class="kpi-rotulo">Hoje na agenda</span>
              <strong class="kpi-valor">{hoje?.instalacoes?.length ?? 0}</strong>
              <span class="kpi-sub">{hoje?.data ? rotuloDia(hoje.data) : "—"}</span>
            </div>
          </div>

          {#if visao.alertas?.length}
            <ul class="alertas">
              {#each visao.alertas as alerta (alerta.texto)}
                <li class="alerta {alerta.nivel}">
                  <i aria-hidden="true"></i>
                  <span>{alerta.texto}</span>
                  <button
                    class="botao botao-discreto botao-mini"
                    type="button"
                    onclick={() => seguirAlerta(alerta)}
                  >
                    {alerta.destino === "agenda" ? "Abrir agenda" : "Ver no quadro"}
                  </button>
                </li>
              {/each}
            </ul>
          {/if}
        </section>
      {/if}

      {#if escrevendo}
        <EditorDiario
          bind:this={editor}
          cadernoAtivo={cadernoAberto}
          {cadernoInfo}
          praca={app.praca}
          bind:form
          {editandoId}
          bind:diasContexto
          {ia}
          {salvando}
          {segundos}
          aoSalvar={salvar}
          aoCancelar={cancelarEscrita}
        />
      {:else}
        <ListaEntradasDiario
          {cadernoInfo}
          entradas={entradasFiltradas}
          temBusca={busca.trim().length > 0}
          aoNovaEntrada={abrirNovaEntrada}
          aoLimparBusca={() => (busca = "")}
          aoEditar={iniciarEdicao}
          aoExcluir={remover}
          aoAlternarConcluido={alternarConcluido}
        />
      {/if}
    </div>
  {/if}
</section>

<style>
  .diario {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-width: 0;
  }

  .diario-topo {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .diario-topo h2 {
    margin: 0;
    font-size: var(--t-lg);
    font-weight: 600;
  }

  .sub {
    margin: 3px 0 0;
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .topo-acoes {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .selo-local {
    font-size: var(--t-xs);
    font-weight: 600;
    color: var(--green);
    background: color-mix(in srgb, var(--green) 14%, transparent);
    border: 1px solid color-mix(in srgb, var(--green) 32%, transparent);
    border-radius: var(--pill);
    padding: 3px 10px;
  }

  /* Grade principal das pastas: 2 colunas em desktop/tablet, 1 em mobile. */
  .grade-pastas {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
  }

  @media (max-width: 680px) {
    .grade-pastas {
      grid-template-columns: 1fr;
      gap: 14px;
    }
  }

  /* Visão dedicada do caderno aberto */
  .caderno-visao {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-width: 0;
    animation: entrar 0.16s ease-out;
  }

  .caderno-topo {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }

  .caderno-titulo-grupo {
    display: flex;
    flex-direction: column;
    gap: 3px;
    min-width: 0;
  }

  .caderno-titulo {
    margin: 0;
    font-size: clamp(22px, 2.8vw, 30px);
    font-weight: 700;
    letter-spacing: -0.025em;
    line-height: 1.15;
    color: var(--text);
  }

  .caderno-sub {
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .caderno-acoes {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }

  .btn-voltar {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 36px;
    padding: 0 12px;
    border: 1px solid transparent;
    border-radius: var(--pill);
    background: transparent;
    color: var(--text-2);
    font-family: var(--fonte);
    font-size: var(--t-sm);
    font-weight: 500;
    cursor: pointer;
    transition: background 0.14s ease, color 0.14s ease;
  }

  .btn-voltar:hover {
    background: var(--hover);
    color: var(--text);
  }

  .btn-voltar:focus-visible {
    outline: 2px solid var(--foco);
    outline-offset: 2px;
  }

  .btn-nova-entrada {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    height: 38px;
    padding: 0 18px;
    border-radius: var(--pill);
    border: 1px solid transparent;
    background: var(--brand);
    color: var(--brand-contrast);
    font-family: var(--fonte);
    font-size: var(--t-sm);
    font-weight: 600;
    cursor: pointer;
    box-shadow: var(--sombra-1);
    transition: background 0.14s ease, transform 0.14s ease;
  }

  .btn-nova-entrada:hover:not(:disabled) {
    background: var(--brand-forte);
    transform: translateY(-1px);
  }

  .btn-nova-entrada:disabled {
    opacity: 0.55;
    cursor: default;
  }

  .btn-nova-entrada:focus-visible {
    outline: 2px solid var(--foco);
    outline-offset: 2px;
  }

  .barra-busca {
    position: relative;
    width: 100%;
    max-width: 340px;
  }

  .campo-busca {
    width: 100%;
    height: 38px;
    padding: 0 34px 0 16px;
    border-radius: var(--pill);
    border: 1px solid var(--border-forte);
    background: var(--surface-2);
    color: var(--text);
    font-family: var(--fonte);
    font-size: var(--t-sm);
    outline: none;
    transition: border-color 0.14s ease, box-shadow 0.14s ease;
  }

  .campo-busca::placeholder {
    color: var(--text-3);
  }

  .campo-busca:focus {
    border-color: var(--brand);
    box-shadow: 0 0 0 3px var(--brand-soft);
  }

  .btn-limpar-busca {
    position: absolute;
    right: 8px;
    top: 50%;
    transform: translateY(-50%);
    width: 22px;
    height: 22px;
    border-radius: 50%;
    border: none;
    background: transparent;
    color: var(--text-3);
    font-size: 15px;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .btn-limpar-busca:hover {
    background: var(--hover);
    color: var(--text);
  }

  @keyframes entrar {
    from {
      opacity: 0;
      transform: translateY(4px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .caderno-visao,
    .btn-voltar,
    .btn-nova-entrada,
    .campo-busca {
      animation: none;
      transition: none;
    }

    .btn-nova-entrada:hover:not(:disabled) {
      transform: none;
    }
  }

  .bloco-contexto {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 14px 16px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--fundo-cartao);
  }

  .bloco-cab {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .bloco-cab h3 {
    margin: 0;
    font-size: var(--t-md);
    font-weight: 600;
  }

  .selo-leitura {
    font-size: var(--t-xs);
    color: var(--text-2);
    border: 1px solid var(--border-forte);
    border-radius: var(--pill);
    padding: 2px 9px;
  }

  .kpis {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  @media (max-width: 820px) {
    .kpis {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  .kpi {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 10px 12px;
    border: 1px solid var(--border);
    border-radius: var(--raio-pequeno);
    background: var(--surface-2);
  }

  .kpi-rotulo {
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .kpi-valor {
    font-size: var(--t-xl);
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }

  .kpi-sub {
    font-size: var(--t-xs);
    color: var(--text-2);
  }

  .txt-risco {
    color: var(--red);
  }

  .alertas {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .alerta {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 7px 10px;
    border-radius: var(--raio-pequeno);
    border: 1px solid var(--border);
    background: var(--surface-2);
    font-size: var(--t-sm);
    flex-wrap: wrap;
  }

  .alerta i {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex: none;
    background: var(--amber);
  }

  .alerta.risco i {
    background: var(--red);
  }

  .alerta span {
    flex: 1;
    min-width: 0;
  }

  .aviso-ok {
    margin: 0;
    font-size: var(--t-sm);
    color: var(--green);
  }
</style>
