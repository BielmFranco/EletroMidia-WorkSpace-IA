<script>
  // Os ícones são SVG inline, desenhados aqui mesmo. Nenhuma biblioteca de
  // ícones entra: a CSP é `self` e o app tem de abrir sem internet, então um
  // pacote de ícones viraria peso de bundle para desenhar oito traços.
  let { atual, aoTrocar, versao } = $props();

  const SECOES = [
    { id: "dashboard", rotulo: "Dashboard" },
    { id: "kanban", rotulo: "Kanban" },
    { id: "importacoes", rotulo: "Importações" },
    { id: "analytics", rotulo: "Analytics" },
    { id: "assistente", rotulo: "Assistente" },
    { id: "agenda", rotulo: "Agenda" },
    { id: "lixeira", rotulo: "Lixeira" },
    { id: "configuracoes", rotulo: "Configurações" },
  ];
</script>

<aside class="sidebar">
  <div class="marca">
    <svg class="marca-simbolo" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="2" y="4" width="5" height="16" rx="1.5" />
      <rect x="9.5" y="4" width="5" height="11" rx="1.5" />
      <rect x="17" y="4" width="5" height="7" rx="1.5" />
    </svg>
    <div class="marca-texto">
      <strong>Eletromidia</strong>
      <span>Workspace</span>
    </div>
  </div>

  <nav class="nav" aria-label="Seções">
    <p class="nav-grupo">Principal</p>
    {#each SECOES as secao (secao.id)}
      <button
        class="nav-item"
        type="button"
        aria-current={atual === secao.id ? "page" : undefined}
        onclick={() => aoTrocar(secao.id)}
      >
        <svg class="nav-icone" viewBox="0 0 24 24" aria-hidden="true">
          {#if secao.id === "dashboard"}
            <rect x="3" y="3" width="7" height="9" rx="1" />
            <rect x="14" y="3" width="7" height="5" rx="1" />
            <rect x="14" y="12" width="7" height="9" rx="1" />
            <rect x="3" y="16" width="7" height="5" rx="1" />
          {:else if secao.id === "kanban"}
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <path d="M9 3v18M15 3v18" />
          {:else if secao.id === "importacoes"}
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <path d="M7 10l5-5 5 5" />
            <path d="M12 5v12" />
          {:else if secao.id === "analytics"}
            <path d="M3 3v18h18" />
            <path d="M7 16v-5M12 16V8M17 16v-9" />
          {:else if secao.id === "assistente"}
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          {:else if secao.id === "agenda"}
            <rect x="3" y="4" width="18" height="17" rx="2" />
            <path d="M3 10h18M8 2v4M16 2v4" />
          {:else if secao.id === "lixeira"}
            <path d="M3 6h18" />
            <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" />
            <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
            <path d="M10 11v6M14 11v6" />
          {:else}
            <circle cx="12" cy="12" r="3" />
            <path
              d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"
            />
          {/if}
        </svg>
        <span>{secao.rotulo}</span>
      </button>
    {/each}
  </nav>

  <div class="rodape-sidebar">
    <p class="versao">{versao}</p>
  </div>
</aside>

<style>
  .marca {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 0 6px;
  }

  .marca-simbolo {
    width: 26px;
    height: 26px;
    flex: none;
    fill: var(--brand);
  }

  .marca-texto {
    display: flex;
    flex-direction: column;
    line-height: 1.15;
    min-width: 0;
  }

  .marca-texto strong {
    font-size: 14px;
    font-weight: 650;
    letter-spacing: -0.01em;
  }

  .marca-texto span {
    font-size: 12px;
    color: var(--text-3);
  }

  .nav {
    display: flex;
    flex-direction: column;
    gap: 2px;
    flex: 1;
  }

  .nav-grupo {
    margin: 0 0 6px 12px;
    font-size: 10px;
    font-weight: 650;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-3);
  }

  .nav-item {
    position: relative;
    display: flex;
    align-items: center;
    gap: 11px;
    appearance: none;
    border: 0;
    background: transparent;
    color: var(--text-2);
    font: inherit;
    text-align: left;
    padding: 9px 12px;
    border-radius: var(--raio-pequeno);
    cursor: pointer;
    transition: background 0.12s ease, color 0.12s ease;
  }

  .nav-icone {
    width: 18px;
    height: 18px;
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .nav-item:hover {
    background: var(--surface-2);
    color: var(--text);
  }

  .nav-item[aria-current="page"] {
    background: var(--brand-soft);
    color: var(--brand-ink);
    font-weight: 600;
  }

  .nav-item:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  .rodape-sidebar {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 0 12px;
  }

  .versao {
    margin: 0;
    font-size: 11px;
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
  }
</style>
