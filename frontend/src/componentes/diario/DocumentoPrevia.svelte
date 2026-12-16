<script>
  import { rotuloDia } from "../../lib/formato.js";

  let { caderno, previa = null, visao = null, hoje = null, rotuloVazio = "" } = $props();

  const temDadosPainel = $derived(caderno === "painel_geral" && visao !== null);
</script>

<div class="documento" class:vazio={!previa && !temDadosPainel}>
  <div class="doc-cab">
    <span class="doc-etiqueta">{rotuloVazio}</span>
    {#if previa?.data_referencia}
      <span class="doc-data">{rotuloDia(previa.data_referencia)}</span>
    {:else if temDadosPainel && hoje?.data}
      <span class="doc-data">{rotuloDia(hoje.data)}</span>
    {:else if previa?.prioritario}
      <span class="doc-selo-prio">Prioritário</span>
    {/if}
  </div>

  {#if temDadosPainel}
    <div class="doc-metricas">
      <span><strong>{visao.abertas}</strong> abertas</span>
      <span class:risco={visao.criticas_abertas > 0}>
        <strong>{visao.criticas_abertas}</strong> críticas
      </span>
      <span><strong>{visao.instalacoes_semana}</strong> na semana</span>
    </div>
    <p class="doc-linha">
      {#if previa?.resumo}
        {previa.resumo}
      {:else if visao.alertas?.length}
        {visao.alertas[0].texto}
      {:else}
        Nenhum alerta operacional ativo nesta praça.
      {/if}
    </p>
  {:else if previa}
    {#if previa.titulo}
      <p class="doc-titulo">{previa.titulo}</p>
    {/if}
    {#if previa.resumo}
      <p class="doc-linha">{previa.resumo}</p>
    {/if}
  {:else}
    <div class="doc-fantasma" aria-hidden="true">
      <span class="linha l1"></span>
      <span class="linha l2"></span>
      <span class="linha l3"></span>
    </div>
    <p class="doc-vazio-txt">Sem registros ainda</p>
  {/if}
</div>

<style>
  .documento {
    position: relative;
    z-index: 2;
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-height: 124px;
    min-width: 0;
    margin: 0 12px;
    padding: 12px 14px 44px;
    border-radius: 11px 11px 4px 4px;
    background: linear-gradient(180deg, #ffffff 0%, #f5f4f0 100%);
    color: #1c1e24;
    border: 1px solid rgba(255, 255, 255, 0.85);
    box-shadow:
      0 8px 20px rgba(0, 0, 0, 0.24),
      0 1px 0 rgba(255, 255, 255, 0.9) inset;
    transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .doc-cab {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: 11px;
    color: #6b7280;
  }

  .doc-etiqueta {
    font-weight: 600;
    letter-spacing: 0.01em;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .doc-data {
    flex: none;
    font-variant-numeric: tabular-nums;
    color: #525866;
  }

  .doc-selo-prio {
    flex: none;
    padding: 1px 6px;
    border-radius: 999px;
    background: rgba(219, 39, 119, 0.12);
    color: #9d174d;
    font-weight: 600;
    font-size: 10px;
  }

  .doc-metricas {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 11px;
    color: #374151;
    font-variant-numeric: tabular-nums;
  }

  .doc-metricas strong {
    font-weight: 700;
    color: #111827;
  }

  .doc-metricas .risco strong {
    color: #cf2a31;
  }

  .doc-titulo {
    margin: 0;
    font-size: 12.5px;
    font-weight: 600;
    color: #111827;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .doc-linha {
    margin: 0;
    font-size: 11.5px;
    line-height: 1.45;
    color: #4b5563;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .doc-fantasma {
    display: flex;
    flex-direction: column;
    gap: 5px;
    margin-top: 2px;
  }

  .doc-fantasma .linha {
    display: block;
    height: 6px;
    border-radius: 999px;
    background: rgba(15, 23, 42, 0.07);
  }

  .doc-fantasma .l1 {
    width: 78%;
  }

  .doc-fantasma .l2 {
    width: 56%;
  }

  .doc-fantasma .l3 {
    width: 38%;
  }

  .doc-vazio-txt {
    margin: 2px 0 0;
    font-size: 11px;
    color: #7a818f;
  }

  @media (prefers-reduced-motion: reduce) {
    .documento {
      transition: none;
    }
  }
</style>
