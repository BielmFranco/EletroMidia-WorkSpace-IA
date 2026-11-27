<script>
  // Barras horizontais proporcionais ao maior valor da série. Sem biblioteca
  // de gráfico: são três divs e uma regra de três, e qualquer pacote de
  // charting pesaria mais que a tela inteira.
  // A barra é neutra por padrão. Cor só entra quando a série tem significado
  // próprio — a prioridade, via `classeFill`. Um arco-íris por posição
  // enfeitava e não dizia nada.
  let { itens, classeFill = null } = $props();

  const maior = $derived(Math.max(1, ...itens.map((i) => i.total)));
</script>

<div class="barras">
  {#if itens.length === 0}
    <p class="barras-vazio">Sem dados.</p>
  {:else}
    {#each itens as item (item.rotulo)}
      <div class="barra-linha">
        <span class="barra-rotulo" title={item.rotulo}>{item.rotulo}</span>
        <div class="barra-trilho">
          <div
            class="barra-fill {classeFill ? classeFill(item) : ''}"
            style="width: {(item.total / maior) * 100}%"
          ></div>
        </div>
        <span class="barra-num">{item.total}</span>
      </div>
    {/each}
  {/if}
</div>

<style>
  .barras {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .barra-linha {
    display: grid;
    grid-template-columns: 132px 1fr 36px;
    align-items: center;
    gap: 12px;
  }

  .barra-rotulo {
    font-size: var(--t-md);
    color: var(--text-2);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .barra-trilho {
    background: var(--grafico-trilho);
    border-radius: var(--pill);
    height: 6px;
    overflow: hidden;
  }

  .barra-fill {
    height: 100%;
    background: var(--grafico);
    border-radius: var(--pill);
    min-width: 2px;
    transition: width 0.3s ease;
  }

  .barra-fill:global(.fill-prio-critica) {
    background: var(--p-critica);
  }
  .barra-fill:global(.fill-prio-alta) {
    background: var(--p-alta);
  }
  .barra-fill:global(.fill-prio-media) {
    background: var(--p-media);
  }
  .barra-fill:global(.fill-prio-baixa) {
    background: var(--p-baixa);
  }

  .barra-num {
    text-align: right;
    font-size: var(--t-md);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }

  .barras-vazio {
    margin: 0;
    font-size: 12px;
    color: var(--text-3);
  }
</style>
