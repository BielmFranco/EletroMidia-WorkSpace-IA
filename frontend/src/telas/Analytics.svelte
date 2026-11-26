<script>
  import { api } from "../lib/api.js";
  import Tile from "../componentes/Tile.svelte";
  import Barras from "../componentes/Barras.svelte";
  import ColunasTempo from "../componentes/ColunasTempo.svelte";

  let dados = $state(null);
  let erro = $state("");

  const vazio = $derived(dados !== null && dados.concluidos === 0);
  const lt = $derived(dados?.lead_time);

  // Mínimo, mediana, média e máximo na mesma escala de dias.
  const faixas = $derived(
    !lt || lt.amostra === 0
      ? []
      : [
          { rotulo: "Mínimo", total: lt.min_dias },
          { rotulo: "Mediana", total: lt.mediana_dias },
          { rotulo: "Média", total: lt.media_dias },
          { rotulo: "Máximo", total: lt.max_dias },
        ],
  );

  // De onde saiu a conta: sem isto o número parece saber mais do que sabe.
  const base = $derived.by(() => {
    if (!lt) return "";
    const partes = [];
    const semData = lt.amostra - (lt.com_data_do_servico ?? 0);
    if (lt.com_data_do_servico) {
      partes.push(`${lt.com_data_do_servico} com a data real do serviço`);
    }
    if (semData > 0) {
      partes.push(`${semData} contada(s) a partir da entrada no sistema`);
    }
    if (lt.inconsistentes) {
      partes.push(`${lt.inconsistentes} fora da média por data incoerente`);
    }
    return partes.length ? `Base: ${partes.join(" · ")}.` : "";
  });

  async function carregar() {
    try {
      dados = await api("/analytics");
      erro = "";
    } catch (falha) {
      erro = `Falha ao carregar as métricas: ${falha.message}`;
    }
  }

  carregar();
</script>

<section class="view">
  {#if erro}
    <p class="erro">{erro}</p>
  {/if}

  {#if vazio}
    <div class="vazio">
      <h2>Nenhuma demanda concluída ainda</h2>
      <p>
        Lead time e taxa de conclusão saem dos cards que chegaram à coluna
        final. Enquanto nenhum chegar lá, não há o que medir — e número
        inventado não entra.
      </p>
    </div>
  {:else if dados}
    <div class="dash">
      <div class="dash-tiles">
        <Tile rotulo="Concluídas" valor={dados.concluidos} />
        <Tile rotulo="Taxa de conclusão" valor={`${Math.round(dados.taxa_conclusao * 100)}%`} />
        <Tile
          rotulo="Lead time médio"
          valor={lt.media_dias == null ? "—" : `${lt.media_dias} d`}
        />
        <Tile rotulo="Mediana" valor={lt.mediana_dias == null ? "—" : `${lt.mediana_dias} d`} />
      </div>

      <div class="dash-grade">
        <div class="cartao dash-bloco">
          <h3>Lead time em dias</h3>
          <Barras itens={faixas} />
          {#if base}
            <p class="nota base">{base}</p>
          {/if}
        </div>

        <div class="cartao dash-bloco">
          <h3>Concluídas por dia</h3>
          <ColunasTempo itens={dados.concluidos_por_dia} />
        </div>
      </div>
    </div>
  {/if}
</section>

<style>
  .dash {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .dash-tiles {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 14px;
  }

  .dash-grade {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
  }

  .dash-bloco {
    max-width: none;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.28);
  }

  .dash-bloco h3 {
    margin: 0 0 16px;
    font-size: 13px;
    font-weight: 600;
    color: var(--text-2);
  }

  .base {
    margin: 14px 0 0;
  }

  @media (max-width: 900px) {
    .dash-tiles {
      grid-template-columns: repeat(2, 1fr);
    }
    .dash-grade {
      grid-template-columns: 1fr;
    }
  }
</style>
