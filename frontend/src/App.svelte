<script>
  import Navegacao from "./componentes/Navegacao.svelte";
  import Icone from "./componentes/Icone.svelte";
  import CentralAcessibilidade from "./componentes/CentralAcessibilidade.svelte";
  import { api } from "./lib/api.js";
  import { novaConversa, chat } from "./lib/consultor.svelte.js";
  import {
    app,
    PRACAS_FIXAS,
    TITULOS,
    irPara,
    carregarSaude,
    definirPraca,
    registrarEstadosDoBanco,
  } from "./lib/estado.svelte.js";

  import Kanban from "./telas/Kanban.svelte";
  import Importacoes from "./telas/Importacoes.svelte";
  import Consultor from "./telas/Consultor.svelte";
  import Diario from "./telas/Diario.svelte";
  import Agenda from "./telas/Agenda.svelte";
  import Lixeira from "./telas/Lixeira.svelte";
  import Configuracoes from "./telas/Configuracoes.svelte";

  carregarSaude();
  api("/filtros")
    .then((f) => registrarEstadosDoBanco(f?.estados))
    .catch(() => {});

  const opcoesPraca = $derived([...PRACAS_FIXAS, ...app.pracasExtras]);

  function trocarPraca(evento) {
    const nova = evento.currentTarget.value;
    if (nova !== app.praca && !chat.ocupado) {
      // Conversa anterior traz números de outra praça no histórico do modelo.
      novaConversa();
    }
    definirPraca(nova);
  }

  // Cada tela é montada só quando entra e desmontada quando sai. Antes, as
  // oito viviam escondidas no mesmo HTML e qualquer id repetido entre elas
  // virava bug silencioso; agora só existe no DOM o que está na frente.
  const TELAS = {
    kanban: Kanban,
    importacoes: Importacoes,
    consultor: Consultor,
    diario: Diario,
    agenda: Agenda,
    lixeira: Lixeira,
    configuracoes: Configuracoes,
  };

  const Tela = $derived(TELAS[app.view]);

  // O campo "Data" do alto da folha, como no caderno: a data de hoje, de
  // verdade, no formato de quem escreve à mão ("qui, 27/11/2026").
  const hoje = new Date();
  const dataDaFolha = `${hoje.toLocaleDateString("pt-BR", { weekday: "short" }).replace(".", "")}, ${hoje.toLocaleDateString("pt-BR")}`;
  const versao = $derived(app.saude ? `v${app.saude.versao}` : "");
</script>

<div class="app">
  <Navegacao atual={app.view} aoTrocar={irPara} {versao} />

  <main class="conteudo">
    <!-- Cabeçalho fino, de trilha: onde estou, e se o servidor local
         responde. O título grande saiu — o item aceso na lateral já diz a
         seção, e a altura vai para o conteúdo. -->
    <header class="topbar">
      <div class="topo-esquerda">
        <nav class="trilha" aria-label="Você está em">
          <span class="trilha-raiz"><span class="trilha-ponto" aria-hidden="true"></span>Eletromidia</span>
          <span class="trilha-sep" aria-hidden="true">/</span>
          <span class="trilha-atual">
            <Icone nome={app.view} tamanho={15} />
            <h1>{TITULOS[app.view]}</h1>
          </span>
        </nav>

        <div class="praca-caixa" class:praca-isolada={app.praca !== ""}>
          <span class="praca-ponto" aria-hidden="true"></span>
          <select
            class="campo praca-select"
            aria-label="Praça (Estado)"
            title="Filtra todo o sistema pela praça escolhida"
            value={app.praca}
            onchange={trocarPraca}
          >
            {#each opcoesPraca as uf (uf)}
              <option value={uf}>Praça · {uf}</option>
            {/each}
            <option value="">Todas as praças</option>
          </select>
        </div>
      </div>

      <div class="topo-direita">
        <span class="data-folha" title="Data de hoje">
          Data <span>{dataDaFolha}</span>
        </span>
        <div class="estado" data-estado={app.conexao}>
          <span class="ponto"></span>
          <span class="estado-texto">{app.textoConexao}</span>
        </div>
        <CentralAcessibilidade />
      </div>
    </header>

    <Tela />
  </main>
</div>

<style>
  .topo-esquerda {
    display: flex;
    align-items: center;
    gap: 14px;
    min-width: 0;
  }

  .trilha {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    font-size: var(--t-md);
  }

  .praca-caixa {
    position: relative;
    display: inline-flex;
    align-items: center;
    flex: none;
  }

  .praca-ponto {
    position: absolute;
    left: 10px;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--text-3);
    pointer-events: none;
  }

  .praca-caixa.praca-isolada .praca-ponto {
    background: var(--brand);
  }

  .praca-select {
    height: 28px;
    padding-left: 22px;
    padding-right: 26px;
    font-size: var(--t-sm);
    font-weight: 600;
    letter-spacing: 0.01em;
    border-radius: var(--pill);
    border-color: var(--border-forte);
    background-color: var(--surface-2);
    cursor: pointer;
  }

  .praca-caixa.praca-isolada .praca-select {
    border-color: var(--brand-linha);
    color: var(--text);
  }

  /* O campo de data do cabeçalho de caderno: rótulo e o valor sobre uma
     linha, como se tivesse sido preenchido à mão. */
  .data-folha {
    display: inline-flex;
    align-items: baseline;
    gap: 8px;
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .data-folha span {
    min-width: 112px;
    padding: 0 4px 1px;
    border-bottom: 1px solid var(--margem);
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
    text-align: center;
  }

  @media (max-width: 900px) {
    .data-folha {
      display: none;
    }
  }

  .topo-direita {
    display: flex;
    align-items: center;
    gap: 14px;
  }

  /* O nome da empresa é a marca, não um degrau apagado da trilha: caixa
     alta espaçada, peso forte e o laranja legível do tema (--brand-ink tem
     4,5:1 nos dois temas), com um ponto de sinal antes. */
  .trilha-raiz {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    flex: none;
    padding: 3px 10px 3px 8px;
    border: 1px solid transparent;
    border-radius: 999px;
    background: transparent;
    color: var(--brand-ink);
    font-size: var(--t-sm, 12px);
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    line-height: 1.2;
  }

  .trilha-ponto {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--brand);
    box-shadow: 0 0 0 3px var(--brand-soft);
  }

  /* Janela estreita: fica o selo com o nome, a seção encolhe primeiro. */
  .trilha-atual {
    min-width: 0;
  }

  .trilha-atual h1 {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  @media (max-width: 640px) {
    .trilha-raiz {
      padding: 3px 8px;
      letter-spacing: 0.06em;
    }
  }

  .trilha-sep {
    color: var(--text-3);
    opacity: 0.6;
  }

  .trilha-atual {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    color: var(--text);
  }

  .trilha-atual :global(.icone) {
    color: var(--text-2);
  }

  .trilha-atual h1 {
    margin: 0;
    font-size: var(--t-md);
    font-weight: 500;
    letter-spacing: -0.005em;
  }
</style>
