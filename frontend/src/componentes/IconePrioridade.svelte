<script>
  import { ROTULO_PRIO } from "../lib/formato.js";

  // Prioridade como barras de sinal, o ícone do Linear: três barras, acesas
  // da esquerda conforme a urgência. Só a crítica ganha cor — um quadrado
  // laranja com "!". As outras ficam cinza de propósito: se todas tivessem
  // cor, a crítica deixaria de saltar aos olhos, que é o único trabalho dela.
  //
  // O nome da prioridade vai num texto escondido da tela e lido pelo leitor
  // de tela, e no `title` para quem passa o mouse. Ícone sozinho não diz nada
  // a quem não decorou a convenção.
  let { prioridade } = $props();

  const ACESAS = { baixa: 1, media: 2, alta: 3 };
  const rotulo = $derived(ROTULO_PRIO[prioridade] ?? prioridade ?? "Sem prioridade");
  const acesas = $derived(ACESAS[prioridade] ?? 0);
</script>

<span class="prio-icone" data-prio={prioridade} title="Prioridade: {rotulo}">
  <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
    {#if prioridade === "critica"}
      <rect class="urgente" x="1" y="1" width="14" height="14" rx="3.5" />
      <path class="exclamacao" d="M8 4.2v4.6" />
      <circle class="exclamacao-ponto" cx="8" cy="11.3" r="1" />
    {:else}
      {#each [0, 1, 2] as i (i)}
        <rect
          class="barra"
          class:acesa={i < acesas}
          x={2 + i * 4.5}
          y={10 - i * 3.5}
          width="3"
          height={4 + i * 3.5}
          rx="1"
        />
      {/each}
    {/if}
  </svg>
  <span class="sr-only">{rotulo}</span>
</span>

<style>
  /* Posicionado para ser a referência do texto escondido (.sr-only, que é
     absoluto). Sem isto, o texto dos cards fora da vista escapava da
     rolagem do quadro e empurrava a tela inteira para o lado. */
  .prio-icone {
    position: relative;
    display: inline-flex;
    align-items: center;
    flex: none;
  }

  .barra {
    fill: var(--border-forte);
  }

  .barra.acesa {
    fill: var(--text-2);
  }

  .urgente {
    fill: var(--p-critica);
  }

  .exclamacao {
    stroke: var(--brand-contrast);
    stroke-width: 2;
    stroke-linecap: round;
  }

  .exclamacao-ponto {
    fill: var(--brand-contrast);
  }
</style>
