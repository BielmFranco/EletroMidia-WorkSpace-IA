<script>
  // Ícone de status da coluna, no desenho do Linear: círculo tracejado na
  // entrada, círculo preenchendo como pizza conforme a coluna avança, e
  // círculo cheio com check na última.
  //
  // O preenchimento sai da POSIÇÃO da coluna, não do nome. É a mesma regra
  // que o backend usa — a última coluna é a que conclui (ver
  // kanban_service.coluna_final). Renomear "Em revisão" para outra coisa não
  // muda o ícone; mover a coluna para o fim muda, e é para mudar: a partir
  // dali ela passa a concluir cards.
  let { indice, total } = $props();

  const ultima = $derived(indice === total - 1);
  const primeira = $derived(indice === 0 && !ultima);
  // Fração do caminho percorrido, entre a primeira (0) e a última (1).
  const fracao = $derived(total > 1 ? indice / (total - 1) : 1);

  // Pizza desenhada como traço de um círculo de raio 2,5 e espessura 5: o
  // traço cobre o miolo inteiro, e o tamanho do traço é a fração.
  const CIRC = 2 * Math.PI * 2.5;
</script>

<svg
  class="status"
  class:feito={ultima}
  class:entrada={primeira}
  viewBox="0 0 14 14"
  width="14"
  height="14"
  role="img"
  aria-label={ultima
    ? "Coluna que conclui: card que chega aqui é marcado como concluído"
    : primeira
      ? "Coluna de entrada"
      : "Coluna em andamento"}
>
  <title>
    {ultima
      ? "Card que chega nesta coluna é marcado como concluído"
      : primeira
        ? "Coluna de entrada"
        : "Coluna intermediária"}
  </title>
  {#if ultima}
    <circle class="cheio" cx="7" cy="7" r="6.25" />
    <path class="check" d="M4.3 7.2l1.8 1.8 3.6-3.8" />
  {:else if primeira}
    <circle class="anel tracejado" cx="7" cy="7" r="5.75" />
  {:else}
    <circle class="anel" cx="7" cy="7" r="5.75" />
    <circle
      class="pizza"
      cx="7"
      cy="7"
      r="2.5"
      stroke-dasharray="{(fracao * CIRC).toFixed(2)} {CIRC.toFixed(2)}"
      transform="rotate(-90 7 7)"
    />
  {/if}
</svg>

<style>
  .status {
    flex: none;
    --cor: var(--amber);
  }

  .status.entrada {
    --cor: var(--text-3);
  }

  .status.feito {
    --cor: var(--green);
  }

  .anel {
    fill: none;
    stroke: var(--cor);
    stroke-width: 1.5;
  }

  .tracejado {
    stroke-dasharray: 2.2 2;
  }

  .pizza {
    fill: none;
    stroke: var(--cor);
    stroke-width: 5;
  }

  .cheio {
    fill: var(--cor);
  }

  .check {
    fill: none;
    stroke: var(--surface);
    stroke-width: 1.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
