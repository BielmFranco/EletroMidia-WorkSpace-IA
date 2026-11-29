<script>
  import { api, postar } from "../lib/api.js";
  import { app, carregarSaude } from "../lib/estado.svelte.js";
  import { tamanhoLegivel } from "../lib/formato.js";
  import ListaItem from "../componentes/ListaItem.svelte";
  import CadastroInstaladores from "../componentes/CadastroInstaladores.svelte";

  let backups = $state(null);
  let erro = $state("");
  let aviso = $state("");
  // Restaurar descarta o estado atual, então pede dois cliques — como o
  // excluir de um card. O nome do arquivo armado é o que distingue um do outro.
  let armado = $state(null);
  let ocupado = $state(false);

  const saude = $derived(app.saude);

  function quando(iso) {
    if (!iso) return "data desconhecida";
    const data = new Date(iso);
    return Number.isNaN(data.getTime()) ? "data desconhecida" : data.toLocaleString("pt-BR");
  }

  async function carregarBackups() {
    try {
      backups = await api("/backups");
      erro = "";
    } catch (falha) {
      erro = `Falha ao listar as cópias: ${falha.message}`;
    }
  }

  async function backupAgora() {
    ocupado = true;
    try {
      const feito = await postar("/backups", {});
      erro = "";
      aviso = `Cópia criada: ${feito.nome} (${tamanhoLegivel(feito.bytes)}).`;
      await carregarBackups();
    } catch (falha) {
      erro = `Não foi possível fazer o backup: ${falha.message}`;
    } finally {
      ocupado = false;
    }
  }

  async function restaurar(nome) {
    if (armado !== nome) {
      armado = nome;
      return;
    }
    ocupado = true;
    try {
      const feito = await postar("/backups/restaurar", { nome });
      erro = "";
      aviso = `Restaurado de ${feito.restaurado}. O estado anterior foi guardado em ${feito.copia_anterior}.`;
      await carregarBackups();
      // O resumo do banco ainda mostra o estado antigo: sem recarregar, o
      // "N colunas no quadro" mente até o próximo F5.
      carregarSaude();
    } catch (falha) {
      erro = `Não foi possível restaurar: ${falha.message}`;
    } finally {
      ocupado = false;
      armado = null;
    }
  }

  carregarBackups();
</script>

<section class="view">
  <div class="cartao">
    <h2>Configurações</h2>
    <dl class="propriedades">
      <dt>Pasta de dados</dt>
      <dd>{saude?.pasta_dados ?? "—"}</dd>
      <dt>Versão</dt>
      <dd>{saude?.versao ?? "—"}</dd>
      <dt>Banco de dados</dt>
      <dd>{saude ? `pronto · ${saude.colunas_kanban} colunas no quadro` : "—"}</dd>
      <dt>Consultor de IA</dt>
      <dd>
        {saude
          ? saude.ia_motor === "local"
            ? "Modelo local"
            : saude.ia_motor === "gemini"
              ? "Gemini (internet)"
              : "Desligado"
          : "—"}
      </dd>
    </dl>
    <p class="nota">
      {#if saude?.ia_motor === "gemini"}
        Com o Gemini, os campos das demandas usados em cada pergunta são
        enviados à API do Google.
      {:else if saude?.ia_motor === "local"}
        O modelo local roda nesta máquina: nenhum dado sai daqui.
      {:else}
        Nenhum dado sai desta máquina enquanto o consultor estiver desligado.
      {/if}
    </p>
  </div>

  <CadastroInstaladores />

  <div class="cartao cartao-largo bloco">
    <h2>Cópias de segurança</h2>
    <p class="nota">
      O banco é copiado ao abrir o app, no máximo uma vez a cada 12 horas. As 10
      cópias mais recentes ficam guardadas; as antigas são descartadas.
    </p>
    {#if backups}<p class="nota">Guardadas em {backups.pasta}</p>{/if}

    {#if erro}<p class="erro">{erro}</p>{/if}
    {#if aviso}<p class="nota sucesso">{aviso}</p>{/if}

    <div class="acoes-topo">
      <button class="botao" type="button" disabled={ocupado} onclick={backupAgora}>
        Fazer backup agora
      </button>
    </div>

    <ul class="lista">
      {#if backups && !backups.itens.length}
        <li class="vazia">
          Nenhuma cópia ainda. A primeira sai na próxima abertura do app.
        </li>
      {/if}
      {#each backups?.itens ?? [] as item (item.nome)}
        <ListaItem
          titulo={quando(item.criado_em)}
          detalhe={`${tamanhoLegivel(item.bytes)} · ${item.nome}`}
        >
          {#snippet acoes()}
            <button
              class="botao botao-perigo"
              class:confirmando={armado === item.nome}
              type="button"
              disabled={ocupado}
              onclick={() => restaurar(item.nome)}
            >
              {armado === item.nome ? "Confirmar: substitui os dados atuais" : "Restaurar"}
            </button>
          {/snippet}
        </ListaItem>
      {/each}
    </ul>
  </div>
</section>

<style>
  .bloco {
    margin-top: 16px;
  }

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
