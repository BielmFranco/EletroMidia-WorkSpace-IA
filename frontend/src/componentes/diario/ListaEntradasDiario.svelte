<script>
  import { rotuloDia, dataLegivel } from "../../lib/formato.js";
  import { markdownSeguro } from "../../lib/markdown.js";

  let {
    cadernoInfo,
    entradas = [],
    temBusca = false,
    aoNovaEntrada,
    aoLimparBusca,
    aoEditar,
    aoExcluir,
    aoAlternarConcluido,
  } = $props();

  let expandidas = $state(new Set());

  function ehLonga(item) {
    const texto = (item.conteudo ?? "").trim();
    if (texto.length > 160 || texto.includes("\n")) return true;
    if (item.detalhes && (item.detalhes.topicos || item.detalhes.decisoes || item.detalhes.pendencias)) {
      return true;
    }
    return false;
  }

  function resumoCompacto(texto) {
    return String(texto ?? "").replace(/\s+/g, " ").trim();
  }

  function resumoPauta(detalhes) {
    if (!detalhes) return "";
    const partes = [];
    if (detalhes.topicos) partes.push(`Tópicos: ${resumoCompacto(detalhes.topicos)}`);
    if (detalhes.decisoes) partes.push(`Decisões: ${resumoCompacto(detalhes.decisoes)}`);
    if (detalhes.pendencias) partes.push(`Pendências: ${resumoCompacto(detalhes.pendencias)}`);
    return partes.join(" · ");
  }

  function alternarExpandida(id) {
    const proximo = new Set(expandidas);
    if (proximo.has(id)) proximo.delete(id);
    else proximo.add(id);
    expandidas = proximo;
  }
</script>

