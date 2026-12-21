<script>
  // O Consultor junta o que era o Dashboard e o Assistente numa tela só, em
  // duas partes que não se misturam:
  //
  // 1. Panorama de hoje — calculado aqui, direto do banco (/painel). Funciona
  //    sempre, com a IA ligada ou não, e nada dele sai da máquina.
  // 2. Pergunte ao consultor — o chat. Responde com o motor configurado: o
  //    modelo local (llama.cpp nesta máquina, nada sai daqui) ou o Gemini (pela
  //    internet). A seção diz qual é, sempre. Desligada, diz isso em vez de
  //    sumir com a tela inteira.
  //
  // O modelo consulta pelas mesmas funções que desenham o panorama, então a
  // resposta e o número na tela não divergem.
  import { api, postar, consulta } from "../lib/api.js";
  import { app, irPara, verNaAgenda, verNoQuadro } from "../lib/estado.svelte.js";
  import { markdownSeguro } from "../lib/markdown.js";
  import { chat, decidir, enviarPergunta, novaConversa } from "../lib/consultor.svelte.js";
  import { ROTULO_PRIO, diaDoMes, mesCurto, isoHoje } from "../lib/formato.js";
  import Tile from "../componentes/Tile.svelte";
  import Barras from "../componentes/Barras.svelte";
  import Icone from "../componentes/Icone.svelte";

  // Nome curto de cada consulta para a linha "Consultou:".
  const NOME_FERRAMENTA = {
    resumo_demandas: "resumo",
    listar_colunas: "colunas",
    buscar_demandas: "busca de demandas",
    panorama_operacao: "panorama",
    agenda_da_semana: "agenda",
    buscar_diario: "Diário",
    preparar_mover_card: "preparo de mudança",
    preparar_criar_diario: "proposta no Diário",
    preparar_editar_diario: "edição no Diário",
    preparar_excluir_diario: "exclusão no Diário",
  };

  // Só perguntas que as consultas do modelo conseguem responder.
  const SUGESTOES = [
    "O que precisa de atenção hoje?",
    "Quem está livre esta semana?",
    "Quais obras estão sem data de instalação?",
    "Quais críticas estão sem instalador?",
  ];

  // --- Panorama ---------------------------------------------------------------

  let visao = $state(null);
  let hoje = $state(null);
  let lidoEm = $state("");
  let erroPainel = $state("");

  const pct = (parte, todo) => (todo ? Math.round((parte / todo) * 100) : 0);
  const curto = (iso) => `${diaDoMes(iso)} ${mesCurto(iso)}`;
  const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

  async function carregarPainel() {
    const estado = app.praca;
    try {
      const [v, d] = await Promise.all([
        api(`/painel${consulta({ estado })}`),
        api(`/painel/dia${consulta({ data: isoHoje(), estado })}`),
      ]);
      visao = v;
      hoje = d;
      const agora = new Date();
      lidoEm = `${String(agora.getHours()).padStart(2, "0")}:${String(agora.getMinutes()).padStart(2, "0")}`;
      erroPainel = "";
    } catch (falha) {
      erroPainel = `Falha ao carregar o panorama: ${falha.message}`;
    }
  }

  function seguir(alerta) {
    if (alerta.destino === "agenda") verNaAgenda(isoHoje());
    else irPara("kanban");
  }

  // --- Conversa -----------------------------------------------------------------

  let ligada = $state(null); // null = ainda verificando
  let motor = $state(null); // "local" | "gemini" | "desligado"
  let nomeModelo = $state(null);
  let carregando = $state(false); // modelo local subindo para a memória
  let espera = null;
  let copiado = $state(null);
  let tela = $state(null); // a área que rola, para descer até a resposta

  async function verificar() {
    try {
      const estado = await api("/ia/estado");
      ligada = estado.habilitada;
      motor = estado.motor ?? (estado.habilitada ? "gemini" : "desligado");
      nomeModelo = estado.modelo ?? null;
      // O modelo local leva alguns segundos para carregar. Pede para subir já
      // ao abrir a tela, para a primeira pergunta não pagar essa espera.
      if (motor === "local" && !estado.pronto) aquecer();
    } catch {
      ligada = false;
    }
  }

  async function aquecer() {
    carregando = true;
    try {
      await postar("/ia/aquecer", {});
    } catch {
      carregando = false;
      return;
    }
    const inicio = Date.now();
    const conferir = async () => {
      try {
        const estado = await api("/ia/estado");
        if (estado.pronto) {
          carregando = false;
          return;
        }
      } catch {
        // servidor do app fora do ar: a mensagem de erro vem na pergunta
      }
      // Três minutos é o teto de carga no backend; depois disso, para de
      // perguntar e deixa a primeira mensagem dizer o que houve.
      if (Date.now() - inicio < 180000) espera = setTimeout(conferir, 2000);
      else carregando = false;
    };
    espera = setTimeout(conferir, 1500);
  }

  $effect(() => () => clearTimeout(espera));

  // Contador da espera: no processador a resposta leva 10–20 s, e um número
  // andando mostra que não travou.
  let segundos = $state(0);
  $effect(() => {
    if (!chat.ocupado) {
      segundos = 0;
      return;
    }
    const inicio = Date.now();
    const relogio = setInterval(() => (segundos = Math.floor((Date.now() - inicio) / 1000)), 1000);
    return () => clearInterval(relogio);
  });

  const local = $derived(motor === "local");

  function rolarFim() {
    // Depois do próximo paint: antes disso a altura ainda é a antiga.
    requestAnimationFrame(() => {
      if (tela) tela.scrollTop = tela.scrollHeight;
    });
  }

  function resumoDe(ferramentas) {
    return ferramentas?.find((f) => f.nome === "resumo_demandas")?.resultado ?? null;
  }

  // Lista longa vem do banco para a tela, não pelo texto do modelo.
  function listaDe(ferramentas) {
    return ferramentas?.find((f) => f.resultado?.lista_na_tela)?.resultado ?? null;
  }

  function nomesDe(ferramentas) {
    if (!ferramentas?.length) return "";
    const nomes = [...new Set(ferramentas.map((f) => f.nome))].map(
      (n) => NOME_FERRAMENTA[n] ?? n,
    );
    return `Consultou: ${nomes.join(", ")}`;
  }

  async function enviar(mensagem) {
    rolarFim();
    const enviou = await enviarPergunta(mensagem);
    if (enviou) rolarFim();
  }

  async function aprovar(turno, sim) {
    await decidir(turno, sim);
    // O card andou: o panorama de cima precisa mostrar o quadro novo.
    if (sim && turno.proposta?.estado === "executada") carregarPainel();
  }

  // Voltando à aba com conversa em andamento, abre já no fim dela.
  if (chat.turnos.length) rolarFim();

  async function copiar(indice, conteudo) {
    try {
      await navigator.clipboard.writeText(conteudo);
      copiado = indice;
      setTimeout(() => (copiado = null), 1500);
    } catch {
      // Área de transferência negada: o texto continua selecionável na tela.
    }
  }

  $effect(() => {
    void app.praca;
    carregarPainel();
  });
  verificar();
