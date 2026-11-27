<script>
  // Renomear, reordenar e excluir uma coluna. Tudo atrás do "⋯" do cabeçalho,
  // para o quadro continuar sendo quadro quando ninguém está editando.
  import { untrack } from "svelte";

  import { corrigir, postar, apagar } from "../lib/api.js";

  let { coluna, indice, total, colunas, aoMudar } = $props();

  // Captura o nome uma vez, de proposito: depois disso o campo e do usuario.
  let nome = $state(untrack(() => coluna.name));
  let aviso = $state("");
  let avisoRuim = $state(true);
  let armado = $state(false);
  let destino = $state("");
  let pedindoDestino = $state(false);

  // Excluir coluna nunca apaga card: com card dentro, o backend recusa e diz
  // quantos são, e é aí que o seletor de destino aparece.
  const outras = $derived(colunas.filter((c) => c.id !== coluna.id));

  async function renomear() {
    const limpo = nome.trim();
    if (!limpo || limpo === coluna.name) return;
    try {
      await corrigir(`/colunas/${coluna.id}`, { nome: limpo });
      aoMudar();
    } catch (falha) {
      aviso = falha.message;
      avisoRuim = true;
    }
  }

  async function mover(posicao) {
    try {
      await postar(`/colunas/${coluna.id}/mover`, { posicao });
      aoMudar();
    } catch (falha) {
      aviso = falha.message;
      avisoRuim = true;
    }
  }

  async function excluir(destinoId) {
    try {
      const feito = await apagar(
        `/colunas/${coluna.id}${destinoId ? `?destino=${destinoId}` : ""}`,
      );
      aoMudar(feito.movidos);
    } catch (falha) {
      aviso = falha.message;
      avisoRuim = true;
      if (falha.message.includes("card(s)")) {
        destino = outras[0]?.id ?? "";
        pedindoDestino = true;
      }
    }
  }

  // A última coluna conclui os cards; o backend recusa marcá-la, e a tela
  // diz por quê antes de alguém tentar.
  const ehUltima = $derived(indice === total - 1);

  async function alternarInstalacao(evento) {
    const ativa = evento.currentTarget.checked;
    try {
      const feito = await postar(`/colunas/${coluna.id}/instalacao`, { ativa });
      aoMudar(feito.movidos);
    } catch (falha) {
      evento.currentTarget.checked = !ativa;
      aviso = falha.message;
      avisoRuim = true;
    }
  }

  function clicarExcluir() {
    if (!armado) {
      armado = true;
      aviso = "A coluna sai; os cards não são apagados.";
      avisoRuim = false;
      return;
    }
    armado = false;
    excluir(null);
  }
</script>

<div class="editor">
  <div class="linha">
    <input
      class="entrada"
      type="text"
      maxlength="80"
      aria-label="Nome da coluna"
      bind:value={nome}
      onkeydown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          renomear();
        }
      }}
    />
    <button class="botao botao-mini" type="button" onclick={renomear}>Salvar</button>
  </div>

  <div class="linha">
    <button
      class="botao botao-mini"
      type="button"
      title="Mover a coluna para a esquerda"
      disabled={indice === 0}
      onclick={() => mover(indice - 1)}>←</button
    >
    <button
      class="botao botao-mini"
      type="button"
      title="Mover a coluna para a direita"
      disabled={indice === total - 1}
      onclick={() => mover(indice + 1)}>→</button
    >
    <button
      class="botao botao-mini botao-perigo"
      class:confirmando={armado}
      type="button"
      onclick={clicarExcluir}
    >
      {armado ? "Confirmar" : "Excluir"}
    </button>
  </div>

  <label class="instalacao" class:travada={ehUltima && !coluna.instalacao}>
    <input
      type="checkbox"
      checked={coluna.instalacao}
      disabled={ehUltima && !coluna.instalacao}
      onchange={alternarInstalacao}
    />
    <span>
      Recebe as obras com data de instalação
      <small>
        {ehUltima && !coluna.instalacao
          ? "A última coluna conclui os cards — escolha uma antes dela."
          : "Card que ganhar data vem para cá e entra na agenda. Só anda para a frente."}
      </small>
    </span>
  </label>

  {#if pedindoDestino}
    <div class="linha">
      <select class="entrada" bind:value={destino} aria-label="Coluna de destino dos cards">
        {#each outras as outra (outra.id)}
          <option value={outra.id}>{outra.name}</option>
        {/each}
      </select>
      <button
        class="botao botao-mini botao-perigo confirmando"
        type="button"
        onclick={() => excluir(destino)}>Mover e excluir</button
      >
    </div>
  {/if}

  {#if aviso}
    <p class="aviso" class:ruim={avisoRuim}>{aviso}</p>
  {/if}
</div>

<style>
  .editor {
    display: grid;
    gap: 7px;
    padding: 11px 12px;
    background: var(--surface-2);
    border-bottom: 1px solid var(--border);
  }

  .linha {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .entrada {
    flex: 1;
    min-width: 0;
    appearance: none;
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-pequeno);
    padding: 6px 9px;
    font: inherit;
    font-size: 12.5px;
  }

  .entrada:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  .instalacao {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    font-size: var(--t-sm);
    color: var(--text-2);
    cursor: pointer;
  }

  .instalacao input {
    margin: 2px 0 0;
    accent-color: var(--brand);
  }

  .instalacao small {
    display: block;
    margin-top: 2px;
    font-size: var(--t-xs);
    line-height: 1.45;
    color: var(--text-3);
  }

  .instalacao.travada {
    cursor: not-allowed;
    opacity: 0.6;
  }

  .aviso {
    margin: 0;
    font-size: 11px;
    line-height: 1.4;
    color: var(--text-2);
  }

  .aviso.ruim {
    color: var(--red);
  }
</style>
