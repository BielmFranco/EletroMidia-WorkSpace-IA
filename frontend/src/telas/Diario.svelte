<script>
  import { api, postar, corrigir, apagar, consulta } from "../lib/api.js";
  import { app, irPara, verNaAgenda } from "../lib/estado.svelte.js";
  import { isoHoje, rotuloDia, dataLegivel } from "../lib/formato.js";
  import { markdownSeguro } from "../lib/markdown.js";

  const CADERNOS = [
    {
      id: "painel_geral",
      titulo: "Painel Geral",
      subtitulo: "Resumo do quadro + leitura cruzada com IA",
      especial: true,
    },
    {
      id: "anotacoes",
      titulo: "Anotações do dia",
      subtitulo: "Registro livre por data e observações de campo",
    },
    {
      id: "pauta",
      titulo: "Pauta de reunião",
      subtitulo: "Data, tópicos, decisões e pendências",
    },
    {
      id: "lembretes",
      titulo: "Importante / Lembretes",
      subtitulo: "Notas prioritárias sem data obrigatória",
    },
  ];

  let cadernoAtivo = $state("painel_geral");
  let resumo = $state(null);
  let entradas = $state([]);
  let erro = $state("");
  let aviso = $state("");
  let salvando = $state(false);
  let segundos = $state(0);
  let diasContexto = $state(7);
  let editandoId = $state(null);

  // Formulário compartilhado entre os cadernos (limpo ao trocar de card).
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
  const cadernoInfo = $derived(
    CADERNOS.find((c) => c.id === cadernoAtivo) ?? CADERNOS[0],
  );

  $effect(() => {
    if (!salvando || cadernoAtivo !== "painel_geral") {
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

  function limparForm(paraCaderno = cadernoAtivo) {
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

  async function carregarEntradas(alvo = cadernoAtivo) {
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

  function trocarCaderno(id) {
    if (cadernoAtivo === id) return;
    cadernoAtivo = id;
    aviso = "";
    erro = "";
    limparForm(id);
    carregarEntradas(id);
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
  }

  async function salvar(evento) {
    evento.preventDefault();
    erro = "";
    aviso = "";
    salvando = true;
    try {
      const detalhes =
        cadernoAtivo === "pauta"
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
          prioritario: cadernoAtivo === "lembretes" ? form.prioritario : undefined,
        });
        aviso = "Registro atualizado.";
      } else {
        const corpo = {
          caderno: cadernoAtivo,
          data_referencia: form.data_referencia || null,
          titulo: form.titulo.trim() || null,
          conteudo: form.conteudo.trim(),
          detalhes,
          prioritario: cadernoAtivo === "lembretes" ? form.prioritario : false,
          state: app.praca || null,
          gerar_cruzamento: cadernoAtivo === "painel_geral",
          dias_contexto: Number(diasContexto) || 7,
        };
        const criado = await postar("/diario/entradas", corpo);
        aviso =
          cadernoAtivo === "painel_geral" && criado.resposta_ia
            ? "Anotação salva com leitura cruzada."
            : "Registro salvo no Diário.";
      }
      limparForm(cadernoAtivo);
      await Promise.all([carregarEntradas(cadernoAtivo), carregarResumo()]);
    } catch (falha) {
      erro = falha.message;
    } finally {
      salvando = false;
    }
  }

  async function alternarConcluido(item) {
    try {
      await corrigir(`/diario/entradas/${item.id}`, { concluido: !item.concluido });
      await carregarEntradas(cadernoAtivo);
    } catch (falha) {
      erro = falha.message;
    }
  }

  async function remover(id) {
    try {
      await apagar(`/diario/entradas/${id}`);
      if (editandoId === id) limparForm(cadernoAtivo);
      await Promise.all([carregarEntradas(cadernoAtivo), carregarResumo()]);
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
    carregarEntradas(cadernoAtivo);
  });
</script>

<section class="view diario">
  <header class="diario-topo">
    <div>
      <h2>Diário operacional</h2>
      <p class="sub">
        {app.praca ? `Praça ${app.praca}` : "Todas as praças"} · Cadernos livres com leitura cruzada no Painel Geral
      </p>
    </div>
    <button class="botao botao-mini" type="button" onclick={() => { carregarResumo(); carregarEntradas(); }}>
      Atualizar
    </button>
  </header>

  <!-- 4 cards de cadernos temáticos -->
  <div class="grade-cadernos" role="tablist" aria-label="Cadernos do Diário">
    {#each CADERNOS as c (c.id)}
      <button
        type="button"
        role="tab"
        aria-selected={cadernoAtivo === c.id}
        class="caderno-card"
        class:ativo={cadernoAtivo === c.id}
        class:especial={c.especial}
        onclick={() => trocarCaderno(c.id)}
      >
        <span class="caderno-cab">
          <strong>{c.titulo}</strong>
          <span class="caderno-qtd">{contagens[c.id] ?? 0}</span>
        </span>
        <span class="caderno-sub">{c.subtitulo}</span>
      </button>
    {/each}
  </div>

  {#if erro}<p class="erro">{erro}</p>{/if}
  {#if aviso}<p class="aviso-ok">{aviso}</p>{/if}

  <!-- Resumo ao vivo de Kanban + Agenda exclusivo do Painel Geral -->
  {#if cadernoAtivo === "painel_geral" && visao}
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
              <button class="botao botao-discreto botao-mini" type="button" onclick={() => seguirAlerta(alerta)}>
                {alerta.destino === "agenda" ? "Abrir agenda" : "Ver no quadro"}
              </button>
            </li>
          {/each}
        </ul>
      {/if}
    </section>
  {/if}

  <!-- Formulário do caderno ativo -->
  <form class="cartao editor" onsubmit={salvar}>
    <div class="editor-topo">
      <h3>{editandoId ? `Editando em ${cadernoInfo.titulo}` : cadernoInfo.titulo}</h3>
      {#if cadernoAtivo === "painel_geral"}
        <label class="janela-ctx">
          Cruzar com os últimos
          <select class="campo campo-mini" bind:value={diasContexto} aria-label="Dias de contexto do Diário">
            <option value={7}>7 dias</option>
            <option value={14}>14 dias</option>
            <option value={30}>30 dias</option>
          </select>
        </label>
      {/if}
    </div>

    {#if cadernoAtivo === "anotacoes"}
      <div class="par">
        <label>
          Data
          <input class="campo" type="date" bind:value={form.data_referencia} />
        </label>
        <label>
          Título (opcional)
          <input class="campo" type="text" maxlength="200" placeholder="Ex.: Visita técnica Recife" bind:value={form.titulo} />
        </label>
      </div>
      <label>
        Anotação do dia
        <textarea
          class="campo area"
          rows="4"
          required
          placeholder="O que aconteceu hoje, decisões tomadas, observações de campo…"
          bind:value={form.conteudo}
        ></textarea>
      </label>
    {:else if cadernoAtivo === "pauta"}
      <div class="par">
        <label>
          Data da reunião
          <input class="campo" type="date" bind:value={form.data_referencia} />
        </label>
        <label>
          Assunto / Reunião
          <input class="campo" type="text" maxlength="200" placeholder="Ex.: Alinhamento semanal de obras" bind:value={form.titulo} />
        </label>
      </div>
      <label>
        Tópicos
        <textarea class="campo area" rows="2" placeholder="Pontos a tratar…" bind:value={form.topicos}></textarea>
      </label>
      <div class="par">
        <label>
          Decisões
          <textarea class="campo area" rows="2" placeholder="O que ficou definido…" bind:value={form.decisoes}></textarea>
        </label>
        <label>
          Pendências
          <textarea class="campo area" rows="2" placeholder="Quem faz o quê e até quando…" bind:value={form.pendencias}></textarea>
        </label>
      </div>
      <label>
        Notas livres (opcional)
        <textarea class="campo area" rows="2" placeholder="Contexto adicional da reunião…" bind:value={form.conteudo}></textarea>
      </label>
    {:else if cadernoAtivo === "lembretes"}
      <label>
        Lembrete
        <input
          class="campo"
          type="text"
          required
          placeholder="Ex.: Cobrar laudo da obra Antares antes de quinta"
          bind:value={form.conteudo}
        />
      </label>
      <div class="par-inline">
        <label class="campo-curto">
          Data (opcional)
          <input class="campo" type="date" bind:value={form.data_referencia} />
        </label>
        <label class="check">
          <input type="checkbox" bind:checked={form.prioritario} />
          Marcar como prioritário
        </label>
      </div>
    {:else}
      <label>
        Anotação livre para cruzar com Kanban, Agenda e Diário
        <textarea
          class="campo area"
          rows="3"
          required
          placeholder="Ex.: Preciso falar com o Gleidson sobre a obra Marques do Recife na reunião de quinta…"
          bind:value={form.conteudo}
        ></textarea>
      </label>
    {/if}

    <div class="editor-acoes">
      {#if editandoId !== null}
        <button class="botao botao-discreto" type="button" onclick={() => limparForm(cadernoAtivo)}>
          Cancelar edição
        </button>
      {/if}
      {#if salvando && cadernoAtivo === "painel_geral"}
        <span class="espera">
          <span class="anel" aria-hidden="true"></span>
          Gerando leitura cruzada… {segundos}s
        </span>
      {/if}
      <span class="espaco"></span>
      <button class="botao botao-primario" type="submit" disabled={salvando}>
        {#if editandoId !== null}
          Salvar alteração
        {:else if cadernoAtivo === "painel_geral"}
          {ia?.habilitada ? "Salvar e cruzar com a IA" : "Salvar anotação"}
        {:else}
          Salvar
        {/if}
      </button>
    </div>
  </form>

  <!-- Histórico de entradas do caderno ativo -->
  <section class="historico" aria-label="Entradas de {cadernoInfo.titulo}">
    {#if !entradas.length}
      <p class="vazia">Nenhum registro em {cadernoInfo.titulo} ainda.</p>
    {:else}
      <ul class="lista-entradas">
        {#each entradas as item (item.id)}
          <li class="entrada" class:concluida={item.concluido} class:prioritaria={item.prioritario && !item.concluido}>
            <div class="entrada-topo">
              <div class="entrada-meta">
                {#if item.caderno === "lembretes"}
                  <input
                    type="checkbox"
                    checked={item.concluido}
                    aria-label="Marcar lembrete como concluído"
                    onchange={() => alternarConcluido(item)}
                  />
                {/if}
                {#if item.data_referencia}
                  <span class="tag-data">{rotuloDia(item.data_referencia)}</span>
                {/if}
                {#if item.state}
                  <span class="tag-uf">{item.state}</span>
                {/if}
                {#if item.prioritario && item.caderno === "lembretes"}
                  <span class="tag-prio">Prioritário</span>
                {/if}
                {#if item.titulo}
                  <strong class="entrada-titulo">{item.titulo}</strong>
                {/if}
              </div>
              <div class="entrada-botoes">
                {#if item.caderno !== "painel_geral"}
                  <button class="botao botao-discreto botao-mini" type="button" onclick={() => iniciarEdicao(item)}>
                    Editar
                  </button>
                {/if}
                <button class="botao botao-discreto botao-mini" type="button" onclick={() => remover(item.id)}>
                  Excluir
                </button>
              </div>
            </div>

            {#if item.conteudo}
              <p class="entrada-texto">{item.conteudo}</p>
            {/if}

            {#if item.detalhes}
              <dl class="pauta-blocos">
                {#if item.detalhes.topicos}
                  <dt>Tópicos</dt>
                  <dd>{item.detalhes.topicos}</dd>
                {/if}
                {#if item.detalhes.decisoes}
                  <dt>Decisões</dt>
                  <dd>{item.detalhes.decisoes}</dd>
                {/if}
                {#if item.detalhes.pendencias}
                  <dt>Pendências</dt>
                  <dd>{item.detalhes.pendencias}</dd>
                {/if}
              </dl>
            {/if}

            <!-- Leitura automática da IA salva junto da anotação (sempre apenas sugestão) -->
            {#if item.resposta_ia}
              <aside class="leitura-ia" aria-label="Leitura automática da IA">
                <div class="leitura-cab">
                  <span class="leitura-selo">Leitura automática · sugestão (não altera o quadro)</span>
                  {#if item.ia_motor}
                    <span class="leitura-motor">
                      {item.ia_motor === "local" ? `Local · ${item.ia_modelo || "modelo"}` : "Gemini"}
                    </span>
                  {/if}
                </div>
                <div class="leitura-corpo">{@html markdownSeguro(item.resposta_ia)}</div>
              </aside>
            {:else if item.ia_erro}
              <p class="leitura-aviso">{item.ia_erro}</p>
            {/if}

            {#if item.created_at}
              <span class="entrada-hora">Registrado em {dataLegivel(item.created_at)}</span>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  </section>
</section>

<style>
  .diario {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .diario-topo {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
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

  .grade-cadernos {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  @media (max-width: 960px) {
    .grade-cadernos {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  .caderno-card {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 12px 14px;
    border: 1px solid var(--border);
    border-radius: var(--raio);
    background: var(--fundo-cartao);
    color: var(--text);
    text-align: left;
    cursor: pointer;
    font: inherit;
    transition: border-color 0.12s ease, background 0.12s ease;
  }

  .caderno-card:hover {
    background: var(--card-hover);
    border-color: var(--border-forte);
  }

  .caderno-card.ativo {
    border-color: var(--brand-linha);
    box-shadow: 0 0 0 1px var(--brand-linha);
  }

  .caderno-cab {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: var(--t-md);
  }

  .caderno-qtd {
    font-size: var(--t-xs);
    color: var(--text-2);
    background: var(--tinta-forte);
    padding: 1px 7px;
    border-radius: var(--pill);
    font-variant-numeric: tabular-nums;
  }

  .caderno-sub {
    font-size: var(--t-xs);
    color: var(--text-3);
    line-height: 1.4;
  }

  .bloco-contexto {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 14px 16px;
    border: 1px solid var(--border);
    border-radius: var(--raio);
    background: var(--fundo-cartao);
  }

  .bloco-cab {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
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
  }

  .editor {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 16px;
    max-width: none;
  }

  .editor-topo {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .editor-topo h3 {
    margin: 0;
    font-size: var(--t-md);
    font-weight: 600;
  }

  .janela-ctx {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: var(--t-sm);
    color: var(--text-2);
  }

  .campo-mini {
    height: 26px;
    padding: 0 8px;
    font-size: var(--t-xs);
  }

  .editor label:not(.janela-ctx):not(.check) {
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: var(--t-sm);
    color: var(--text-2);
  }

  .par {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }

  .par-inline {
    display: flex;
    align-items: flex-end;
    gap: 16px;
    flex-wrap: wrap;
  }

  .campo-curto {
    width: 190px;
  }

  .check {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    height: var(--altura-controle);
    font-size: var(--t-sm);
    color: var(--text-2);
    cursor: pointer;
  }

  .area {
    height: auto;
    min-height: 64px;
    padding: 8px 10px;
    resize: vertical;
    line-height: 1.5;
  }

  .editor-acoes {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .espaco {
    flex: 1;
  }

  .espera {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: var(--t-sm);
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
  }

  .anel {
    width: 13px;
    height: 13px;
    border-radius: 50%;
    border: 2px solid var(--border-forte);
    border-top-color: var(--brand);
    animation: girar 0.8s linear infinite;
  }

  @keyframes girar {
    to {
      transform: rotate(360deg);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .anel {
      animation: none;
    }
  }

  .aviso-ok {
    margin: 0;
    font-size: var(--t-sm);
    color: var(--green);
  }

  .vazia {
    margin: 6px 0;
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .lista-entradas {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .entrada {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 14px 16px;
    border: 1px solid var(--border);
    border-radius: var(--raio);
    background: var(--fundo-cartao);
  }

  .entrada.prioritaria {
    border-left: 3px solid var(--brand);
  }

  .entrada.concluida {
    opacity: 0.65;
  }

  .entrada.concluida .entrada-texto {
    text-decoration: line-through;
  }

  .entrada-topo {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .entrada-meta {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .tag-data,
  .tag-uf,
  .tag-prio {
    font-size: var(--t-xs);
    padding: 1px 7px;
    border-radius: var(--pill);
    border: 1px solid var(--border-forte);
    color: var(--text-2);
  }

  .tag-prio {
    border-color: var(--brand-linha);
    color: var(--brand-ink);
  }

  .entrada-titulo {
    font-size: var(--t-md);
    font-weight: 600;
  }

  .entrada-botoes {
    display: flex;
    gap: 6px;
  }

  .entrada-texto {
    margin: 0;
    font-size: var(--t-md);
    line-height: 1.55;
    white-space: pre-wrap;
  }

  .pauta-blocos {
    display: grid;
    grid-template-columns: 96px 1fr;
    gap: 6px 12px;
    margin: 2px 0 0;
    font-size: var(--t-sm);
  }

  .pauta-blocos dt {
    color: var(--text-3);
    font-weight: 500;
  }

  .pauta-blocos dd {
    margin: 0;
    white-space: pre-wrap;
    color: var(--text);
  }

  .leitura-ia {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 10px 12px;
    border-radius: var(--raio-pequeno);
    border: 1px dashed var(--brand-linha);
    background: var(--brand-soft);
  }

  .leitura-cab {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }

  .leitura-selo {
    font-size: var(--t-xs);
    font-weight: 600;
    color: var(--brand-ink);
  }

  .leitura-motor {
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .leitura-corpo {
    font-size: var(--t-sm);
    line-height: 1.55;
    color: var(--text);
  }

  .leitura-corpo :global(p) {
    margin: 0 0 6px;
  }

  .leitura-corpo :global(p:last-child) {
    margin-bottom: 0;
  }

  .leitura-aviso {
    margin: 0;
    font-size: var(--t-xs);
    color: var(--amber);
  }

  .entrada-hora {
    font-size: var(--t-xs);
    color: var(--text-3);
  }
</style>
