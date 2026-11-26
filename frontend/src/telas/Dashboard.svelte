<script>
  import { api } from "../lib/api.js";
  import { ROTULO_PRIO } from "../lib/formato.js";
  import Tile from "../componentes/Tile.svelte";
  import Barras from "../componentes/Barras.svelte";
  import ColunasTempo from "../componentes/ColunasTempo.svelte";

  let dados = $state(null);
  let erro = $state("");

  // Indicador vem do banco. Tela sem dados diz que está vazia e de que fase
  // depende — número de exemplo nunca entra.
  const vazio = $derived(dados !== null && dados.total === 0);

  const acha = (lista, chave, valor) =>
    lista.find((x) => x[chave] === valor)?.total ?? 0;

  async function carregar() {
    try {
      dados = await api("/dashboard");
      erro = "";
    } catch (falha) {
      erro = `Falha ao carregar os indicadores: ${falha.message}`;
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
      <h2>Nenhuma demanda ainda</h2>
      <p>
        Os indicadores aparecem aqui quando houver demanda no banco — calculados
        dos registros reais, sem número de exemplo. Crie um card no Kanban ou
        importe uma planilha.
      </p>
    </div>
  {:else if dados}
    <div class="dash">
      <div class="dash-tiles">
        <Tile rotulo="Total de demandas" valor={dados.total} />
        <Tile rotulo="Em andamento" valor={acha(dados.por_coluna, "coluna", "Em andamento")} />
        <Tile rotulo="Concluído" valor={acha(dados.por_coluna, "coluna", "Concluído")} />
        <Tile rotulo="Críticas" valor={acha(dados.por_prioridade, "prioridade", "critica")} />
      </div>

      <div class="dash-grade">
        <div class="cartao dash-bloco">
          <h3>Por prioridade</h3>
          <Barras
            itens={dados.por_prioridade.map((p) => ({
              rotulo: ROTULO_PRIO[p.prioridade] ?? p.prioridade,
              total: p.total,
              prioridade: p.prioridade,
            }))}
            classeFill={(item) => `fill-prio-${item.prioridade}`}
          />
        </div>

        <div class="cartao dash-bloco">
          <h3>Por coluna</h3>
          <Barras itens={dados.por_coluna.map((c) => ({ rotulo: c.coluna, total: c.total }))} />
        </div>

        <div class="cartao dash-bloco">
          <h3>Carga por responsável</h3>
          <Barras
            itens={dados.por_responsavel.map((r) => ({
              rotulo: r.responsavel,
              total: r.total,
            }))}
          />
        </div>

        <div class="cartao dash-bloco">
          <h3>Criados por dia</h3>
          <ColunasTempo itens={dados.por_dia} />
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

  @media (max-width: 900px) {
    .dash-tiles {
      grid-template-columns: repeat(2, 1fr);
    }
    .dash-grade {
      grid-template-columns: 1fr;
    }
  }
</style>