<section class="historico" aria-label="Entradas de {cadernoInfo.titulo}">
  {#if !entradas.length}
    <div class="estado-vazio">
      <div class="vazio-icone" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 20h9" />
          <path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z" />
        </svg>
      </div>
      <p class="vazio-titulo">
        {temBusca ? "Nada com essa busca" : "Nenhuma entrada ainda"}
      </p>
      <div class="vazio-acoes">
        <button class="btn-escrever-primeira" type="button" onclick={aoNovaEntrada}>
          + Escrever a primeira
        </button>
        {#if temBusca}
          <button class="botao botao-discreto" type="button" onclick={aoLimparBusca}>
            Limpar busca
          </button>
        {/if}
      </div>
    </div>
  {:else}
    <ul class="lista-entradas">
      {#each entradas as item (item.id)}
        {@const longa = ehLonga(item)}
        {@const aberta = expandidas.has(item.id)}
        <li
          class="entrada"
          class:concluida={item.concluido}
          class:prioritaria={item.prioritario && !item.concluido}
          class:expandivel={longa}
          class:aberta={aberta}
        >
          <div class="entrada-topo">
            <div class="entrada-meta">
              {#if item.caderno === "lembretes"}
                <input
                  type="checkbox"
                  checked={item.concluido}
                  aria-label="Marcar lembrete como concluído"
                  onchange={() => aoAlternarConcluido?.(item)}
                />
              {/if}
              {#if item.data_referencia}
                <span class="tag-data">{rotuloDia(item.data_referencia)}</span>
              {/if}
              {#if item.state}
                <span class="tag-uf">{item.state}</span>
              {/if}
              {#if item.prioritario && item.caderno === "lembretes"}
                <span class="tag-prio">Prioritário</span>
              {/if}
              {#if item.titulo}
                <strong class="entrada-titulo">{item.titulo}</strong>
              {/if}
            </div>
            <div class="entrada-botoes">
              {#if longa}
                <button
                  class="botao botao-discreto botao-mini"
                  type="button"
                  aria-expanded={aberta}
                  onclick={() => alternarExpandida(item.id)}
                >
                  {aberta ? "Recolher" : "Ver completa"}
                </button>
              {/if}
              {#if item.caderno !== "painel_geral"}
                <button class="botao botao-discreto botao-mini" type="button" onclick={() => aoEditar?.(item)}>
                  Editar
                </button>
              {/if}
              <button class="botao botao-discreto botao-mini" type="button" onclick={() => aoExcluir?.(item.id)}>
                Excluir
              </button>
            </div>
          </div>

          {#if item.conteudo}
            {#if longa && !aberta}
              <button
                type="button"
                class="entrada-texto compacta"
                onclick={() => alternarExpandida(item.id)}
              >
                {resumoCompacto(item.conteudo)}
              </button>
            {:else}
              <p class="entrada-texto">{item.conteudo}</p>
            {/if}
          {/if}

          {#if item.detalhes}
            {#if !aberta}
              <button
                type="button"
                class="entrada-texto compacta"
                onclick={() => alternarExpandida(item.id)}
              >
                {resumoPauta(item.detalhes)}
              </button>
            {:else}
              <dl class="pauta-blocos">
                {#if item.detalhes.topicos}
                  <dt>Tópicos</dt>
                  <dd>{item.detalhes.topicos}</dd>
                {/if}
                {#if item.detalhes.decisoes}
                  <dt>Decisões</dt>
                  <dd>{item.detalhes.decisoes}</dd>
                {/if}
                {#if item.detalhes.pendencias}
                  <dt>Pendências</dt>
                  <dd>{item.detalhes.pendencias}</dd>
                {/if}
              </dl>
            {/if}
          {/if}

          {#if item.resposta_ia}
            <aside class="leitura-ia" aria-label="Leitura automática da IA">
              <div class="leitura-cab">
                <span class="leitura-selo">Leitura automática · sugestão (não altera o quadro)</span>
                {#if item.ia_motor}
                  <span class="leitura-motor">
                    {item.ia_motor === "local" ? `Local · ${item.ia_modelo || "modelo"}` : "Gemini"}
                  </span>
                {/if}
              </div>
              <div class="leitura-corpo">{@html markdownSeguro(item.resposta_ia)}</div>
            </aside>
          {:else if item.ia_erro}
            <p class="leitura-aviso">{item.ia_erro}</p>
          {/if}

          {#if item.created_at}
            <div class="entrada-rodape">
              <span class="entrada-hora">Registrado em {dataLegivel(item.created_at)}</span>
              {#if longa && !aberta}
                <button
                  class="link-ler-mais"
                  type="button"
                  onclick={() => alternarExpandida(item.id)}
                >
                  Ler anotação completa
                </button>
              {/if}
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .historico {
    display: flex;
    flex-direction: column;
    flex: 1;
    min-width: 0;
  }

  .estado-vazio {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    gap: 14px;
    min-height: 320px;
    padding: 40px 20px;
  }

  .vazio-icone {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    border: 1px solid var(--border-forte);
    background: var(--surface-2);
    color: var(--text-2);
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .vazio-titulo {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
    color: var(--text);
  }

  .vazio-acoes {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .btn-escrever-primeira {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    height: 38px;
    padding: 0 20px;
    border-radius: var(--pill);
    border: 1px solid transparent;
    background: var(--brand);
    color: var(--brand-contrast);
    font-family: var(--fonte);
    font-size: var(--t-sm);
    font-weight: 600;
    cursor: pointer;
    box-shadow: var(--sombra-1);
    transition: background 0.14s ease, transform 0.14s ease;
  }

  .btn-escrever-primeira:hover {
    background: var(--brand-forte);
    transform: translateY(-1px);
  }

  .btn-escrever-primeira:focus-visible {
    outline: 2px solid var(--foco);
    outline-offset: 2px;
  }

  .lista-entradas {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .entrada {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 16px 18px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--fundo-cartao);
    transition: border-color 0.14s ease;
  }

  .entrada.expandivel:not(.aberta):hover {
    border-color: var(--border-forte);
  }

  .entrada.prioritaria {
    border-left: 3px solid var(--brand);
  }

  .entrada.concluida {
    opacity: 0.65;
  }

  .entrada.concluida .entrada-texto {
    text-decoration: line-through;
  }

  .entrada-topo {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .entrada-meta {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    min-width: 0;
  }

  .tag-data,
  .tag-uf,
  .tag-prio {
    font-size: var(--t-xs);
    padding: 1px 8px;
    border-radius: var(--pill);
    border: 1px solid var(--border-forte);
    color: var(--text-2);
  }

  .tag-prio {
    border-color: var(--brand-linha);
    color: var(--brand-ink);
  }

  .entrada-titulo {
    font-size: var(--t-lg);
    font-weight: 600;
  }

  .entrada-botoes {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .entrada-texto {
    margin: 0;
    font-size: 14px;
    line-height: 1.65;
    white-space: pre-wrap;
  }

  /* Mantém cards com texto longo na mesma altura compacta dos demais na lista */
  .entrada-texto.compacta {
    width: 100%;
    padding: 0;
    border: none;
    background: transparent;
    text-align: left;
    font-family: var(--fonte);
    white-space: normal;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    color: var(--text-2);
    cursor: pointer;
  }

  .pauta-blocos {
    display: grid;
    grid-template-columns: 96px 1fr;
    gap: 6px 12px;
    margin: 2px 0 0;
    font-size: var(--t-sm);
  }

  @media (max-width: 520px) {
    .pauta-blocos {
      grid-template-columns: 1fr;
      gap: 2px;
    }
  }

  .pauta-blocos dt {
    color: var(--text-3);
    font-weight: 500;
  }

  .pauta-blocos dd {
    margin: 0;
    white-space: pre-wrap;
    color: var(--text);
  }

  .leitura-ia {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 10px 12px;
    border-radius: var(--raio-pequeno);
    border: 1px dashed var(--brand-linha);
    background: var(--brand-soft);
  }

  .leitura-cab {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }

  .leitura-selo {
    font-size: var(--t-xs);
    font-weight: 600;
    color: var(--brand-ink);
  }

  .leitura-motor {
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .leitura-corpo {
    font-size: var(--t-sm);
    line-height: 1.55;
    color: var(--text);
  }

  .leitura-corpo :global(p) {
    margin: 0 0 6px;
  }

  .leitura-corpo :global(p:last-child) {
    margin-bottom: 0;
  }

  .leitura-aviso {
    margin: 0;
    font-size: var(--t-xs);
    color: var(--amber);
  }

  .entrada-rodape {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .entrada-hora {
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .link-ler-mais {
    border: none;
    background: transparent;
    padding: 0;
    font-family: var(--fonte);
    font-size: var(--t-xs);
    font-weight: 600;
    color: var(--brand-ink);
    cursor: pointer;
  }

  .link-ler-mais:hover {
    text-decoration: underline;
  }

  @media (prefers-reduced-motion: reduce) {
    .btn-escrever-primeira,
    .entrada {
      transition: none;
    }

    .btn-escrever-primeira:hover {
      transform: none;
    }
  }
</style>
