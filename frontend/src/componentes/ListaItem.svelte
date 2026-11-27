<script>
  // Linha de lista com texto à esquerda e ações à direita. A lixeira e as
  // cópias de segurança mostram a mesma forma, então mostram o mesmo
  // componente — mesma leitura nas duas telas.
  let { titulo, detalhe, acoes } = $props();
</script>

<li class="item">
  <div class="texto">
    <strong>{titulo}</strong>
    <span>{detalhe}</span>
  </div>
  <div class="acoes">
    {@render acoes()}
  </div>
</li>

<style>
  .item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 10px 12px 10px 14px;
    border: 1px solid var(--border);
    border-radius: var(--raio);
    background: var(--tinta);
  }

  .texto {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }

  .texto strong {
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }

  /* O nome do arquivo é longo e não pode empurrar o botão para fora. */
  .texto span {
    font-size: 12px;
    color: var(--text-3);
    overflow-wrap: anywhere;
  }

  .acoes {
    display: flex;
    gap: 8px;
    flex-shrink: 0;
  }
</style>
