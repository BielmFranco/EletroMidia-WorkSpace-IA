<script>
  let { rotulo, valor } = $props();
</script>

<div class="tile">
  <span class="tile-num">{valor}</span>
  <span class="tile-rotulo">{rotulo}</span>
</div>

<style>
  .tile {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 16px 18px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--raio);
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.28);
  }

  .tile-num {
    font-size: 26px;
    font-weight: 650;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
  }

  .tile-rotulo {
    font-size: 12px;
    color: var(--text-2);
  }
</style>
