<script>
  // Excluir um card nunca apagou nada: a linha fica no banco com `excluido_em`.
  // Esta tela é o que torna isso visível e reversível — e o único lugar da
  // interface que apaga de verdade.
  import { api, apagar, consulta } from "../lib/api.js";
  import { app } from "../lib/estado.svelte.js";
  import { dataLegivel } from "../lib/formato.js";
  import ListaItem from "../componentes/ListaItem.svelte";

  let dados = $state(null);
  let erro = $state("");
  let aviso = $state("");
  // Apagar de vez pede dois cliques. Guardar o id (e não um booleano por
  // botão) garante que armar um desarma o outro.
  let armado = $state(null); // id do card, ou "tudo"
  let ocupado = $state(false);

  async function carregar() {
    erro = "";
    armado = null;
    try {
      dados = await api(`/lixeira${consulta({ estado: app.praca })}`);
    } catch (falha) {
      erro = `Não foi possível ler a lixeira: ${falha.message}`;
    }
  }

  async function restaurar(id) {
    erro = "";
    try {
      const ticket = await api(`/tickets/${id}/restaurar`, { method: "POST" });
      aviso = `"${ticket.title}" voltou para o quadro.`;
      await carregar();
    } catch (falha) {
      erro = `Não foi possível restaurar: ${falha.message}`;
    }
  }

  async function apagarDeVez(id) {
    if (armado !== id) {
      armado = id;
      return;
    }
    ocupado = true;
    try {
      await apagar(`/lixeira/${id}`);
      erro = "";
      aviso = "Card apagado em definitivo.";
      await carregar();
    } catch (falha) {
      erro = `Não foi possível apagar: ${falha.message}`;
    } finally {
      ocupado = false;
      armado = null;
    }
  }

  async function esvaziar() {
    if (armado !== "tudo") {
      armado = "tudo";
      return;
    }
    ocupado = true;
    try {
      const feito = await apagar(`/lixeira${consulta({ estado: app.praca })}`);
      erro = "";
      aviso = `${feito.apagados} card(s) apagados em definitivo.`;
      await carregar();
    } catch (falha) {
      erro = `Não foi possível esvaziar: ${falha.message}`;
    } finally {
      ocupado = false;
      armado = null;
    }
  }

  function detalhe(item) {
    const praca = item.state ? `${item.state} · ` : "";
    const numero = item.external_id ? ` · Nº ${item.external_id}` : "";
    return `${praca}${item.coluna}${numero} · excluído em ${dataLegivel(item.excluido_em)}`;
  }

  $effect(() => {
    void app.praca;
    carregar();
  });
</script>

<section class="view">
  <div class="cartao cartao-largo">
    <h2>Cards excluídos</h2>
    <p class="nota">
      Card excluído sai do quadro mas continua aqui, com o histórico dele.
      Restaurar devolve o card ao fim da coluna de onde saiu. Apagar de vez
      remove do banco e não tem volta.
    </p>

    {#if erro}<p class="erro">{erro}</p>{/if}
    {#if aviso}<p class="nota sucesso">{aviso}</p>{/if}

    {#if dados?.total}
      <div class="acoes-topo">
        <button
          class="botao botao-perigo"
          class:confirmando={armado === "tudo"}
          type="button"
          disabled={ocupado}
          onclick={esvaziar}
        >
          {armado === "tudo"
            ? `Confirmar: apaga ${app.praca ? `os de ${app.praca}` : "tudo"} para sempre`
            : app.praca
              ? `Esvaziar lixeira (${app.praca})`
              : "Esvaziar lixeira"}
        </button>
      </div>
    {/if}

    <ul class="lista">
      {#if dados && !dados.itens.length}
        <li class="vazia">A lixeira está vazia. Nenhum card foi excluído.</li>
      {/if}

      {#each dados?.itens ?? [] as item (item.id)}
        <ListaItem titulo={item.title} detalhe={detalhe(item)}>
          {#snippet acoes()}
            <button class="botao" type="button" onclick={() => restaurar(item.id)}>
              Restaurar
            </button>
            <button
              class="botao botao-perigo"
              class:confirmando={armado === item.id}
              type="button"
              disabled={ocupado}
              onclick={() => apagarDeVez(item.id)}
            >
              {armado === item.id ? "Confirmar: apaga para sempre" : "Apagar de vez"}
            </button>
          {/snippet}
        </ListaItem>
      {/each}

      <!-- A lista é limitada, como o quadro: dizer que há mais evita a
           impressão de que o resto sumiu. -->
      {#if dados && dados.total > dados.itens.length}
        <li class="vazia">
          Mostrando {dados.itens.length} de {dados.total} cards excluídos.
        </li>
      {/if}
    </ul>
  </div>
</section>

<style>
  .acoes-topo {
    margin: 16px 0 4px;
  }

  .lista {
    list-style: none;
    margin: 12px 0 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .vazia {
    color: var(--text-2);
    font-size: 13px;
    padding: 8px 0;
  }
</style>
