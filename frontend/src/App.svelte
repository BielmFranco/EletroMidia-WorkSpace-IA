<script>
  import Navegacao from "./componentes/Navegacao.svelte";
  import { app, TITULOS, irPara, carregarSaude } from "./lib/estado.svelte.js";

  import Dashboard from "./telas/Dashboard.svelte";
  import Kanban from "./telas/Kanban.svelte";
  import Importacoes from "./telas/Importacoes.svelte";
  import Analytics from "./telas/Analytics.svelte";
  import Assistente from "./telas/Assistente.svelte";
  import Agenda from "./telas/Agenda.svelte";
  import Lixeira from "./telas/Lixeira.svelte";
  import Configuracoes from "./telas/Configuracoes.svelte";

  carregarSaude();

  // Cada tela é montada só quando entra e desmontada quando sai. Antes, as
  // oito viviam escondidas no mesmo HTML e qualquer id repetido entre elas
  // virava bug silencioso; agora só existe no DOM o que está na frente.
  const TELAS = {
    dashboard: Dashboard,
    kanban: Kanban,
    importacoes: Importacoes,
    analytics: Analytics,
    assistente: Assistente,
    agenda: Agenda,
    lixeira: Lixeira,
    configuracoes: Configuracoes,
  };

  const Tela = $derived(TELAS[app.view]);
  const versao = $derived(app.saude ? `v${app.saude.versao}` : "");
</script>

<div class="app">
  <Navegacao atual={app.view} aoTrocar={irPara} {versao} />

  <main class="conteudo">
    <header class="topbar">
      <h1>{TITULOS[app.view]}</h1>
      <div class="estado" data-estado={app.conexao}>
        <span class="ponto"></span>
        <span class="estado-texto">{app.textoConexao}</span>
      </div>
    </header>

    <Tela />
  </main>
</div>
