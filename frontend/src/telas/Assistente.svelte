<script>
  import { api, postar } from "../lib/api.js";
  import { markdownSeguro } from "../lib/markdown.js";
  import { ROTULO_PRIO } from "../lib/formato.js";
  import Tile from "../componentes/Tile.svelte";
  import Barras from "../componentes/Barras.svelte";

  // Nome curto de cada ferramenta para o chip "Consultou:".
  const NOME_FERRAMENTA = {
    resumo_demandas: "resumo",
    listar_colunas: "colunas",
    buscar_demandas: "busca",
  };

  const SUGESTOES = ["Resumo geral", "O que está vencido?", "Quem tem mais carga?"];

  let ligada = $state(null); // null = ainda verificando
  let turnos = $state([]);
  let conversa = $state(null);
  let texto = $state("");
  let ocupado = $state(false);
  let erro = $state("");
  let copiado = $state(null);
  let caixa = $state(null); // elemento da lista, para rolar ao fim

  async function verificar() {
    try {
      ligada = (await api("/ia/estado")).habilitada;
    } catch {
      ligada = false;
    }
  }

  function rolarFim() {
    // Depois do próximo paint: antes disso a altura ainda é a antiga.
    requestAnimationFrame(() => {
      if (caixa) caixa.scrollTop = caixa.scrollHeight;
    });
  }

  function resumoDe(ferramentas) {
    return ferramentas?.find((f) => f.nome === "resumo_demandas")?.resultado ?? null;
  }

  function nomesDe(ferramentas) {
    if (!ferramentas?.length) return "";
    const nomes = [...new Set(ferramentas.map((f) => f.nome))].map(
      (n) => NOME_FERRAMENTA[n] ?? n,
    );
    return `Consultou: ${nomes.join(", ")}`;
  }

  async function enviar(mensagem) {
    const pergunta = (mensagem ?? texto).trim();
    if (!pergunta || ocupado) return;
    ocupado = true;
    erro = "";
    texto = "";

    turnos = [
      ...turnos,
      { papel: "usuario", texto: pergunta },
      { papel: "assistente", pendente: true },
    ];
    rolarFim();

    try {
      const corpo = { texto: pergunta };
      if (conversa) corpo.conversa_id = conversa;
      const dados = await postar("/ia/mensagem", corpo);
      conversa = dados.conversa_id;
      turnos[turnos.length - 1] = {
        papel: "assistente",
        texto: dados.resposta || "",
        ferramentas: dados.ferramentas ?? [],
      };
    } catch (falha) {
      // Tira o turno vazio: deixar as reticências na tela daria a impressão
      // de que a resposta ainda está vindo.
      turnos = turnos.slice(0, -1);
      erro = `Não foi possível responder: ${falha.message}`;
    } finally {
      ocupado = false;
      rolarFim();
    }
  }

  async function copiar(indice, conteudo) {
    try {
      await navigator.clipboard.writeText(conteudo);
      copiado = indice;
      setTimeout(() => (copiado = null), 1500);
    } catch {
      // Área de transferência negada: o texto continua selecionável na tela.
    }
  }

  verificar();
</script>

