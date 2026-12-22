<script>
  // Os ícones são SVG inline, desenhados aqui mesmo. Nenhuma biblioteca de
  // ícones entra: a CSP é `self` e o app tem de abrir sem internet, então um
  // pacote de ícones viraria peso de bundle para desenhar uma dúzia de
  // traços. Ficam num componente só porque a navegação e o cabeçalho pedem
  // o mesmo desenho — duas cópias divergiriam no primeiro ajuste.
  let { nome, tamanho = 18 } = $props();
</script>

<svg
  class="icone"
  width={tamanho}
  height={tamanho}
  viewBox="0 0 24 24"
  aria-hidden="true"
>
  {#if nome === "kanban"}
    <rect x="3" y="3" width="18" height="18" rx="2.5" />
    <path d="M9 3v18M15 3v18" />
  {:else if nome === "importacoes"}
    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
    <path d="M7 10l5-5 5 5" />
    <path d="M12 5v12" />
  {:else if nome === "consultor"}
    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
  {:else if nome === "diario"}
    <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H19v18H6.5A2.5 2.5 0 0 1 4 18.5z" />
    <path d="M8 7h7M8 11h7M8 15h4" />
  {:else if nome === "agenda"}
    <rect x="3" y="4" width="18" height="17" rx="2.5" />
    <path d="M3 10h18M8 2v4M16 2v4" />
  {:else if nome === "lixeira"}
    <path d="M3 6h18" />
    <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" />
    <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
    <path d="M10 11v6M14 11v6" />
  {:else if nome === "busca"}
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.5-3.5" />
  {:else if nome === "relogio"}
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  {:else if nome === "calendario-dia"}
    <rect x="3" y="4" width="18" height="17" rx="2.5" />
    <path d="M3 10h18M8 2v4M16 2v4" />
    <rect x="7" y="13" width="4" height="4" rx="1" />
  {:else if nome === "pessoa"}
    <circle cx="12" cy="8" r="3.5" />
    <path d="M5 20a7 7 0 0 1 14 0" />
  {:else if nome === "local"}
    <path d="M12 21s7-5.5 7-11a7 7 0 1 0-14 0c0 5.5 7 11 7 11z" />
    <circle cx="12" cy="10" r="2.5" />
  {:else if nome === "cadeado"}
    <rect x="5" y="11" width="14" height="10" rx="2" />
    <path d="M8 11V8a4 4 0 0 1 8 0v3" />
  {:else if nome === "mais"}
    <path d="M12 5v14M5 12h14" />
  {:else if nome === "enviar"}
    <path d="M12 19V5M6 11l6-6 6 6" />
  {:else if nome === "acessibilidade"}
    <circle cx="12" cy="12" r="9.5" />
    <circle cx="12" cy="7.2" r="1.3" />
    <path d="M7.5 10.2l4.5 1 4.5-1M12 11.2v3.3M12 14.5l-2.4 3.7M12 14.5l2.4 3.7" />
  {:else if nome === "sol"}
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4" />
  {:else if nome === "lua"}
    <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" />
  {:else if nome === "alerta"}
    <path d="M10.3 3.9L2.4 17.5A2 2 0 0 0 4.1 20.5h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" />
    <path d="M12 9v4M12 17h.01" />
  {:else if nome === "critica"}
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7.5v5.5M12 16.5h.01" />
  {:else if nome === "pizza"}
    <path d="M21 12A9 9 0 1 1 12 3" />
    <path d="M12 3a9 9 0 0 1 9 9h-9z" />
  {:else if nome === "atualizar"}
    <path d="M20 11a8 8 0 0 0-14.3-4.9L4 8" />
    <path d="M4 3v5h5" />
    <path d="M4 13a8 8 0 0 0 14.3 4.9L20 16" />
    <path d="M20 21v-5h-5" />
  {:else if nome === "nova-conversa"}
    <path d="M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6" />
    <path d="M17.5 2.5a2.1 2.1 0 0 1 3 3L12 14l-4 1 1-4z" />
  {:else if nome === "fechar"}
    <path d="M6 6l12 12M18 6L6 18" />
  {:else if nome === "marca"}
    <rect x="2" y="4" width="5" height="16" rx="1.5" />
    <rect x="9.5" y="4" width="5" height="11" rx="1.5" />
    <rect x="17" y="4" width="5" height="7" rx="1.5" />
  {:else}
    <circle cx="12" cy="12" r="3" />
    <path
      d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"
    />
  {/if}
</svg>

<style>
  /* `marca` é o único desenho cheio; o resto é traço, como o conjunto todo
     de ícones de aplicativo que as telas de referência usam. */
  .icone {
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.75;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
