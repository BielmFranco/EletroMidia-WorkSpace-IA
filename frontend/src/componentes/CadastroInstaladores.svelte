<script>
  // A equipe de campo. É desta lista que o card escolhe o instalador e é por
  // ela que a agenda monta uma linha por pessoa, mesmo numa semana sem obra.
  import { api, postar, apagar } from "../lib/api.js";
  import ListaItem from "./ListaItem.svelte";

  let itens = $state(null);
  let nome = $state("");
  let erro = $state("");
  let aviso = $state("");
  let armado = $state(null); // id com o "remover" armado

  async function carregar() {
    try {
      itens = (await api("/instaladores")).itens;
    } catch (falha) {
      erro = `Não foi possível carregar os instaladores: ${falha.message}`;
    }
  }

  async function cadastrar(evento) {
    evento.preventDefault();
    const limpo = nome.trim();
    if (!limpo) return;
    try {
      await postar("/instaladores", { nome: limpo });
      nome = "";
      erro = "";
      aviso = `${limpo} cadastrado.`;
      await carregar();
    } catch (falha) {
      erro = falha.message;
      aviso = "";
    }
  }

  /** Primeiro clique arma, segundo remove — como o resto das exclusões. */
  async function remover(item) {
    if (armado !== item.id) {
      armado = item.id;
      return;
    }
    armado = null;
    try {
      const feito = await apagar(`/instaladores/${item.id}`);
      erro = "";
      aviso = feito.cards_com_o_nome
        ? `${item.nome} saiu da lista. Os ${feito.cards_com_o_nome} card(s) com esse nome continuam como estão.`
        : `${item.nome} saiu da lista.`;
      await carregar();
    } catch (falha) {
      erro = falha.message;
    }
  }

  carregar();
</script>

<div class="cartao cartao-largo bloco">
  <h2>Instaladores</h2>
  <p class="nota">
    A equipe de campo. O card escolhe o instalador desta lista, e a agenda mostra
    uma linha para cada um — também nas semanas em que ele ainda não tem obra.
  </p>

  <form class="novo" onsubmit={cadastrar}>
    <input
      class="campo"
      type="text"
      maxlength="160"
      placeholder="Nome do instalador ou da equipe"
      aria-label="Nome do instalador"
      bind:value={nome}
    />
    <button class="botao" type="submit" disabled={!nome.trim()}>Cadastrar</button>
  </form>

  {#if erro}<p class="erro">{erro}</p>{/if}
  {#if aviso}<p class="nota sucesso">{aviso}</p>{/if}

  <ul class="lista">
    {#if itens && !itens.length}
      <li class="vazia">Nenhum instalador cadastrado. Cadastre a equipe acima.</li>
    {/if}
    {#each itens ?? [] as item (item.id)}
      <ListaItem
        titulo={item.nome}
        detalhe={item.obras ? `${item.obras} obra(s) nos cards` : "Nenhuma obra ainda"}
      >
        {#snippet acoes()}
          <button
            class="botao botao-perigo"
            class:confirmando={armado === item.id}
            type="button"
            onclick={() => remover(item)}
          >
            {armado === item.id ? "Confirmar: tirar da lista" : "Remover"}
          </button>
        {/snippet}
      </ListaItem>
    {/each}
  </ul>
</div>

<style>
  .bloco {
    margin-top: 16px;
  }

  .novo {
    display: flex;
    gap: 8px;
    margin: 14px 0 4px;
  }

  .novo .campo {
    flex: 1;
    max-width: 360px;
  }

  .lista {
    list-style: none;
    padding: 0;
    margin: 14px 0 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .vazia {
    color: var(--text-3);
    font-size: var(--t-md);
    padding: 8px 0;
  }
</style>