<section class="view tela">
  {#if ligada === false}
    <div class="vazio">
      <h2>Assistente desligado</h2>
      <p>
        Para ligar, configure a chave do Gemini (AIDM_IA_HABILITADA=true e
        AIDM_GEMINI_API_KEY). Enquanto desligado, nenhum dado sai da máquina.
      </p>
      <p class="nota">
        Com o assistente ligado, os campos das demandas usados em cada conversa
        são enviados à API do Google.
      </p>
    </div>
  {:else if ligada}
    <div class="ia">
      <div class="ia-mensagens" bind:this={caixa}>
        {#each turnos as turno, i (i)}
          <div class="ia-turno ia-turno-{turno.papel}">
            <div class="ia-autor">
              <span class="ia-avatar">{turno.papel === "assistente" ? "IA" : "Eu"}</span>
              <span class="ia-autor-nome">
                {turno.papel === "assistente" ? "Assistente" : "Você"}
              </span>
            </div>

            <div class="ia-conteudo">
              {#if turno.pendente}
                <span class="ia-reticencias">…</span>
              {:else if turno.papel === "usuario"}
                {turno.texto}
              {:else}
                {@const resumo = resumoDe(turno.ferramentas)}
                {#if resumo}
                  <!-- Números do próprio banco, não do texto do modelo. -->
                  <div class="ia-cartao">
                    <div class="ia-cartao-tiles">
                      <Tile rotulo="Total" valor={resumo.total} />
                      <Tile
                        rotulo="Críticas"
                        valor={resumo.por_prioridade?.find((p) => p.prioridade === "critica")
                          ?.total ?? 0}
                      />
                    </div>
                    {#if resumo.por_prioridade?.length}
                      <div class="ia-cartao-bloco">
                        <span class="ia-cartao-titulo">Por prioridade</span>
                        <Barras
                          itens={resumo.por_prioridade.map((p) => ({
                            rotulo: ROTULO_PRIO[p.prioridade] ?? p.prioridade,
                            total: p.total,
                            prioridade: p.prioridade,
                          }))}
                          classeFill={(item) => `fill-prio-${item.prioridade}`}
                        />
                      </div>
                    {/if}
                  </div>
                {/if}

                <!-- O texto do modelo é escapado antes de virar HTML; ver
                     lib/markdown.js. -->
                <div class="ia-markdown">{@html markdownSeguro(turno.texto)}</div>

                <div class="ia-rodape">
                  <button class="ia-acao" type="button" onclick={() => copiar(i, turno.texto)}>
                    {copiado === i ? "Copiado" : "Copiar"}
                  </button>
                  {#if nomesDe(turno.ferramentas)}
                    <span class="ia-ferramentas">{nomesDe(turno.ferramentas)}</span>
                  {/if}
                </div>
              {/if}
            </div>
          </div>
        {/each}
      </div>

      {#if erro}<p class="erro">{erro}</p>{/if}

      <div class="ia-sugestoes">
        {#each SUGESTOES as sugestao (sugestao)}
          <button class="botao ia-sugestao" type="button" onclick={() => enviar(sugestao)}>
            {sugestao}
          </button>
        {/each}
      </div>

      <form class="ia-entrada" onsubmit={(e) => { e.preventDefault(); enviar(); }}>
        <input
          type="text"
          bind:value={texto}
          placeholder="Pergunte sobre as demandas…"
          autocomplete="off"
        />
        <button class="botao botao-primario" type="submit" disabled={ocupado}>Enviar</button>
      </form>

      <p class="nota ia-aviso">
        O assistente só consulta — não altera nada. Com ele ligado, os dados
        usados na conversa vão para a API do Google.
      </p>
    </div>
  {/if}
</section>

<style>
  .tela {
    display: flex;
    flex-direction: column;
  }

  .ia {
    display: flex;
    flex-direction: column;
    gap: 14px;
    flex: 1;
    min-height: 0;
    width: 100%;
    max-width: 820px;
    margin: 0 auto;
  }

  .ia-mensagens {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    padding: 4px 10px 4px 2px;
    scrollbar-width: thin;
    scrollbar-color: var(--border-forte) transparent;
  }

  /* Um turno ocupa a largura toda, estilo documento: autor em cima, conteúdo
     recuado sob o nome. Divisória fina separa as rodadas. */
  .ia-turno {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 18px 2px;
    border-bottom: 1px solid var(--border);
    word-break: break-word;
  }

  .ia-turno:last-child {
    border-bottom: 0;
  }

  .ia-autor {
    display: flex;
    align-items: center;
    gap: 9px;
  }

  .ia-avatar {
    display: grid;
    place-items: center;
    width: 26px;
    height: 26px;
    border-radius: 8px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }

  .ia-turno-assistente .ia-avatar {
    background: var(--brand);
    color: var(--brand-contrast);
  }

  .ia-turno-usuario .ia-avatar {
    background: var(--surface-2);
    color: var(--text-2);
    border: 1px solid var(--border-forte);
  }

  .ia-autor-nome {
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.02em;
  }

  .ia-turno-assistente .ia-autor-nome {
    color: var(--brand-ink);
  }

  .ia-turno-usuario .ia-autor-nome {
    color: var(--text-2);
  }

  /* Conteúdo recuado para alinhar sob o nome do autor (avatar 26 + gap 9). */
  .ia-conteudo {
    padding-left: 35px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    color: var(--text);
    line-height: 1.55;
  }

  .ia-reticencias {
    color: var(--text-3);
  }

  .ia-rodape {
    display: flex;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
  }

  .ia-acao {
    appearance: none;
    background: transparent;
    border: 1px solid var(--border-forte);
    color: var(--text-2);
    border-radius: var(--raio-pequeno);
    padding: 4px 11px;
    font: inherit;
    font-size: 11px;
    cursor: pointer;
  }

  .ia-acao:hover {
    color: var(--text);
    border-color: var(--text-3);
  }

  /* O markdown é gerado por {@html}, então o Svelte não consegue marcar estas
     regras como usadas: `:global` é o que as mantém no build. */
  .ia-markdown {
    white-space: normal;
    font-size: 14px;
  }

  .ia-markdown :global(p) {
    margin: 0 0 10px;
  }

  .ia-markdown :global(p:last-child) {
    margin-bottom: 0;
  }

  /* Primeira frase em destaque, como a abertura de uma resposta escrita. */
  .ia-markdown :global(> p:first-child) {
    font-weight: 600;
    color: var(--text);
  }

  .ia-markdown :global(p.md-titulo) {
    font-weight: 700;
  }

  .ia-markdown :global(ul),
  .ia-markdown :global(ol) {
    margin: 6px 0 12px;
    padding-left: 22px;
  }

  .ia-markdown :global(li) {
    margin: 6px 0;
    padding-left: 4px;
  }

  .ia-markdown :global(li::marker) {
    color: var(--text-3);
  }

  .ia-markdown :global(strong) {
    color: var(--text);
    font-weight: 650;
  }

  .ia-markdown :global(code) {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 1px 5px;
    font-family: var(--mono);
    font-size: 0.9em;
  }

  .ia-cartao {
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-width: 440px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: var(--raio);
    padding: 14px 16px;
  }

  .ia-cartao-tiles {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
  }

  .ia-cartao-bloco {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .ia-cartao-titulo {
    font-size: 11px;
    font-weight: 600;
    color: var(--text-2);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .ia-ferramentas {
    font-size: 11px;
    color: var(--text-3);
  }

  .ia-sugestoes {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .ia-sugestao {
    font-size: 12px;
    padding: 6px 12px;
  }

  .ia-entrada {
    display: flex;
    gap: 10px;
  }

  .ia-entrada input {
    flex: 1;
    appearance: none;
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-pequeno);
    padding: 11px 14px;
    font: inherit;
  }

  .ia-entrada input:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  .ia-aviso {
    margin: 0;
    text-align: center;
  }
</style>
