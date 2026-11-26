<script>
  // Série por dia, em colunas verticais. Mesma ideia das barras: proporção
  // sobre o maior valor, sem biblioteca no meio.
  let { itens } = $props();

  const maior = $derived(Math.max(1, ...itens.map((i) => i.total)));
</script>

<div class="colunas-tempo">
  {#if itens.length === 0}
    <p class="barras-vazio">Sem dados.</p>
  {:else}
    {#each itens as item (item.dia)}
      <div class="tempo-col">
        <div
          class="tempo-barra"
          style="height: {(item.total / maior) * 100}%"
          title="{item.dia}: {item.total}"
        ></div>
        <span class="tempo-data">{item.dia.slice(8, 10)}/{item.dia.slice(5, 7)}</span>
      </div>
    {/each}
  {/if}
</div>

<style>
  .colunas-tempo {
    display: flex;
    align-items: flex-end;
    gap: 8px;
    height: 140px;
    padding-top: 8px;
  }

  .tempo-col {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-end;
    gap: 6px;
    flex: 1;
    min-width: 0;
    height: 100%;
  }

  .tempo-barra {
    width: 60%;
    max-width: 28px;
    min-height: 3px;
    background: var(--brand);
    border-radius: 4px 4px 0 0;
    transition: height 0.3s ease;
  }

  .tempo-data {
    font-size: 10px;
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .barras-vazio {
    margin: 0;
    align-self: center;
    font-size: 12px;
    color: var(--text-3);
  }
</style>
