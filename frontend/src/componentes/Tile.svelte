<script>
  // Indicador no desenho da Vercel: rótulo discreto em cima, número grande
  // embaixo, nada de cor. Quem chama monta a fileira — no Consultor eles
  // viram uma faixa única dividida por linha fina.
  let { rotulo, valor, dica = "" } = $props();
</script>

<div class="tile">
  <span class="tile-rotulo">{rotulo}</span>
  <strong class="tile-num">{valor}</strong>
  {#if dica}<span class="tile-dica">{dica}</span>{/if}
</div>

<style>
  .tile {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 16px 18px;
    background: var(--fundo-cartao);
    border: 1px solid var(--border);
    border-radius: var(--raio);
    min-width: 0;
  }

  .tile-rotulo {
    font-size: var(--t-md);
    color: var(--text-2);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .tile-num {
    font-size: var(--t-2xl);
    font-weight: 600;
    letter-spacing: -0.03em;
    line-height: 1;
    font-variant-numeric: tabular-nums;
  }

  .tile-dica {
    font-size: var(--t-sm);
    color: var(--text-3);
  }
</style>
