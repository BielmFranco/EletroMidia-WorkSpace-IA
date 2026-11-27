<script>
  import Icone from "./Icone.svelte";
  import { verNoQuadro } from "../lib/estado.svelte.js";

  let { atual, aoTrocar, versao } = $props();

  // Agrupar oito itens separa o que se olha todo dia do que se abre uma vez
  // por semana, e a lixeira deixa de ficar encostada na agenda.
  const GRUPOS = [
    {
      titulo: "Operação",
      itens: [
        { id: "kanban", rotulo: "Kanban" },
        { id: "agenda", rotulo: "Agenda" },
        { id: "consultor", rotulo: "Consultor" },
      ],
    },
    {
      titulo: "Dados",
      itens: [
        { id: "importacoes", rotulo: "Importações" },
      ],
    },
    {
      titulo: "Sistema",
      itens: [
        { id: "lixeira", rotulo: "Lixeira" },
        { id: "configuracoes", rotulo: "Configurações" },
      ],
    },
  ];

  let busca = $state("");
  let campoBusca = $state(null);

  // A busca da lateral leva ao quadro já filtrado, pelo mesmo caminho que a
  // Agenda usa. Campo que não faz nada não entra.
  function procurar(evento) {
    evento.preventDefault();
    const texto = busca.trim();
    if (!texto) return;
    verNoQuadro(texto);
    busca = "";
    campoBusca?.blur();
  }

  // Ctrl+K leva à busca de qualquer tela. A dica `Ctrl K` dentro do campo só
  // aparece porque o atalho existe — atalho mostrado e não ligado seria
  // botão sem ação.
  function atalho(evento) {
    if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === "k") {
      evento.preventDefault();
      campoBusca?.focus();
      campoBusca?.select();
    }
  }
</script>

<svelte:window onkeydown={atalho} />

<aside class="sidebar">
  <div class="marca">
    <span class="marca-bloco"><Icone nome="marca" tamanho={13} /></span>
    <strong>Demand Manager</strong>
  </div>

  <form class="busca" onsubmit={procurar}>
    <span class="busca-icone"><Icone nome="busca" tamanho={14} /></span>
    <input
      type="search"
      bind:this={campoBusca}
      bind:value={busca}
      placeholder="Buscar demanda…"
      aria-label="Buscar demanda no quadro"
      aria-keyshortcuts="Control+K"
    />
    <kbd class="tecla busca-tecla">Ctrl K</kbd>
  </form>

  <nav class="nav" aria-label="Seções">
    {#each GRUPOS as grupo (grupo.titulo)}
      <p class="nav-grupo">{grupo.titulo}</p>
      {#each grupo.itens as secao (secao.id)}
        <button
          class="nav-item"
          type="button"
          aria-current={atual === secao.id ? "page" : undefined}
          onclick={() => aoTrocar(secao.id)}
        >
          <Icone nome={secao.id} tamanho={16} />
          <span>{secao.rotulo}</span>
        </button>
      {/each}
    {/each}
  </nav>

  <!-- O que o usuário mais precisa saber deste app cabe numa linha: ele roda
       na máquina dele. -->
  <div class="rodape">
    <span class="local"><Icone nome="cadeado" tamanho={13} /> Dados só nesta máquina</span>
    <span class="versao">{versao}</span>
  </div>
</aside>

<style>
  .marca {
    display: flex;
    align-items: center;
    gap: 9px;
    height: 32px;
    padding: 0 8px;
  }

  .marca strong {
    font-size: var(--t-md);
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  /* O quadrado laranja é a marca. Pequeno e chapado, como o ícone de um
     espaço de trabalho no Linear — não um selo pedindo atenção. */
  .marca-bloco {
    display: grid;
    place-items: center;
    width: 20px;
    height: 20px;
    flex: none;
    border-radius: 5px;
    background: var(--brand);
    color: var(--brand-contrast);
  }

  .marca-bloco :global(.icone) {
    fill: currentColor;
    stroke: none;
  }

  .busca {
    position: relative;
    display: flex;
    align-items: center;
  }

  .busca-icone {
    position: absolute;
    left: 9px;
    display: flex;
    color: var(--text-3);
    pointer-events: none;
  }

  .busca input {
    width: 100%;
    height: 30px;
    appearance: none;
    background: var(--tinta);
    border: 1px solid var(--border);
    border-radius: var(--raio-pequeno);
    color: var(--text);
    font: inherit;
    font-size: var(--t-md);
    padding: 0 56px 0 30px;
    transition: border-color 0.12s ease, background 0.12s ease;
  }

  .busca input::placeholder {
    color: var(--text-3);
  }

  .busca input:hover {
    border-color: var(--border-forte);
  }

  .busca input:focus-visible {
    outline: none;
    border-color: var(--brand-linha);
    background: var(--tinta-forte);
    box-shadow: 0 0 0 3px var(--brand-soft);
  }

  /* O campo de busca nativo põe um "x" de limpar que briga com a tecla. */
  .busca input::-webkit-search-cancel-button {
    display: none;
  }

  .busca-tecla {
    position: absolute;
    right: 7px;
    pointer-events: none;
  }

  .nav {
    display: flex;
    flex-direction: column;
    gap: 1px;
    flex: 1;
    overflow-y: auto;
  }

  .nav-grupo {
    margin: 16px 0 4px 8px;
    font-size: var(--t-sm);
    font-weight: 500;
    color: var(--text-3);
  }

  .nav-grupo:first-child {
    margin-top: 2px;
  }

  .nav-item {
    display: flex;
    align-items: center;
    gap: 9px;
    height: 30px;
    appearance: none;
    border: 0;
    background: transparent;
    color: var(--text-2);
    font: inherit;
    font-size: var(--t-md);
    font-weight: 500;
    text-align: left;
    padding: 0 8px;
    border-radius: var(--raio-pequeno);
    cursor: pointer;
    transition: background 0.1s ease, color 0.1s ease;
  }

  .nav-item :global(.icone) {
    color: var(--text-3);
    transition: color 0.1s ease;
  }

  .nav-item:hover {
    background: var(--hover);
    color: var(--text);
  }

  /* Seção aberta: um degrau de luz e o texto acende. Sem faixa colorida —
     o laranja já tem trabalho demais para gastar aqui. */
  .nav-item[aria-current="page"] {
    background: var(--ativo);
    color: var(--text);
  }

  .nav-item[aria-current="page"] :global(.icone),
  .nav-item:hover :global(.icone) {
    color: var(--text);
  }

  .rodape {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 0 8px;
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .rodape .versao {
    padding-left: 19px;
    opacity: 0.7;
  }

  .local {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }

  .versao {
    font-variant-numeric: tabular-nums;
  }
</style>
