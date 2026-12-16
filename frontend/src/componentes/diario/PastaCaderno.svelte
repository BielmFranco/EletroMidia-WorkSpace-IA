<script>
  import DocumentoPrevia from "./DocumentoPrevia.svelte";

  let {
    caderno,
    ativo = false,
    quantidade = 0,
    previa = null,
    visao = null,
    hoje = null,
    aoSelecionar,
    aoAdicionar,
  } = $props();

  const textoContador = $derived(
    quantidade === 1 ? "1 entrada" : `${quantidade} entradas`,
  );

  function clicarAdicionar(evento) {
    evento.stopPropagation();
    aoAdicionar?.(caderno.id);
  }
</script>

<article class="pasta-wrap" class:ativa={ativo} data-tema-pasta={caderno.id}>
  <!-- Camada 0: Aba superior da pasta -->
  <div class="pasta-aba" aria-hidden="true"></div>

  <!-- Camada 1: Corpo colorido interativo -->
  <div
    class="pasta-corpo"
    role="button"
    tabindex="0"
    aria-label="Abrir {caderno.titulo}, {textoContador}"
    onclick={() => aoSelecionar?.(caderno.id)}
    onkeydown={(e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        aoSelecionar?.(caderno.id);
      }
    }}
  >
    <!-- Camada 2: Folha traseira sutil + documento branco sobreposto -->
    <div class="pilha-docs">
      <div class="folha-fundo" aria-hidden="true"></div>
      <DocumentoPrevia
        caderno={caderno.id}
        {previa}
        {visao}
        {hoje}
        rotuloVazio={caderno.etiquetaPrevia}
      />
    </div>

    <!-- Camada 3: Painel inferior translúcido (Glassmorphism) sobreposto à base do documento -->
    <div class="pasta-vidro">
      <div class="pasta-info">
        <strong class="pasta-titulo">{caderno.titulo}</strong>
        <span class="pasta-contagem">{textoContador}</span>
      </div>

      <button
        type="button"
        class="btn-adicionar"
        aria-label="Novo registro em {caderno.titulo}"
        title="Novo registro em {caderno.titulo}"
        onclick={clicarAdicionar}
      >
        <span aria-hidden="true">+</span>
      </button>
    </div>
  </div>
</article>

