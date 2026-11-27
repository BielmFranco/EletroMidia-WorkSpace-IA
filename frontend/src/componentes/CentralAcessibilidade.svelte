<script>
  // Central de Acessibilidade: tema, brilho, opacidade e tamanho da fonte,
  // num painel que abre do ícone do cabeçalho. O que muda aqui vale para a
  // interface inteira e fica salvo nesta máquina (lib/preferencias).
  import { tick } from "svelte";
  import Icone from "./Icone.svelte";
  import {
    preferencias,
    restaurarPadrao,
    FONTES,
    BRILHO,
    OPACIDADE,
    PADRAO,
  } from "../lib/preferencias.svelte.js";

  let aberto = $state(false);
  let botao = $state(null);
  let painel = $state(null);

  const mudou = $derived(
    Object.keys(PADRAO).some((chave) => preferencias[chave] !== PADRAO[chave]),
  );

  async function alternar() {
    aberto = !aberto;
    if (aberto) {
      await tick();
      painel?.querySelector("button, input")?.focus();
    }
  }

  function fechar({ devolverFoco = true } = {}) {
    if (!aberto) return;
    aberto = false;
    if (devolverFoco) botao?.focus();
  }

  // Fecha no Esc e no clique fora — como todo menu de cabeçalho.
  function tecla(evento) {
    if (evento.key === "Escape") fechar();
  }

  function cliqueFora(evento) {
    if (aberto && !painel?.contains(evento.target) && !botao?.contains(evento.target)) {
      fechar({ devolverFoco: false });
    }
  }
</script>

<svelte:window onkeydown={tecla} onclick={cliqueFora} />

<div class="central">
  <button
    class="abrir"
    class:ativo={aberto || mudou}
    type="button"
    bind:this={botao}
    aria-expanded={aberto}
    aria-controls="central-acessibilidade"
    aria-label="Acessibilidade e aparência"
    title="Acessibilidade e aparência"
    onclick={alternar}
  >
    <Icone nome="acessibilidade" tamanho={17} />
  </button>

  {#if aberto}
    <div
      class="painel"
      id="central-acessibilidade"
      role="dialog"
      aria-label="Acessibilidade e aparência"
      bind:this={painel}
    >
      <header>
        <strong>Acessibilidade e aparência</strong>
        <span>Vale para todo o app e fica salvo neste computador.</span>
      </header>

      <section>
        <h3 id="rotulo-tema">Tema</h3>
        <div class="segmentado" role="group" aria-labelledby="rotulo-tema">
          {#each [["escuro", "Escuro", "lua"], ["claro", "Claro", "sol"]] as [valor, rotulo, icone] (valor)}
            <button
              type="button"
              class:selecionado={preferencias.tema === valor}
              aria-pressed={preferencias.tema === valor}
              onclick={() => (preferencias.tema = valor)}
            >
              <Icone nome={icone} tamanho={15} />{rotulo}
            </button>
          {/each}
        </div>
      </section>

      <section>
        <label for="pref-brilho">
          <h3>Brilho</h3>
          <output>{preferencias.brilho}%</output>
        </label>
        <input
          id="pref-brilho"
          type="range"
          min={BRILHO.min}
          max={BRILHO.max}
          step={BRILHO.passo}
          bind:value={preferencias.brilho}
        />
        <p class="dica">Clareia ou escurece a imagem do app. Não muda o brilho do monitor.</p>
      </section>

      <section>
        <label for="pref-opacidade">
          <h3>Opacidade dos painéis</h3>
          <output>{preferencias.opacidade}%</output>
        </label>
        <input
          id="pref-opacidade"
          type="range"
          min={OPACIDADE.min}
          max={OPACIDADE.max}
          step={OPACIDADE.passo}
          bind:value={preferencias.opacidade}
        />
        <p class="dica">
          Menos opaco deixa o fundo aparecer. Cartões e janelas continuam mais
          opacos que o painel, para o texto não perder leitura.
        </p>
      </section>

      <section>
        <h3 id="rotulo-fonte">Tamanho da fonte</h3>
        <div class="segmentado fontes" role="group" aria-labelledby="rotulo-fonte">
          {#each FONTES as f (f.valor)}
            <button
              type="button"
              class:selecionado={preferencias.fonte === f.valor}
              aria-pressed={preferencias.fonte === f.valor}
              onclick={() => (preferencias.fonte = f.valor)}
            >
              <span class="amostra" style:font-size="{11 * f.zoom}px">A</span>
              {f.rotulo}
            </button>
          {/each}
        </div>
      </section>

      <footer>
        <button class="botao botao-discreto" type="button" disabled={!mudou} onclick={restaurarPadrao}>
          Restaurar padrão
        </button>
        <button class="botao" type="button" onclick={() => fechar()}>Pronto</button>
      </footer>
    </div>
  {/if}
</div>

<style>
  .central {
    position: relative;
  }

  .abrir {
    appearance: none;
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-pequeno);
    background: var(--tinta);
    color: var(--text-2);
    cursor: pointer;
    transition: background 0.12s ease, color 0.12s ease, border-color 0.12s ease;
  }

  .abrir:hover,
  .abrir.ativo {
    color: var(--text);
    background: var(--hover);
  }

  /* Aceso também quando há preferência fora do padrão: quem abre o app num
     tema estranho acha de onde ele veio. */
  .abrir.ativo {
    border-color: var(--brand-linha);
  }

  .painel {
    position: absolute;
    top: calc(100% + 8px);
    right: 0;
    z-index: 20;
    width: 320px;
    max-height: calc(100vh / var(--zoom) - 90px);
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 16px;
    background: var(--surface-2);
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-g);
    box-shadow: var(--sombra-3);
    animation: abre 0.14s cubic-bezier(0.2, 0.8, 0.2, 1);
  }

  @keyframes abre {
    from {
      opacity: 0;
      transform: translateY(-4px);
    }
  }

  header {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  header strong {
    font-size: var(--t-lg);
    font-weight: 600;
  }

  header span,
  .dica {
    font-size: var(--t-sm);
    color: var(--text-3);
    line-height: 1.45;
  }

  section {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  h3 {
    margin: 0;
    font-size: var(--t-md);
    font-weight: 500;
  }

  label {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
  }

  output {
    font-size: var(--t-sm);
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
  }

  .dica {
    margin: 0;
  }

  input[type="range"] {
    width: 100%;
    accent-color: var(--brand);
  }

  .segmentado {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 2px;
    padding: 3px;
    background: var(--tinta);
    border: 1px solid var(--border);
    border-radius: 9px;
  }

  .segmentado.fontes {
    grid-template-columns: repeat(2, 1fr);
  }

  .segmentado button {
    appearance: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    height: 30px;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: var(--text-2);
    font: inherit;
    font-size: var(--t-sm);
    font-weight: 500;
    cursor: pointer;
  }

  .segmentado button:hover {
    color: var(--text);
  }

  .segmentado button.selecionado {
    background: var(--surface-3);
    color: var(--text);
    box-shadow: var(--sombra-1);
  }

  .amostra {
    font-weight: 650;
    line-height: 1;
  }

  footer {
    display: flex;
    justify-content: space-between;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }
</style>
