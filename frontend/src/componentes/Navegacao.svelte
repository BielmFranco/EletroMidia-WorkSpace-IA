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
        { id: "diario", rotulo: "Diário" },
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
    <span class="marca-capsula">
      <span class="marca-orbe" aria-hidden="true"><Icone nome="marca" tamanho={11} /></span>
      <span class="marca-nome"><strong>Eletromidia</strong> Workspace</span>
    </span>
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
  }

  /* Cápsula de vidro: fundo translúcido em degradê, brilho fino na borda de
     cima, sombra embaixo e um fio iridescente na base — o vidro líquido da
     referência, discreto o bastante para não competir com o conteúdo. */
  .marca-capsula {
    --vidro-topo: rgba(255, 255, 255, 0.1);
    --vidro-base: rgba(255, 255, 255, 0.025);
    --vidro-borda: rgba(255, 255, 255, 0.12);
    --vidro-brilho: rgba(255, 255, 255, 0.22);
    --vidro-sombra: rgba(0, 0, 0, 0.45);
    position: relative;
    display: flex;
    align-items: center;
    gap: 8px;
    max-width: 100%;
    height: 36px;
    padding: 0 12px 0 5px;
    overflow: hidden;
    border: 1px solid var(--vidro-borda);
    border-radius: 999px;
    background: linear-gradient(180deg, var(--vidro-topo), var(--vidro-base));
    box-shadow:
      inset 0 1px 0 var(--vidro-brilho),
      inset 0 -1px 2px rgba(0, 0, 0, 0.18),
      0 8px 20px -10px var(--vidro-sombra);
    backdrop-filter: blur(12px) saturate(140%);
  }

  .marca-capsula::after {
    content: "";
    position: absolute;
    right: 18%;
    bottom: 0;
    left: 38%;
    height: 1px;
    background: linear-gradient(90deg, transparent, #7fb4ff 25%, #ff8fd0 50%, #ffd36b 75%, transparent);
    opacity: 0.55;
    pointer-events: none;
  }

  :global(:root[data-tema="claro"]) .marca-capsula {
    --vidro-topo: rgba(255, 255, 255, 0.95);
    --vidro-base: rgba(255, 255, 255, 0.55);
    --vidro-borda: rgba(0, 0, 0, 0.08);
    --vidro-brilho: rgba(255, 255, 255, 1);
    --vidro-sombra: rgba(60, 40, 20, 0.25);
  }

  /* O ícone vira uma lente laranja: luz de cima à esquerda, borda mais
     escura embaixo — a "bolha" da referência, na cor da marca. */
  .marca-orbe {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    flex: none;
    border-radius: 50%;
    color: var(--brand-contrast);
    background: radial-gradient(circle at 35% 28%, #ff9a6e 0%, var(--brand) 55%, #c42c00 100%);
    box-shadow:
      inset 0 1px 1px rgba(255, 255, 255, 0.45),
      inset 0 -2px 3px rgba(0, 0, 0, 0.25),
      0 2px 6px rgba(255, 59, 0, 0.35);
  }

  .marca-orbe :global(.icone) {
    fill: currentColor;
    stroke: none;
  }

  .marca-nome {
    overflow: hidden;
    font-size: var(--t-md);
    font-weight: 400;
    letter-spacing: -0.015em;
    color: var(--text-2);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .marca-nome strong {
    font-weight: 600;
    color: var(--text);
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