<style>
  .pasta-wrap {
    --pasta-topo: #2f4156;
    --pasta-base: #1b2838;
    --pasta-vidro-1: rgba(34, 49, 66, 0.72);
    --pasta-vidro-2: rgba(20, 30, 42, 0.88);
    --pasta-brilho: rgba(148, 184, 224, 0.28);

    position: relative;
    display: flex;
    flex-direction: column;
    height: 100%;
    min-width: 0;
    padding-top: 13px;
    transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .pasta-wrap[data-tema-pasta="anotacoes"] {
    --pasta-topo: #2563eb;
    --pasta-base: #1444b5;
    --pasta-vidro-1: rgba(30, 88, 224, 0.68);
    --pasta-vidro-2: rgba(18, 60, 168, 0.88);
    --pasta-brilho: rgba(147, 197, 253, 0.35);
  }

  .pasta-wrap[data-tema-pasta="pauta"] {
    --pasta-topo: #7c3aed;
    --pasta-base: #521da8;
    --pasta-vidro-1: rgba(114, 52, 226, 0.68);
    --pasta-vidro-2: rgba(74, 24, 158, 0.88);
    --pasta-brilho: rgba(196, 181, 253, 0.35);
  }

  .pasta-wrap[data-tema-pasta="lembretes"] {
    --pasta-topo: #db2777;
    --pasta-base: #98164f;
    --pasta-vidro-1: rgba(204, 34, 110, 0.68);
    --pasta-vidro-2: rgba(140, 18, 72, 0.88);
    --pasta-brilho: rgba(249, 168, 212, 0.35);
  }

  .pasta-wrap:hover {
    transform: translateY(-3px);
  }

  .pasta-wrap:hover :global(.documento) {
    transform: translateY(-6px);
  }

  .pasta-wrap:hover .folha-fundo {
    transform: translateY(-3px) scale(0.985);
  }

  .pasta-aba {
    position: absolute;
    top: 0;
    left: 16px;
    width: 38%;
    min-width: 92px;
    max-width: 156px;
    height: 18px;
    border-radius: 10px 12px 0 0;
    background: linear-gradient(180deg, var(--pasta-topo), var(--pasta-base));
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-bottom: none;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.25);
    z-index: 0;
  }

  .pasta-corpo {
    position: relative;
    z-index: 1;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-width: 0;
    padding-top: 12px;
    border-radius: 16px;
    background: linear-gradient(155deg, var(--pasta-topo) 0%, var(--pasta-base) 100%);
    border: 1px solid rgba(255, 255, 255, 0.16);
    box-shadow:
      0 12px 26px -12px rgba(0, 0, 0, 0.55),
      inset 0 1px 0 rgba(255, 255, 255, 0.24);
    overflow: hidden;
    cursor: pointer;
    outline: none;
    transition:
      box-shadow 0.18s ease,
      border-color 0.18s ease;
  }

  .pasta-corpo:focus-visible {
    box-shadow:
      0 0 0 2px var(--foco),
      0 14px 28px -12px rgba(0, 0, 0, 0.55);
  }

  .pasta-wrap.ativa .pasta-corpo {
    border-color: var(--brand);
    box-shadow:
      0 0 0 2px var(--brand),
      0 14px 30px -10px rgba(255, 59, 0, 0.35);
  }

  .pasta-wrap.ativa .pasta-aba {
    border-color: var(--brand);
  }

  .pilha-docs {
    position: relative;
    flex: 1;
    display: flex;
    flex-direction: column;
    padding-top: 6px;
  }

  .folha-fundo {
    position: absolute;
    top: 0;
    left: 22px;
    right: 22px;
    height: 28px;
    border-radius: 9px 9px 0 0;
    background: rgba(255, 255, 255, 0.42);
    border: 1px solid rgba(255, 255, 255, 0.45);
    z-index: 1;
    transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .pasta-vidro {
    position: relative;
    z-index: 3;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-top: -40px;
    padding: 15px 16px 14px;
    background: linear-gradient(180deg, var(--pasta-vidro-1), var(--pasta-vidro-2));
    backdrop-filter: blur(18px) saturate(145%);
    -webkit-backdrop-filter: blur(18px) saturate(145%);
    border-top: 1px solid rgba(255, 255, 255, 0.3);
    box-shadow:
      inset 0 1px 0 var(--pasta-brilho),
      0 -8px 20px -10px rgba(0, 0, 0, 0.38);
  }

  .pasta-info {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }

  .pasta-titulo {
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.01em;
    color: #ffffff;
    text-shadow: 0 1px 2px rgba(0, 0, 0, 0.25);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .pasta-contagem {
    font-size: 12px;
    font-weight: 500;
    color: rgba(255, 255, 255, 0.84);
    font-variant-numeric: tabular-nums;
  }

  .btn-adicionar {
    flex: none;
    width: 34px;
    height: 34px;
    border-radius: 50%;
    border: 1px solid rgba(255, 255, 255, 0.34);
    background: rgba(255, 255, 255, 0.16);
    color: #ffffff;
    font-size: 20px;
    font-weight: 500;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    backdrop-filter: blur(8px);
    transition:
      background 0.14s ease,
      border-color 0.14s ease,
      transform 0.14s ease;
  }

  .btn-adicionar:hover {
    background: var(--brand);
    border-color: var(--brand-forte);
    transform: scale(1.06);
  }

  .btn-adicionar:focus-visible {
    outline: 2px solid #ffffff;
    outline-offset: 2px;
  }

  @media (prefers-reduced-motion: reduce) {
    .pasta-wrap,
    .pasta-corpo,
    .folha-fundo,
    .btn-adicionar {
      transition: none;
    }

    .pasta-wrap:hover,
    .pasta-wrap:hover :global(.documento),
    .pasta-wrap:hover .folha-fundo,
    .btn-adicionar:hover {
      transform: none;
    }
  }
</style>
