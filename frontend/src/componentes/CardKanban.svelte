<script>
  import { ROTULO_PRIO, diaMes, textoPeriodo } from "../lib/formato.js";

  let {
    ticket,
    modoSelecao = false,
    selecionado = false,
    aoAbrir,
    aoAlternar,
    aoArrastar,
    aoSoltar,
  } = $props();
</script>

<!-- No modo de seleção a bolinha fica ao LADO do card, como a do Instagram:
     o card continua com a cara de sempre e o alvo do clique é visível antes
     de clicar. O card inteiro também marca — a bolinha é o alvo visível, não
     o único; mira de 16px seria castigo. -->
<svelte:boundary>
  <div class="linha" class:em-selecao={modoSelecao}>
    {#if modoSelecao}
      <button
        class="marca"
        type="button"
        aria-pressed={selecionado}
        aria-label="Selecionar: {ticket.title}"
        onclick={() => aoAlternar(ticket)}
      ></button>
    {/if}

    <div
      class="card"
      class:selecionavel={modoSelecao}
      class:selecionado={selecionado}
      data-id={ticket.id}
      data-prio={ticket.priority}
      draggable={!modoSelecao}
      role="button"
      tabindex="0"
      ondragstart={(e) => aoArrastar?.(ticket, e)}
      ondragend={() => aoSoltar?.()}
      onclick={() => (modoSelecao ? aoAlternar(ticket) : aoAbrir(ticket))}
      onkeydown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          modoSelecao ? aoAlternar(ticket) : aoAbrir(ticket);
        }
      }}
    >
      <p class="card-titulo">{ticket.title}</p>

      <div class="card-meta">
        <span class="prio prio-{ticket.priority}">
          {ROTULO_PRIO[ticket.priority] ?? ticket.priority}
        </span>
        {#if ticket.assignee}<span class="chip">{ticket.assignee}</span>{/if}
        {#if ticket.installer}<span class="chip chip-caixa">{ticket.installer}</span>{/if}
        {#if ticket.start_date}
          <span class="periodo" title="Período do serviço">
            {textoPeriodo(ticket.start_date, ticket.end_date)}
          </span>
        {/if}
        {#if ticket.due_date}
          <span class="prazo" title="Prazo de contrato">Prazo {diaMes(ticket.due_date)}</span>
        {/if}
        {#if ticket.category}<span class="chip chip-caixa">{ticket.category}</span>{/if}
        {#if ticket.state}<span class="chip chip-caixa">{ticket.state}</span>{/if}
        {#if ticket.external_id}<span class="chip">Nº {ticket.external_id}</span>{/if}
      </div>
    </div>
  </div>
</svelte:boundary>

<style>
  .linha {
    display: flex;
    align-items: flex-start;
    gap: 9px;
  }

  .linha.em-selecao .card {
    flex: 1;
    min-width: 0;
  }

  .card {
    background: var(--surface-2);
    border: 1px solid var(--border-forte);
    border-left: 3px solid var(--border-forte);
    border-radius: var(--raio-pequeno);
    padding: 11px 12px;
    cursor: grab;
    width: 100%;
    text-align: left;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.22);
    transition: border-color 0.12s ease, transform 0.08s ease, box-shadow 0.12s ease;
  }

  .card:hover {
    border-color: var(--border-forte);
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.3);
  }

  .card:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  .card:active {
    cursor: grabbing;
  }

  /* A borda esquerda do card ecoa a prioridade. */
  .card[data-prio="critica"] {
    border-left-color: var(--p-critica);
  }
  .card[data-prio="alta"] {
    border-left-color: var(--p-alta);
  }
  .card[data-prio="media"] {
    border-left-color: var(--p-media);
  }
  .card[data-prio="baixa"] {
    border-left-color: var(--p-baixa);
  }

  /* No modo de seleção o card não arrasta e vira alvo de clique. */
  .card.selecionavel {
    cursor: pointer;
  }

  /* Marcado é um realce, não uma troca de cor: o quadro continua legível com
     metade dos cards selecionados. */
  .card.selecionado {
    border-color: var(--brand);
    border-left-color: var(--brand);
  }

  .card-titulo {
    margin: 0 0 9px;
    font-size: 13px;
    line-height: 1.35;
    color: var(--text);
  }

  .card-meta {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    font-size: 11px;
    color: var(--text-2);
  }

  .chip {
    font-size: 11px;
    color: var(--text-2);
  }

  .chip-caixa {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 2px 8px;
  }

  .periodo {
    font-size: 11px;
    font-weight: 600;
    color: var(--brand-ink);
  }

  .prazo {
    font-size: 11px;
    color: var(--text-3);
  }

  .marca {
    flex: none;
    position: relative;
    margin-top: 13px;
    width: 20px;
    height: 20px;
    padding: 0;
    border: 2px solid var(--border-forte);
    border-radius: 50%;
    background: var(--surface-2);
    cursor: pointer;
    transition: background 0.12s ease, border-color 0.12s ease;
  }

  .marca:hover {
    border-color: var(--brand-ink);
  }

  .marca:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 2px;
  }

  .marca[aria-pressed="true"] {
    border-color: var(--brand);
    background: var(--brand);
  }

  /* O "tique" dentro da bolinha marcada. */
  .marca[aria-pressed="true"]::after {
    content: "";
    position: absolute;
    left: 5px;
    top: 1px;
    width: 4px;
    height: 9px;
    border: solid var(--brand-contrast);
    border-width: 0 2px 2px 0;
    transform: rotate(45deg);
  }
</style>
