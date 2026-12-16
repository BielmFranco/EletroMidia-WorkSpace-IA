<script>
  import { tick } from "svelte";

  let {
    cadernoAtivo,
    cadernoInfo,
    praca = "",
    form = $bindable(),
    editandoId = null,
    diasContexto = $bindable(7),
    ia = null,
    salvando = false,
    segundos = 0,
    aoSalvar,
    aoCancelar,
  } = $props();

  let primeiroCampo = $state(null);

  const contagemPalavras = $derived.by(() => {
    const texto = (form.conteudo ?? "").trim();
    if (!texto) return 0;
    return texto.split(/\s+/).length;
  });

  export async function focar() {
    await tick();
    primeiroCampo?.focus();
    primeiroCampo?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }
</script>

<form class="folha-editor" class:modo-bloco={cadernoAtivo === "anotacoes"} onsubmit={aoSalvar}>
  <div class="folha-topo">
    <div class="folha-meta">
      <span class="folha-etiqueta">
        {editandoId !== null ? `Editando · ${cadernoInfo.titulo}` : `Nova entrada · ${cadernoInfo.titulo}`}
      </span>
      <span class="folha-praca">{praca ? `Praça ${praca}` : "Todas as praças"}</span>
    </div>

    <div class="folha-controles">
      {#if cadernoAtivo === "anotacoes" || cadernoAtivo === "pauta"}
        <label class="data-inline">
          <span class="sr-only">Data</span>
          <input
            class="campo campo-data-pill"
            type="date"
            aria-label={cadernoAtivo === "pauta" ? "Data da reunião" : "Data"}
            bind:value={form.data_referencia}
          />
        </label>
      {:else if cadernoAtivo === "painel_geral"}
        <label class="janela-ctx">
          Cruzar últimos
          <select class="campo campo-mini" bind:value={diasContexto} aria-label="Dias de contexto do Diário">
            <option value={7}>7 dias</option>
            <option value={14}>14 dias</option>
            <option value={30}>30 dias</option>
          </select>
        </label>
      {/if}
    </div>
  </div>

  {#if cadernoAtivo === "anotacoes"}
    <div class="bloco-corpo">
      <input
        class="bloco-titulo"
        type="text"
        maxlength="200"
        aria-label="Título (opcional)"
        placeholder="Título da anotação (opcional)"
        bind:value={form.titulo}
      />
      <div class="bloco-divisoria" aria-hidden="true"></div>
      <textarea
        class="bloco-texto"
        rows="12"
        required
        aria-label="Anotação do dia"
        placeholder="Comece a escrever livremente… O que aconteceu hoje, decisões tomadas, observações de campo…"
        bind:this={primeiroCampo}
        bind:value={form.conteudo}
      ></textarea>
    </div>
  {:else if cadernoAtivo === "pauta"}
    <div class="bloco-corpo">
      <input
        class="bloco-titulo"
        type="text"
        maxlength="200"
        aria-label="Assunto / Reunião"
        placeholder="Assunto / Reunião (ex.: Alinhamento semanal de obras)"
        bind:this={primeiroCampo}
        bind:value={form.titulo}
      />
      <div class="bloco-divisoria" aria-hidden="true"></div>

      <div class="campos-estruturados">
        <label class="campo-bloco">
          <span>Tópicos</span>
          <textarea class="campo area" rows="3" placeholder="Pontos a tratar…" bind:value={form.topicos}></textarea>
        </label>
        <div class="par">
          <label class="campo-bloco">
            <span>Decisões</span>
            <textarea class="campo area" rows="3" placeholder="O que ficou definido…" bind:value={form.decisoes}></textarea>
          </label>
          <label class="campo-bloco">
            <span>Pendências</span>
            <textarea class="campo area" rows="3" placeholder="Quem faz o quê e até quando…" bind:value={form.pendencias}></textarea>
          </label>
        </div>
        <label class="campo-bloco">
          <span>Notas livres (opcional)</span>
          <textarea class="campo area" rows="3" placeholder="Contexto adicional da reunião…" bind:value={form.conteudo}></textarea>
        </label>
      </div>
    </div>
  {:else if cadernoAtivo === "lembretes"}
    <div class="bloco-corpo">
      <input
        class="bloco-titulo"
        type="text"
        required
        aria-label="Lembrete"
        placeholder="Ex.: Cobrar laudo da obra Antares antes de quinta…"
        bind:this={primeiroCampo}
        bind:value={form.conteudo}
      />
      <div class="bloco-divisoria" aria-hidden="true"></div>
      <div class="par-inline">
        <label class="campo-bloco campo-curto">
          <span>Data (opcional)</span>
          <input class="campo" type="date" bind:value={form.data_referencia} />
        </label>
        <label class="check">
          <input type="checkbox" bind:checked={form.prioritario} />
          Marcar como prioritário
        </label>
      </div>
    </div>
  {:else}
    <div class="bloco-corpo">
      <textarea
        class="bloco-texto bloco-texto-medio"
        rows="7"
        required
        aria-label="Anotação livre para cruzar com Kanban, Agenda e Diário"
        placeholder="Escreva uma anotação livre para cruzar com Kanban, Agenda e Diário… Ex.: Preciso falar com o Gleidson sobre a obra Marques do Recife na reunião de quinta…"
        bind:this={primeiroCampo}
        bind:value={form.conteudo}
      ></textarea>
    </div>
  {/if}

  <div class="folha-rodape">
    <div class="rodape-info">
      {#if salvando && cadernoAtivo === "painel_geral"}
        <span class="espera">
          <span class="anel" aria-hidden="true"></span>
          Gerando leitura cruzada… {segundos}s
        </span>
      {:else if cadernoAtivo === "anotacoes" || cadernoAtivo === "painel_geral"}
        <span class="contador-palavras">
          {contagemPalavras === 0
            ? "Bloco de notas pronto para escrever"
            : contagemPalavras === 1
              ? "1 palavra"
              : `${contagemPalavras} palavras`}
        </span>
      {/if}
    </div>

    <div class="rodape-acoes">
      <button class="botao botao-discreto" type="button" onclick={aoCancelar} disabled={salvando}>
        Cancelar
      </button>
      <button class="botao-salvar" type="submit" disabled={salvando}>
        {#if editandoId !== null}
          Salvar alteração
        {:else if cadernoAtivo === "painel_geral"}
          {ia?.habilitada ? "Salvar e cruzar com a IA" : "Salvar anotação"}
        {:else}
          Salvar anotação
        {/if}
      </button>
    </div>
  </div>
</form>

<style>
  .folha-editor {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 22px 26px;
    border: 1px solid var(--border-forte);
    border-radius: 16px;
    background: var(--fundo-cartao);
    box-shadow: var(--sombra-1);
    min-width: 0;
  }

  .folha-topo {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
  }

  .folha-meta {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .folha-etiqueta {
    font-size: var(--t-xs);
    font-weight: 600;
    letter-spacing: 0.02em;
    color: var(--text-2);
  }

  .folha-praca {
    font-size: var(--t-xs);
    color: var(--text-3);
    border: 1px solid var(--border-forte);
    border-radius: var(--pill);
    padding: 2px 9px;
  }

  .folha-controles {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .data-inline {
    display: inline-flex;
    align-items: center;
  }

  .campo-data-pill {
    height: 30px;
    padding: 0 10px;
    border-radius: var(--pill);
    font-size: var(--t-xs);
  }

  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
  }

  .janela-ctx {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: var(--t-xs);
    color: var(--text-2);
  }

  .campo-mini {
    height: 28px;
    padding: 0 10px;
    border-radius: var(--pill);
    font-size: var(--t-xs);
  }

  .bloco-corpo {
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-width: 0;
  }

  .bloco-titulo {
    width: 100%;
    border: none;
    background: transparent;
    color: var(--text);
    font-family: var(--fonte);
    font-size: clamp(19px, 2.2vw, 24px);
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.3;
    padding: 2px 0;
    outline: none;
  }

  .bloco-titulo::placeholder {
    color: var(--text-3);
    font-weight: 500;
  }

  .bloco-divisoria {
    height: 1px;
    background: var(--border);
  }

  .bloco-texto {
    width: 100%;
    min-height: 300px;
    border: none;
    background: transparent;
    color: var(--text);
    font-family: var(--fonte);
    font-size: 15px;
    line-height: 1.75;
    padding: 4px 0;
    resize: vertical;
    outline: none;
  }

  .bloco-texto-medio {
    min-height: 180px;
  }

  .bloco-texto::placeholder {
    color: var(--text-3);
  }

  .campos-estruturados {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .campo-bloco {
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

  @media (max-width: 640px) {
    .folha-editor {
      padding: 16px;
    }

    .par {
      grid-template-columns: 1fr;
    }
  }

  .par-inline {
    display: flex;
    align-items: flex-end;
    gap: 16px;
    flex-wrap: wrap;
  }

  .campo-curto {
    width: 190px;
    max-width: 100%;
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
    min-height: 76px;
    padding: 10px 12px;
    resize: vertical;
    line-height: 1.55;
  }

  .folha-rodape {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding-top: 14px;
    border-top: 1px solid var(--border);
  }

  .rodape-info {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .contador-palavras {
    font-size: var(--t-xs);
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
  }

  .rodape-acoes {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .botao-salvar {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    height: 36px;
    padding: 0 20px;
    border-radius: var(--pill);
    border: 1px solid transparent;
    background: var(--brand);
    color: var(--brand-contrast);
    font-family: var(--fonte);
    font-size: var(--t-sm);
    font-weight: 600;
    cursor: pointer;
    transition: background 0.14s ease, transform 0.14s ease;
  }

  .botao-salvar:hover:not(:disabled) {
    background: var(--brand-forte);
  }

  .botao-salvar:focus-visible {
    outline: 2px solid var(--foco);
    outline-offset: 2px;
  }

  .botao-salvar:disabled {
    opacity: 0.6;
    cursor: not-allowed;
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
    .anel,
    .botao-salvar {
      animation: none;
      transition: none;
    }
  }
</style>
