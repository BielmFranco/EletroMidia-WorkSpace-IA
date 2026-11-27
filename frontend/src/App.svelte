<script>
  import Navegacao from "./componentes/Navegacao.svelte";
  import Icone from "./componentes/Icone.svelte";
  import CentralAcessibilidade from "./componentes/CentralAcessibilidade.svelte";
  import { app, TITULOS, irPara, carregarSaude } from "./lib/estado.svelte.js";

  import Kanban from "./telas/Kanban.svelte";
  import Importacoes from "./telas/Importacoes.svelte";
  import Consultor from "./telas/Consultor.svelte";
  import Agenda from "./telas/Agenda.svelte";
  import Lixeira from "./telas/Lixeira.svelte";
  import Configuracoes from "./telas/Configuracoes.svelte";

  carregarSaude();

  // Cada tela é montada só quando entra e desmontada quando sai. Antes, as
  // oito viviam escondidas no mesmo HTML e qualquer id repetido entre elas
  // virava bug silencioso; agora só existe no DOM o que está na frente.
  const TELAS = {
    kanban: Kanban,
    importacoes: Importacoes,
    consultor: Consultor,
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
      <nav class="trilha" aria-label="Você está em">
        <span class="trilha-raiz">Eletromidia</span>
        <span class="trilha-sep" aria-hidden="true">/</span>
        <span class="trilha-atual">
          <Icone nome={app.view} tamanho={15} />
          <h1>{TITULOS[app.view]}</h1>
        </span>
      </nav>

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
  .trilha {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    font-size: var(--t-md);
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

  .trilha-raiz {
    color: var(--text-3);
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