</script>

<section class="view consultor" bind:this={tela}>
  <!-- 1. Panorama: local, sempre disponível. -->
  <section class="parte" aria-labelledby="titulo-panorama">
    <header class="parte-topo">
      <div>
        <h2 id="titulo-panorama">Panorama de hoje</h2>
        <p class="sub">
          {app.praca ? `Praça ${app.praca}` : "Todas as praças"} · Calculado nesta máquina, direto do banco{lidoEm ? ` · lido às ${lidoEm}` : ""}
        </p>
      </div>
      <button class="botao botao-mini" type="button" onclick={carregarPainel}>Atualizar</button>
    </header>

    {#if erroPainel}<p class="erro">{erroPainel}</p>{/if}

    {#if visao && visao.total === 0}
      <p class="nada">
        Nenhuma demanda no banco ainda. O panorama aparece quando houver cards —
        crie um no Kanban ou importe uma planilha.
      </p>
    {:else if visao}
      {#if visao.alertas.length}
        <ul class="alertas">
          {#each visao.alertas as alerta (alerta.texto)}
            <li class="alerta {alerta.nivel}">
              <i aria-hidden="true"></i>
              <span>{alerta.texto}</span>
              <button class="botao botao-discreto botao-mini" type="button" onclick={() => seguir(alerta)}>
                {alerta.destino === "agenda" ? "Abrir agenda" : "Ver no quadro"}
              </button>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="tudo-certo"><i aria-hidden="true"></i>Nenhum alerta: nada vencido, nenhuma crítica sem instalador.</p>
      {/if}

      <div class="kpis">
        <div class="kpi">
          <span class="kpi-rotulo">Em aberto</span>
          <strong class="kpi-valor">{visao.abertas}</strong>
          <span class="kpi-sub">{plural(visao.criadas_7d, "criada", "criadas")} em 7 dias</span>
        </div>

        <div class="kpi">
          <span class="kpi-rotulo">Críticas em aberto</span>
          <strong class="kpi-valor" class:txt-risco={visao.criticas_abertas > 0}>
            {visao.criticas_abertas}
          </strong>
          <span class="kpi-sub">de {visao.abertas} em aberto</span>
        </div>

        <div class="kpi">
          <span class="kpi-rotulo">Instalações na semana</span>
          <strong class="kpi-valor">{visao.instalacoes_semana}</strong>
          <button class="kpi-link" type="button" onclick={() => verNaAgenda(isoHoje())}>
            {curto(visao.semana.de)} – {curto(visao.semana.ate)} · abrir agenda
          </button>
        </div>

        <div class="kpi destaque">
          <span class="kpi-rotulo">
            Cobertura da agenda
            <i
              class="ajuda"
              title="Parte das obras que tem data de instalação. Obra sem data não aparece na agenda."
              >?</i
            >
          </span>
          <strong class="kpi-valor">{pct(visao.com_data, visao.total)}%</strong>
          <span class="kpi-sub">{visao.com_data} de {visao.total} com data de instalação</span>
        </div>
      </div>

      {#if hoje}
        <!-- O dia de hoje numa linha: o que entrou, o que saiu e quem instala. -->
        <div class="hoje">
          <span class="hoje-rotulo">Hoje</span>
          <span>{plural(hoje.criadas, "criada", "criadas")}</span>
          <span>{plural(hoje.concluidas, "concluída", "concluídas")}</span>
          <span>{plural(hoje.eventos.length, "alteração", "alterações")}</span>
          <span class="hoje-inst">
            {#if hoje.instalacoes.length}
              Instalando hoje:
              {#each hoje.instalacoes.slice(0, 3) as o, i (o.id)}
                <strong title={o.title}>{o.title}</strong><em>{o.installer ? ` (${o.installer})` : ""}</em>{i < Math.min(hoje.instalacoes.length, 3) - 1 ? ", " : ""}
              {/each}
              {#if hoje.instalacoes.length > 3}<em> e mais {hoje.instalacoes.length - 3}</em>{/if}
            {:else}
              Nenhuma instalação marcada para hoje.
            {/if}
          </span>
        </div>
      {/if}
    {/if}
  </section>

  <!-- 2. Conversa: com o motor configurado, dito na tela. -->
  <section class="parte conversa" aria-labelledby="titulo-conversa">
    <header class="parte-topo">
      <div>
        <h2 id="titulo-conversa">Pergunte ao consultor</h2>
        <p class="sub">
          {#if ligada && local}
            Modelo local, nesta máquina — nada sai daqui. Só consulta, não altera nada.
          {:else if ligada}
            Gemini, pela internet. Só consulta — não altera nada.
          {:else}
            Desligado.
          {/if}
        </p>
      </div>
      {#if ligada}
        {#if carregando}
          <span class="selo-carregando">Carregando o modelo…</span>
        {:else}
          <span class="selo-online" class:selo-nuvem={!local}>
            <i aria-hidden="true"></i>{local ? `Local · ${nomeModelo ?? "modelo"}` : "Gemini · internet"}
          </span>
        {/if}
        {#if chat.turnos.length}
          <button class="botao botao-mini botao-discreto" type="button" onclick={novaConversa} disabled={chat.ocupado}>
            Nova conversa
          </button>
        {/if}
      {/if}
    </header>

    {#if ligada === false}
      <div class="desligado">
        <span class="cadeado"><Icone nome="cadeado" tamanho={16} /></span>
        <div>
          <p>
            <strong>A IA está desligada, e nenhum dado sai desta máquina.</strong>
            O panorama acima continua funcionando sem ela.
          </p>
          <p class="nota">
            Para ligar sem internet, copie o pacote do modelo local para a pasta
            <code>ia-local</code> dos dados do app e reabra. Com o Gemini, os
            campos usados em cada pergunta vão para a API do Google.
          </p>
        </div>
      </div>
    {:else if ligada}
      <div class="ia">
        {#if chat.turnos.length === 0}
          <p class="ia-abertura">
            Pergunte em português sobre as demandas, a agenda e os alertas. O
            consultor lê o banco e responde; números em cartão vêm direto da
            consulta, não do texto do modelo.{#if local}{" "}No modelo local, cada
            resposta leva alguns segundos — ele roda no processador desta
            máquina.{/if}
          </p>
        {/if}

        <div class="ia-mensagens">
          {#each chat.turnos as turno, i (i)}
            <!-- A sua pergunta num balão à direita, a resposta em texto
                 corrido com a marca ao lado. Quem fala é dito ao leitor de
                 tela, não escrito em cima de cada turno. -->
            <div class="ia-turno ia-turno-{turno.papel}">
              {#if turno.papel === "assistente"}
                <span class="ia-marca" aria-hidden="true">
                  <Icone nome="marca" tamanho={10} />
                </span>
              {/if}

              <div class="ia-conteudo">
                <span class="sr-only">{turno.papel === "assistente" ? "Consultor:" : "Você:"}</span>
                {#if turno.pendente}
                  <span class="ia-pensando" role="status">
                    <span class="ia-girando" aria-hidden="true"></span>
                    {local ? "Consultando o banco e pensando aqui na máquina" : "Consultando o banco"}
                    {#if segundos > 0}<span class="ia-segundos">{segundos} s</span>{/if}
                  </span>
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
                        <Barras
                          itens={resumo.por_prioridade.map((p) => ({
                            rotulo: ROTULO_PRIO[p.prioridade] ?? p.prioridade,
                            total: p.total,
                            prioridade: p.prioridade,
                          }))}
                          classeFill={(item) => `fill-prio-${item.prioridade}`}
                        />
                      {/if}
                    </div>
                  {/if}

                  <!-- O texto do modelo é escapado antes de virar HTML; ver
                       lib/markdown.js. -->
                  <div class="ia-markdown">{@html markdownSeguro(turno.texto)}</div>

                  {@const lista = listaDe(turno.ferramentas)}
                  {#if lista}
                    <div class="ia-lista">
                      <div class="ia-lista-cabeca">
                        <span>Direto do banco</span>
                        <span>
                          {lista.mostrando === lista.total_encontradas
                            ? `${lista.total_encontradas} demanda(s)`
                            : `${lista.mostrando} de ${lista.total_encontradas}`}
                        </span>
                      </div>
                      <ul>
                        {#each lista.demandas as d (d.id)}
                          <li>
                            <button type="button" class="ia-lista-item" title="Ver no quadro" onclick={() => verNoQuadro(d.titulo)}>
                              <span class="ia-lista-titulo">{d.titulo}</span>
                              <span class="ia-lista-meta">
                                {[d.numero && `nº ${d.numero}`, d.coluna, d.instalador, d.instalacao_inicio && curto(d.instalacao_inicio)]
                                  .filter(Boolean)
                                  .join(" · ")}
                              </span>
                            </button>
                          </li>
                        {/each}
                      </ul>
                      {#if lista.mostrando < lista.total_encontradas}
                        <p class="ia-lista-pe">Mostrando as {lista.mostrando} primeiras. Use os filtros do quadro para ver todas.</p>
                      {/if}
                    </div>
                  {/if}

                  {#if turno.proposta}
                    {@const p = turno.proposta}
                    <!-- Proposta do Consultor: nada mudou ainda. O card só anda
                         no clique em Aprovar, conferido de novo no servidor. -->
                    <div class="ia-proposta" data-estado={p.estado}>
                      <div class="ia-proposta-texto">
                        {#if p.tipo === "mover_card" || !p.tipo}
                          <span class="ia-proposta-rotulo">Mover card</span>
                          <strong>{p.card}</strong>{#if p.numero}<span class="ia-proposta-num"> nº {p.numero}</span>{/if}
                          <span class="ia-proposta-colunas">{p.de} → {p.para}</span>
                        {:else}
                          <span class="ia-proposta-rotulo">{p.rotulo || "Alteração no Diário"}</span>
                          <strong>{p.titulo}</strong>
                          {#if p.resumo}<span class="ia-proposta-colunas">{p.resumo}</span>{/if}
                        {/if}
                      </div>
                      {#if p.estado === "pendente" || p.estado === "enviando"}
                        <div class="ia-proposta-botoes">
                          <button class="botao botao-mini" type="button" disabled={p.estado === "enviando"} onclick={() => aprovar(turno, false)}>Cancelar</button>
                          <button class="botao botao-mini botao-primario" type="button" disabled={p.estado === "enviando"} onclick={() => aprovar(turno, true)}>Aprovar</button>
                        </div>
                      {:else if p.estado === "executada"}
                        <span class="ia-proposta-fim ok">
                          {#if p.tipo === "mover_card" || !p.tipo}
                            Movido para {p.para}
                          {:else if p.tipo === "criar_diario"}
                            Salvo em {p.caderno_nome || "Diário"}
                          {:else if p.tipo === "editar_diario"}
                            Atualizado em {p.caderno_nome || "Diário"}
                          {:else if p.tipo === "excluir_diario"}
                            Excluído de {p.caderno_nome || "Diário"}
                          {:else}
                            Aplicado
                          {/if}
                        </span>
                      {:else if p.estado === "cancelada"}
                        <span class="ia-proposta-fim">Cancelado — nada mudou</span>
                      {:else}
                        <span class="ia-proposta-fim falhou">Não aplicado: {p.aviso}</span>
                      {/if}
                    </div>
                  {/if}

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

        {#if chat.erro}<p class="erro">{chat.erro}</p>{/if}

        <!-- As sugestões ficam no fluxo, logo abaixo da abertura: presas ao
             pé, elas cobriam o texto de cima. -->
        {#if chat.turnos.length === 0}
          <div class="ia-sugestoes">
            {#each SUGESTOES as sugestao (sugestao)}
              <button class="ia-sugestao" type="button" disabled={chat.ocupado} onclick={() => enviar(sugestao)}>
                {sugestao}
              </button>
            {/each}
          </div>
        {/if}

        <!-- Compositor preso ao pé da tela: a conversa rola por trás dele. -->
        <div class="ia-pe">
          <form class="ia-entrada" onsubmit={(e) => { e.preventDefault(); enviar(); }}>
            <input
              type="text"
              bind:value={chat.texto}
              placeholder="Pergunte sobre demandas, agenda ou alertas…"
              aria-label="Pergunta para o consultor"
              autocomplete="off"
            />
            <button
              class="ia-enviar"
              type="submit"
              disabled={chat.ocupado || !chat.texto.trim()}
              aria-label="Enviar"
              title="Enviar"
            >
              <Icone nome="enviar" tamanho={16} />
            </button>
          </form>
        </div>
      </div>
    {/if}
  </section>
</section>

<style>
  .consultor {
    display: flex;
    flex-direction: column;
    gap: 18px;
    padding-bottom: 0;
  }

  /* As duas partes têm o mesmo cabeçalho: título, de onde vêm os dados, e a
     ação à direita. É o que diz, sem legenda, que uma é local e a outra não. */
  .parte {
    display: flex;
    flex-direction: column;
    gap: 12px;
    width: 100%;
    max-width: 1080px;
    margin: 0 auto;
  }

  .parte-topo {
    display: flex;
    align-items: flex-end;
    gap: 12px;
    flex-wrap: wrap;
  }

  .parte-topo > div {
    flex: 1;
    min-width: 0;
  }

  .parte-topo h2 {
    margin: 0;
    font-size: var(--t-xl);
    font-weight: 600;
    letter-spacing: -0.02em;
  }

  .sub {
    margin: 4px 0 0;
    font-size: var(--t-md);
    color: var(--text-3);
  }

  .nada {
    margin: 0;
    padding: 14px 16px;
    border: 1px dashed var(--border-forte);
    border-radius: var(--raio-g);
    color: var(--text-2);
  }

  /* --- Alertas -------------------------------------------------------------- */

  .alertas {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .alerta,
  .tudo-certo {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 0;
    padding: 7px 8px 7px 14px;
    border-radius: var(--raio-g);
    font-size: var(--t-md);
    color: var(--text);
  }

  .alerta span {
    flex: 1;
  }

  .alerta i,
  .tudo-certo i,
  .selo-online i {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: currentColor;
    flex: none;
  }

  .alerta.risco {
    background: color-mix(in srgb, var(--red) 13%, transparent);
    border: 1px solid color-mix(in srgb, var(--red) 28%, transparent);
  }

  .alerta.risco i {
    color: var(--red);
  }

  .alerta.atencao {
    background: color-mix(in srgb, var(--amber) 10%, transparent);
    border: 1px solid color-mix(in srgb, var(--amber) 26%, transparent);
  }

  .alerta.atencao i {
    color: var(--amber);
  }

  .tudo-certo {
    padding: 9px 14px;
    border: 1px solid color-mix(in srgb, var(--green) 26%, transparent);
    background: color-mix(in srgb, var(--green) 9%, transparent);
  }

  .tudo-certo i {
    color: var(--green);
  }

  /* --- Indicadores ------------------------------------------------------------ */

  .kpis {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .kpi {
    display: flex;
    flex-direction: column;
    gap: 5px;
    min-width: 0;
    padding: 14px 16px;
    background: var(--fundo-cartao);
    border: 1px solid var(--border);
    border-radius: 14px;
  }

  .kpi-rotulo {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: var(--t-md);
    color: var(--text-2);
  }

  .kpi-valor {
    font-size: var(--t-2xl);
    font-weight: 600;
    letter-spacing: -0.03em;
    line-height: 1.05;
    font-variant-numeric: tabular-nums;
  }

  .kpi-sub {
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .txt-risco {
    color: var(--red);
  }

  .kpi-link {
    appearance: none;
    align-self: flex-start;
    border: 0;
    padding: 0;
    background: none;
    color: var(--brand-ink);
    font: inherit;
    font-size: var(--t-sm);
    text-align: left;
    cursor: pointer;
  }

  .kpi-link:hover {
    text-decoration: underline;
  }

  /* Destaque invertido: a cor do texto vira fundo — o cartão que salta. */
  .kpi.destaque {
    background: var(--text);
    border-color: transparent;
    color: var(--bg);
  }

  .kpi.destaque .kpi-rotulo,
  .kpi.destaque .kpi-sub {
    color: color-mix(in srgb, var(--bg) 62%, var(--text));
  }

  .kpi.destaque .kpi-valor {
    color: var(--brand);
  }

  .ajuda {
    display: inline-grid;
    place-items: center;
    width: 15px;
    height: 15px;
    border: 1px solid currentColor;
    border-radius: 50%;
    font-size: 10px;
    font-style: normal;
    cursor: help;
  }

  /* --- Hoje ------------------------------------------------------------------- */

  .hoje {
    display: flex;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 6px 16px;
    padding: 10px 14px;
    background: var(--fundo-cartao);
    border: 1px solid var(--border);
    border-radius: var(--raio-g);
    font-size: var(--t-md);
    color: var(--text-2);
  }

  .hoje-rotulo {
    font-weight: 600;
    color: var(--brand-ink);
  }

  .hoje-inst {
    flex: 1 1 260px;
    min-width: 0;
  }

  .hoje-inst strong {
    font-weight: 500;
    color: var(--text);
  }

  .hoje-inst em {
    font-style: normal;
    color: var(--text-3);
  }

  /* --- Conversa ---------------------------------------------------------------- */

  /* A conversa cresce e empurra a tela; o panorama sobe e o compositor fica
     preso ao pé. Assim a leitura é uma rolagem só, sem caixa dentro de caixa. */
  .conversa {
    flex: 1;
    padding-top: 18px;
    border-top: 1px solid var(--border);
  }

  .selo-carregando {
    font-size: var(--t-sm);
    color: var(--text-3);
    animation: respira 1.4s ease-in-out infinite;
  }

  .selo-nuvem {
    color: var(--amber) !important;
  }

  .selo-online {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: var(--t-sm);
    font-weight: 500;
    color: var(--green);
  }

  .desligado {
    display: flex;
    gap: 12px;
    align-items: flex-start;
    padding: 14px 16px;
    background: var(--fundo-cartao);
    border: 1px solid var(--border);
    border-radius: var(--raio-g);
    margin-bottom: 24px;
  }

  .desligado p {
    margin: 0 0 6px;
    color: var(--text-2);
    line-height: 1.55;
  }

  .desligado p:last-child {
    margin-bottom: 0;
  }

  .desligado strong {
    color: var(--text);
    font-weight: 500;
  }

  .cadeado {
    display: grid;
    place-items: center;
    flex: none;
    width: 30px;
    height: 30px;
    border-radius: 8px;
    background: var(--surface-3);
    color: var(--text-2);
  }

  .ia {
    display: flex;
    flex-direction: column;
    gap: 12px;
    flex: 1;
    width: 100%;
    max-width: 760px;
    margin: 0 auto;
  }

  .ia-abertura {
    margin: 0;
    color: var(--text-2);
    line-height: 1.6;
  }

  .ia-mensagens {
    display: flex;
    flex-direction: column;
    gap: 22px;
  }

  .ia-turno {
    display: flex;
    gap: 12px;
    word-break: break-word;
  }

  .ia-turno-usuario {
    justify-content: flex-end;
  }

  .ia-turno-usuario .ia-conteudo {
    max-width: 80%;
    padding: 9px 14px;
    background: var(--surface-3);
    border-radius: 18px;
    color: var(--text);
  }

  .ia-turno-assistente .ia-conteudo {
    flex: 1;
    min-width: 0;
    padding-top: 1px;
  }

  .ia-conteudo {
    display: flex;
    flex-direction: column;
    gap: 12px;
    line-height: 1.6;
    font-size: 14px;
  }

  .ia-marca {
    display: grid;
    place-items: center;
    flex: none;
    width: 22px;
    height: 22px;
    margin-top: 1px;
    border-radius: 6px;
    background: var(--brand);
    color: var(--brand-contrast);
  }

  .ia-marca :global(.icone) {
    fill: currentColor;
    stroke: none;
  }

  /* Enquanto a resposta não chega, o texto respira — parado parece travado. */
  /* Texto parado; só o anel gira. O texto pulsando parecia tela com defeito. */
  .ia-pensando {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    color: var(--text-3);
  }

  .ia-girando {
    width: 12px;
    height: 12px;
    flex: none;
    border: 2px solid var(--border-forte);
    border-top-color: var(--brand);
    border-radius: 50%;
    animation: gira 0.9s linear infinite;
  }

  .ia-segundos {
    font-variant-numeric: tabular-nums;
    opacity: 0.8;
  }

  @keyframes gira {
    to {
      transform: rotate(360deg);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .ia-girando {
      animation: none;
    }
  }

  .ia-rodape {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }

  .ia-acao {
    appearance: none;
    height: 24px;
    background: transparent;
    border: 0;
    color: var(--text-3);
    border-radius: var(--raio-pequeno);
    padding: 0 8px;
    margin-left: -8px;
    font: inherit;
    font-size: var(--t-sm);
    cursor: pointer;
    transition: color 0.12s ease, background 0.12s ease;
  }

  .ia-acao:hover {
    color: var(--text);
    background: var(--hover);
  }

  /* O markdown é gerado por {@html}, então o Svelte não consegue marcar estas
     regras como usadas: `:global` é o que as mantém no build. */
  .ia-markdown :global(p) {
    margin: 0 0 10px;
  }

  .ia-markdown :global(p:last-child) {
    margin-bottom: 0;
  }

  .ia-markdown :global(p.md-titulo) {
    font-weight: 600;
  }

  .ia-markdown :global(ul),
  .ia-markdown :global(ol) {
    margin: 6px 0 12px;
    padding-left: 22px;
  }

  .ia-markdown :global(li) {
    margin: 5px 0;
    padding-left: 4px;
  }

  .ia-markdown :global(li::marker) {
    color: var(--text-3);
  }

  .ia-markdown :global(strong) {
    color: var(--text);
    font-weight: 600;
  }

  .ia-markdown :global(code) {
    background: var(--surface-3);
    border-radius: 4px;
    padding: 1px 5px;
    font-family: var(--mono);
    font-size: 0.88em;
  }

  .ia-cartao {
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-width: 460px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: var(--raio-g);
    padding: 14px;
  }

  .ia-cartao-tiles {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
  }

  .ia-ferramentas {
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  /* Lista vinda do banco: linhas finas, clicáveis, rolando dentro do bloco
     para 50 itens não empurrarem a conversa para fora da tela. */
  .ia-lista {
    margin-top: 12px;
    border: 1px solid var(--border);
    border-radius: var(--raio);
    background: var(--surface-2);
    overflow: hidden;
  }

  .ia-lista-cabeca {
    display: flex;
    justify-content: space-between;
    padding: 8px 12px;
    font-size: var(--t-sm);
    color: var(--text-3);
    border-bottom: 1px solid var(--border);
  }

  .ia-lista ul {
    list-style: none;
    margin: 0;
    padding: 0;
    max-height: 320px;
    overflow-y: auto;
  }

  .ia-lista-item {
    appearance: none;
    display: flex;
    justify-content: space-between;
    gap: 12px;
    width: 100%;
    padding: 7px 12px;
    background: transparent;
    border: 0;
    border-bottom: 1px solid var(--border);
    color: var(--text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .ia-lista li:last-child .ia-lista-item {
    border-bottom: 0;
  }

  .ia-lista-item:hover {
    background: var(--hover);
  }

  .ia-lista-titulo {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .ia-lista-meta {
    flex-shrink: 0;
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .ia-lista-pe {
    margin: 0;
    padding: 8px 12px;
    font-size: var(--t-sm);
    color: var(--text-3);
    border-top: 1px solid var(--border);
  }

  /* Proposta à espera do clique: borda da marca enquanto pendente, neutra
     depois de decidida — o que ainda pede ação salta, o resto assenta. */
  .ia-proposta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    margin-top: 12px;
    padding: 12px 14px;
    border: 1px solid var(--brand-linha);
    border-left: 3px solid var(--brand-forte);
    border-radius: var(--raio);
    background: var(--surface-2);
  }

  .ia-proposta:not([data-estado="pendente"]):not([data-estado="enviando"]) {
    border-color: var(--border);
  }

  .ia-proposta-texto {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }

  .ia-proposta-rotulo {
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .ia-proposta-num,
  .ia-proposta-colunas {
    color: var(--text-2);
    font-size: var(--t-sm);
  }

  .ia-proposta-botoes {
    display: flex;
    gap: 8px;
  }

  .ia-proposta-fim {
    font-size: var(--t-sm);
    color: var(--text-3);
  }

  .ia-proposta-fim.ok {
    color: var(--green);
  }

  .ia-proposta-fim.falhou {
    color: var(--red);
  }

  /* O pé fica preso ao fim da área que rola. O degradê apaga a conversa que
     passa por trás, em vez de uma faixa sólida cortando a pauta da folha. */
  .ia-pe {
    position: sticky;
    bottom: 0;
    display: flex;
    flex-direction: column;
    margin-top: auto;
    padding: 14px 0 20px;
    background: linear-gradient(
      to bottom,
      transparent,
      color-mix(in srgb, var(--surface) calc(var(--alfa-painel) * 100%), transparent) 34%
    );
  }

  .ia-sugestoes {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .ia-sugestao {
    appearance: none;
    height: 30px;
    padding: 0 12px;
    border: 1px solid var(--border-forte);
    border-radius: var(--pill);
    background: var(--fundo-cartao);
    color: var(--text-2);
    font: inherit;
    font-size: var(--t-md);
    cursor: pointer;
    transition: color 0.12s ease, background 0.12s ease;
  }

  .ia-sugestao:hover:not(:disabled) {
    color: var(--text);
    background: var(--superficie-hover);
  }

  .ia-sugestao:disabled {
    opacity: 0.4;
    cursor: not-allowed;
  }

  .ia-entrada {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 52px;
    padding: 8px 8px 8px 18px;
    background: var(--surface-2);
    border: 1px solid var(--border-forte);
    border-radius: 26px;
    box-shadow: var(--sombra-2);
    transition: border-color 0.12s ease;
  }

  .ia-entrada:focus-within {
    border-color: var(--campo-hover);
  }

  .ia-entrada input {
    flex: 1;
    min-width: 0;
    appearance: none;
    background: transparent;
    color: var(--text);
    border: 0;
    padding: 6px 0;
    font: inherit;
    font-size: 14px;
  }

  .ia-entrada input::placeholder {
    color: var(--text-3);
  }

  .ia-entrada input:focus-visible {
    outline: none;
  }

  .ia-enviar {
    appearance: none;
    display: grid;
    place-items: center;
    flex: none;
    width: 34px;
    height: 34px;
    border: 0;
    border-radius: 50%;
    background: var(--text);
    color: var(--bg);
    cursor: pointer;
    transition: background 0.12s ease;
  }

  .ia-enviar:hover:not(:disabled) {
    background: color-mix(in srgb, var(--text) 82%, var(--bg));
  }

  .ia-enviar:disabled {
    background: var(--surface-3);
    color: var(--text-3);
    cursor: not-allowed;
  }

  .ia-enviar :global(.icone) {
    stroke-width: 2.2;
  }

  @media (max-width: 1100px) {
    .kpis {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
