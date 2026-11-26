<script>
  import { api, postar, corrigir, apagar } from "../lib/api.js";

  let { colunas, aoSalvar } = $props();

  let dialogo = $state(null);
  let edicao = $state(null); // null = criando; senão = id do ticket
  let erro = $state("");
  let armado = $state(false);

  let form = $state({
    title: "",
    priority: "media",
    status_id: "",
    assignee: "",
    due_date: "",
    category: "",
  });

  export function abrirNovo() {
    edicao = null;
    erro = "";
    armado = false;
    form = {
      title: "",
      priority: "media",
      status_id: colunas[0]?.id ?? "",
      assignee: "",
      due_date: "",
      category: "",
    };
    dialogo.showModal();
  }

  export function abrirEdicao(ticket) {
    edicao = ticket.id;
    erro = "";
    armado = false;
    form = {
      title: ticket.title,
      priority: ticket.priority,
      status_id: ticket.status_id ?? "",
      assignee: ticket.assignee ?? "",
      due_date: ticket.due_date ?? "",
      category: ticket.category ?? "",
    };
    dialogo.showModal();
  }

  async function salvar(evento) {
    evento.preventDefault();
    const titulo = form.title.trim();
    if (!titulo) return; // o required do input já sinaliza

    try {
      if (edicao === null) {
        // Criar: só manda os opcionais preenchidos.
        const corpo = { title: titulo, priority: form.priority };
        if (form.status_id) corpo.status_id = Number(form.status_id);
        if (form.assignee.trim()) corpo.assignee = form.assignee.trim();
        if (form.due_date) corpo.due_date = form.due_date;
        if (form.category.trim()) corpo.category = form.category.trim();
        await postar("/tickets", corpo);
      } else {
        // Editar: manda os campos editáveis; vazio limpa o campo. A coluna
        // não entra aqui — ela muda pelo arrasto.
        await corrigir(`/tickets/${edicao}`, {
          title: titulo,
          priority: form.priority,
          assignee: form.assignee.trim() || null,
          due_date: form.due_date || null,
          category: form.category.trim() || null,
        });
      }
      dialogo.close();
      aoSalvar();
    } catch (falha) {
      erro = `Não foi possível salvar: ${falha.message}`;
    }
  }

  /** Excluir pede confirmação: primeiro clique arma, segundo exclui. */
  async function excluir() {
    if (edicao === null) return;
    if (!armado) {
      armado = true;
      return;
    }
    try {
      await apagar(`/tickets/${edicao}`);
      dialogo.close();
      aoSalvar();
    } catch (falha) {
      erro = `Não foi possível excluir: ${falha.message}`;
      armado = false;
    }
  }
</script>

<dialog class="dialogo" bind:this={dialogo}>
  <form class="form" onsubmit={salvar}>
    <h3>{edicao === null ? "Novo card" : "Editar card"}</h3>

    <label>
      Título
      <input class="campo" type="text" maxlength="300" required bind:value={form.title} />
    </label>

    <div class="par">
      <label>
        Prioridade
        <select class="campo" bind:value={form.priority}>
          <option value="baixa">Baixa</option>
          <option value="media">Média</option>
          <option value="alta">Alta</option>
          <option value="critica">Crítica</option>
        </select>
      </label>

      {#if edicao === null}
        <!-- Criar escolhe a coluna; editar não, porque coluna muda no arrasto. -->
        <label>
          Coluna
          <select class="campo" bind:value={form.status_id}>
            {#each colunas as coluna (coluna.id)}
              <option value={coluna.id}>{coluna.name}</option>
            {/each}
          </select>
        </label>
      {/if}
    </div>

    <div class="par">
      <label>
        Responsável
        <input class="campo" type="text" maxlength="120" bind:value={form.assignee} />
      </label>
      <label>
        Prazo
        <input class="campo" type="date" bind:value={form.due_date} />
      </label>
    </div>

    <label>
      Categoria
      <input class="campo" type="text" maxlength="80" bind:value={form.category} />
    </label>

    {#if erro}<p class="form-erro">{erro}</p>{/if}

    <div class="acoes">
      {#if edicao !== null}
        <button
          class="botao botao-perigo"
          class:confirmando={armado}
          type="button"
          onclick={excluir}
        >
          {armado ? "Confirmar: vai para a lixeira" : "Excluir"}
        </button>
      {/if}
      <span class="espaco"></span>
      <button class="botao" type="button" onclick={() => dialogo.close()}>Cancelar</button>
      <button class="botao botao-primario" type="submit">
        {edicao === null ? "Criar" : "Salvar"}
      </button>
    </div>
  </form>
</dialog>

<style>
  .form {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 22px;
  }

  .form h3 {
    margin: 0 0 2px;
    font-size: 15px;
    font-weight: 600;
  }

  .form label {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 12px;
    color: var(--text-2);
  }

  .par {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
  }

  .form-erro {
    margin: 0;
    color: var(--red);
    font-size: 12px;
  }

  .acoes {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-top: 4px;
  }

  .espaco {
    flex: 1;
  }
</style>
