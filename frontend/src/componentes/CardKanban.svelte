<script>
  import { diaMes, textoPeriodo } from "../lib/formato.js";
  import IconePrioridade from "./IconePrioridade.svelte";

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

    <!-- Anatomia do card do Linear: identificador miúdo no alto, título,
         e uma fileira de metadados com a prioridade primeiro. -->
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
      {#if ticket.external_id || ticket.state}
        <div class="card-topo">
          {#if ticket.external_id}<span class="card-id">Nº {ticket.external_id}</span>{/if}
          {#if ticket.state}<span class="card-uf">{ticket.state}</span>{/if}
        </div>
      {/if}

      <p class="card-titulo">{ticket.title}</p>

      <div class="card-meta">
        <IconePrioridade prioridade={ticket.priority} />
        {#if ticket.start_date}
          <span class="periodo" title="Período do serviço">
            {textoPeriodo(ticket.start_date, ticket.end_date)}
          </span>
        {/if}
        {#if ticket.due_date}
          <span class="prazo" title="Prazo de contrato">Prazo {diaMes(ticket.due_date)}</span>
        {/if}
        {#if ticket.installer}<span class="etiqueta">{ticket.installer}</span>{/if}
        {#if ticket.category}<span class="etiqueta">{ticket.category}</span>{/if}
      </div>

      {#if ticket.assignee}
        <p class="card-dono" title="Empresa de elevador">{ticket.assignee}</p>
      {/if}
    </div>
  </div>
</svelte:boundary>

<style>
  .linha {
    display: flex;
    align-items: flex-start;
    gap: 8px;
  }

  .linha.em-selecao .card {
    flex: 1;
    min-width: 0;
  }

  .card {
    display: flex;
    flex-direction: column;
    gap: 6px;
    width: 100%;
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: var(--raio);
    padding: 10px 12px 11px;
    cursor: grab;
    text-align: left;
    box-shadow: var(--sombra-1);
    transition: border-color 0.12s ease, background 0.12s ease;
  }

  /* Hover só acende a borda e o fundo um degrau. Card que pula ao passar o
     mouse cansa num quadro de sessenta. */
  .card:hover {
    background: var(--card-hover);
    border-color: var(--border-forte);
  }

  .card:active {
    cursor: grabbing;
  }

  .card.selecionavel {
    cursor: pointer;
  }

  /* Marcado é um realce, não uma troca de cor: o quadro continua legível com
     metade dos cards selecionados. */
  .card.selecionado {
    border-color: var(--brand-linha);
    box-shadow: 0 0 0 1px var(--brand-linha);
  }

  .card-topo {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: var(--t-xs);
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
  }

  .card-id {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .card-uf {
    flex: none;
    font-weight: 500;
  }

  .card-titulo {
    margin: 0;
    font-size: var(--t-md);
    font-weight: 500;
    line-height: 1.4;
    letter-spacing: -0.008em;
    color: var(--text);
  }

  .card-meta {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    min-height: 20px;
    font-size: var(--t-xs);
    color: var(--text-2);
  }

  /* Etiqueta com contorno, como a label do Linear: diz a categoria sem
     disputar atenção com o título. */
  .etiqueta {
    display: inline-flex;
    align-items: center;
    height: 20px;
    max-width: 100%;
    padding: 0 7px;
    border: 1px solid var(--border-forte);
    border-radius: var(--pill);
    color: var(--text-2);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .periodo {
    font-weight: 500;
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
  }

  .prazo {
    color: var(--text-3);
  }

  .card-dono {
    margin: 0;
    font-size: var(--t-xs);
    color: var(--text-3);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .marca {
    flex: none;
    position: relative;
    margin-top: 12px;
    width: 18px;
    height: 18px;
    padding: 0;
    border: 1.5px solid var(--border-forte);
    border-radius: 50%;
    background: transparent;
    cursor: pointer;
    transition: background 0.12s ease, border-color 0.12s ease;
  }

  .marca:hover {
    border-color: var(--text-2);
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
    top: 1.5px;
    width: 4px;
    height: 8px;
    border: solid var(--brand-contrast);
    border-width: 0 1.75px 1.75px 0;
    transform: rotate(45deg);
  }
</style>
