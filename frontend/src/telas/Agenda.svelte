<script>
  // Responde "em quais dias existe obra registrada", e nunca "em quais dias
  // alguém está livre": o sistema não conhece férias, folga, feriado nem
  // serviço combinado fora da planilha. Uma obra ocupa todos os dias do seu
  // período, e a agenda não tem hora porque a planilha não tem.
  //
  // A tela abre com a semana inteira montada. Escolher instalador, data
  // inicial e data final para ver uma linha de cada vez era trabalho de
  // planilha: a pergunta real ("quem está onde nesta semana?") agora se
  // responde olhando.
  import { api, postar, consulta } from "../lib/api.js";
  import { verNoQuadro } from "../lib/estado.svelte.js";
  import { ROTULO_PRIO, rotuloDia, diaDoMes, mesCurto, isoHoje, somarDias } from "../lib/formato.js";

  let semanaDe = $state(null); // segunda-feira da semana mostrada
  let agrupar = $state("instalador");
  let instalador = $state("");
  let empresa = $state("");

  let dados = $state(null);
  let erro = $state("");
  let instaladores = $state([]);
  let empresas = $state([]);

  let semData = $state(0); // cards sem período com data no título
  let avisoDatas = $state("");
  let preenchendo = $state(false);

  let obraAberta = $state(null);
  let texto = $state(null);
  let avisoCopia = $state("");
  let dialogoObra = $state(null);
  let dialogoTexto = $state(null);
  let campoTexto = $state(null);

  let pedido = 0; // descarta resposta de consulta que já foi substituída

  const params = $derived({
    de: semanaDe ?? "",
    agrupar,
    instalador,
    empresa,
  });

  const periodo = $derived.by(() => {
    if (!dados) return "—";
    const { de, ate } = dados;
    return mesCurto(de) === mesCurto(ate)
      ? `${diaDoMes(de)} – ${diaDoMes(ate)} de ${mesCurto(ate)}`
      : `${diaDoMes(de)} ${mesCurto(de)} – ${diaDoMes(ate)} ${mesCurto(ate)}`;
  });

  async function carregarSemana() {
    const meu = ++pedido;
    erro = "";
    let resposta;
    try {
      resposta = await api(`/agenda/semana${consulta(params)}`);
    } catch (falha) {
      if (meu === pedido) erro = falha.message;
      return;
    }
    if (meu !== pedido) return; // chegou atrasada; outra já respondeu
    dados = resposta;
    semanaDe = resposta.de;
  }

  async function carregarListas() {
    try {
      instaladores = (await api("/agenda/instaladores")).itens;
    } catch {
      // Lista é conveniência: sem ela a agenda ainda abre inteira.
    }
    try {
      empresas = (await api("/agenda/empresas")).itens;
    } catch {
      /* idem */
    }
  }

  /** Avisa quando há card sem data mas com a data escrita no título. */
  async function conferirDatas() {
    try {
      semData = (await api("/agenda/datas-no-titulo")).cards;
    } catch {
      semData = 0;
    }
  }

  async function preencherDatas() {
    preenchendo = true;
    try {
      const feito = await postar("/agenda/datas-no-titulo", {});
      avisoDatas = `${feito.preenchidos} obra(s) ganharam data e já entram na agenda.`;
      semData = 0;
      await carregarSemana();
      carregarListas();
    } catch (falha) {
      erro = falha.message;
    } finally {
      preenchendo = false;
    }
  }

  async function abrirTexto() {
    avisoCopia = "";
    try {
      texto = (await api(`/agenda/texto${consulta(params)}`)).texto;
    } catch (falha) {
      erro = `Não foi possível montar o texto: ${falha.message}`;
      return;
    }
    dialogoTexto?.showModal();
    campoTexto?.select();
  }

  /** A área de transferência pode ser negada pelo navegador; nesse caso o
   *  texto fica selecionado e o aviso diz o atalho. */
  async function copiarTexto() {
    campoTexto?.select();
    try {
      await navigator.clipboard.writeText(texto);
      avisoCopia = "Copiado.";
    } catch {
      avisoCopia = "Texto selecionado — use Ctrl+C.";
    }
  }

  function abrirObra(obra) {
    obraAberta = obra;
    dialogoObra?.showModal();
  }

  function irAoQuadro() {
    const obra = obraAberta;
    dialogoObra?.close();
    verNoQuadro(obra.external_id || obra.title);
  }

  function trocarSemana(dias) {
    semanaDe = dias === 0 ? null : somarDias(semanaDe ?? isoHoje(), dias);
    carregarSemana();
  }

  function periodoObra(obra) {
    return obra.start_date === obra.end_date
      ? rotuloDia(obra.start_date)
      : `${rotuloDia(obra.start_date)} a ${rotuloDia(obra.end_date)}`;
  }

  // Os detalhes só aparecem quando existem: linha vazia no painel só ocupa
  // espaço e faz a obra parecer menos descrita do que está.
  const detalhes = $derived.by(() => {
    const o = obraAberta;
    if (!o) return [];
    return [
      ["Quando", periodoObra(o)],
      ["Instalador", o.installer],
      ["Empresa", o.assignee],
      ["Torre", o.tower],
      ["Estado", o.state],
      ["Categoria", o.category],
      ["Nº", o.external_id],
    ].filter(([, valor]) => valor);
  });

  carregarListas();
  conferirDatas();
  carregarSemana();
</script>

<section class="view tela">
  <!-- O que a tela diz antes de qualquer clique. -->
  {#if dados}
    {@const r = dados.resumo}
    <div class="visao">
      <div class="tile">
        <strong class="tile-valor">{r.obras}</strong>
        <span class="tile-rotulo">obras na semana</span>
      </div>
      <div class="tile">
        <strong class="tile-valor">{r.pessoas}</strong>
        <span class="tile-rotulo">{r.rotulo_pessoas} em campo</span>
      </div>
      <div class="tile">
        <strong class="tile-valor">{r.dia_cheio ? rotuloDia(r.dia_cheio) : "—"}</strong>
        <span class="tile-rotulo">
          {r.dia_cheio ? `dia mais cheio · ${r.dia_cheio_obras} obras` : "nenhum dia com obra"}
        </span>
      </div>
      <!-- Os três seguintes só existem quando há o que resolver. Tile zerado
           vira ruído e ensina a ignorar a faixa inteira. -->
      {#if r.sem_responsavel}
        <div class="tile tile-alerta">
          <strong class="tile-valor">{r.sem_responsavel}</strong>
          <span class="tile-rotulo">
            {agrupar === "instalador" ? "sem instalador" : "sem empresa"}
          </span>
        </div>
      {/if}
      {#if r.conflitos}
        <div class="tile tile-atencao">
          <strong class="tile-valor">{r.conflitos}</strong>
          <span class="tile-rotulo">dias com duas obras</span>
        </div>
      {/if}
      {#if r.sem_data}
        <div class="tile tile-atencao">
          <strong class="tile-valor">{r.sem_data}</strong>
          <span class="tile-rotulo">obras sem data</span>
        </div>
      {/if}
    </div>
  {/if}

  <div class="barra">
    <div class="navegacao">
      <button class="botao botao-discreto" type="button" aria-label="Semana anterior"
              onclick={() => trocarSemana(-7)}>‹</button>
      <strong class="periodo">{periodo}</strong>
      <button class="botao botao-discreto" type="button" aria-label="Próxima semana"
              onclick={() => trocarSemana(7)}>›</button>
      <button class="botao botao-discreto" type="button" onclick={() => trocarSemana(0)}>
        Esta semana
      </button>
    </div>

    <div class="controles">
      <div class="alternador" role="group" aria-label="Agrupar a agenda por">
        {#each [["instalador", "Instalador"], ["empresa", "Empresa"]] as [valor, rotulo] (valor)}
          <button
            class="botao botao-discreto"
            class:botao-ativo={agrupar === valor}
            type="button"
            aria-pressed={agrupar === valor}
            onclick={() => { agrupar = valor; carregarSemana(); }}
          >{rotulo}</button>
        {/each}
      </div>

      {#if instaladores.length}
        <select class="campo" bind:value={instalador} onchange={carregarSemana}>
          <option value="">Todos os instaladores</option>
          {#each instaladores as item (item.nome)}
            <option value={item.nome}>{item.nome} ({item.obras})</option>
          {/each}
        </select>
      {/if}
      {#if empresas.length}
        <select class="campo" bind:value={empresa} onchange={carregarSemana}>
          <option value="">Todas as empresas</option>
          {#each empresas as item (item.nome)}
            <option value={item.nome}>{item.nome} ({item.obras})</option>
          {/each}
        </select>
      {/if}

      <button class="botao" type="button" onclick={abrirTexto}>Copiar agenda</button>
    </div>
  </div>

  <!-- Só aparece quando há obra fora da agenda por falta de data. -->
  {#if semData || avisoDatas}
    <div class="aviso">
      <span>
        {avisoDatas ||
          `${semData} obra(s) estão fora da agenda por não ter data, mas têm a data escrita no título.`}
      </span>
      {#if semData}
        <button class="botao botao-mini" type="button" disabled={preenchendo}
                onclick={preencherDatas}>
          Usar a data do título em {semData}
        </button>
      {/if}
    </div>
  {/if}

  {#if erro}<p class="erro">{erro}</p>{/if}

  <div class="grade-caixa">
    {#if dados}
      <div class="grade" style="--colunas: {dados.dias.length}">
        <!-- Canto do cabeçalho: a coluna dos nomes não tem título próprio. -->
        <div class="canto">{agrupar === "instalador" ? "Instalador" : "Empresa"}</div>

        {#each dados.dias as dia (dia.data)}
          <div class="dia" class:fds={dia.fim_de_semana} class:hoje={dia.hoje}>
            <span class="dia-nome">{rotuloDia(dia.data).split(" ")[0]}</span>
            <strong class="dia-numero">{String(diaDoMes(dia.data)).padStart(2, "0")}</strong>
            {#if dia.dia_de_envio}
              <!-- A regra da operação é mandar a agenda na quinta. Marcar o dia
                   é o que o sistema pode fazer com honestidade: ele não envia
                   nada sozinho. -->
              <span class="dia-envio" title="Dia de enviar a agenda da semana">envio</span>
            {/if}
            <span class="dia-carga">{dia.obras ? `${dia.obras} obra(s)` : "—"}</span>
          </div>
        {/each}

        {#if !dados.linhas.length}
          <p class="grade-vazia">
            {dados.resumo.sem_data > 0
              ? "Nenhuma obra com data nesta semana. As obras sem data não entram na agenda."
              : "Nenhuma obra registrada nesta semana."}
          </p>
        {/if}

        {#each dados.linhas as linha (linha.nome)}
          <div class="pessoa" class:pessoa-alerta={linha.sem_responsavel}>
            <span class="pessoa-nome" title={linha.nome}>{linha.nome}</span>
            <span class="pessoa-carga">{linha.obras} obra(s) · {linha.dias_com_obra} dia(s)</span>
          </div>

          {#each linha.celulas as celula (celula.data)}
            <div
              class="celula"
              class:celula-conflito={celula.conflito}
              class:celula-vazia={!celula.obras.length}
            >
              {#each celula.obras as obra (obra.id)}
                <button
                  class="obra"
                  class:obra-conflito={celula.conflito}
                  type="button"
                  onclick={() => abrirObra(obra)}
                >
                  <span class="obra-titulo">{obra.title}</span>
                  {#if obra.tipo}<span class="obra-tipo">{obra.tipo}</span>{/if}
                  {#if obra.tower || obra.state}
                    <span class="obra-meta">
                      {[obra.tower ? `Torre ${obra.tower}` : null, obra.state]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  {/if}
                </button>
              {/each}
            </div>
          {/each}
        {/each}
      </div>
    {/if}
  </div>

  <p class="nota rodape">
    Dia sem obra aparece como <strong>sem obra registrada</strong>, e não como
    livre: o sistema não sabe de férias, folga, feriado nem serviço combinado
    fora da planilha. A agenda é por dia — a planilha não traz horário.
  </p>

  <dialog class="dialogo det" bind:this={dialogoObra}>
    {#if obraAberta}
      <div class="det-topo">
        <h3>{obraAberta.title}</h3>
        <button class="botao botao-discreto det-x" type="button" aria-label="Fechar"
                onclick={() => dialogoObra.close()}>✕</button>
      </div>
      <div class="det-selos">
        {#if obraAberta.tipo}<span class="det-tipo">{obraAberta.tipo}</span>{/if}
        <span class="prio prio-{obraAberta.priority}">
          {ROTULO_PRIO[obraAberta.priority] ?? obraAberta.priority}
        </span>
        {#if obraAberta.coluna}<span class="det-coluna">{obraAberta.coluna}</span>{/if}
      </div>
      <div class="det-corpo">
        {#each detalhes as [rotulo, valor] (rotulo)}
          <div class="det-linha">
            <span class="det-rotulo">{rotulo}</span>
            <span class="det-valor">{valor}</span>
          </div>
        {/each}
      </div>
      <div class="det-acoes">
        <!-- Sem isto o painel seria um beco: dá a informação e não deixa agir
             sobre ela. -->
        <button class="botao botao-primario" type="button" onclick={irAoQuadro}>
          Ver no quadro
        </button>
      </div>
    {/if}
  </dialog>

  <!-- O texto da semana abre num diálogo em vez de ir direto para a área de
       transferência porque a cópia silenciosa pode ser negada pelo navegador,
       e porque quem envia quer ler antes de mandar. -->
  <dialog class="dialogo texto" bind:this={dialogoTexto}>
    <div class="det-topo">
      <h3>Agenda da semana</h3>
      <button class="botao botao-discreto det-x" type="button" aria-label="Fechar"
              onclick={() => dialogoTexto.close()}>✕</button>
    </div>
    <p class="nota">
      Pronta para colar. O sistema não envia nada sozinho — ele prepara.
    </p>
    <textarea class="texto-corpo" readonly bind:this={campoTexto} value={texto ?? ""}
              aria-label="Agenda da semana em texto"></textarea>
    <div class="det-acoes espalhado">
      <span class="nota">{avisoCopia}</span>
      <button class="botao botao-primario" type="button" onclick={copiarTexto}>Copiar</button>
    </div>
  </dialog>
</section>

<style>
  /* A semana inteira numa grade: coluna de pessoas à esquerda, um dia por
     coluna. Densa de informação e sem poluição — por isso a cor só aparece
     onde significa alguma coisa (hoje, dia de envio, conflito, sem dono). */
  .tela {
    display: flex;
    flex-direction: column;
    gap: 14px;
    min-height: 0;
  }

  .visao {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }

  .tile {
    flex: 1 1 150px;
    min-width: 140px;
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 13px 15px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--raio);
  }

  .tile-valor {
    font-size: 21px;
    font-weight: 650;
    line-height: 1.15;
    letter-spacing: -0.01em;
    font-variant-numeric: tabular-nums;
  }

  .tile-rotulo {
    font-size: 11.5px;
    color: var(--text-2);
  }

  .tile-alerta {
    border-color: var(--brand);
    background: var(--brand-soft);
  }

  .tile-alerta .tile-valor {
    color: var(--brand-ink);
  }

  .tile-atencao .tile-valor {
    color: var(--amber);
  }

  .barra {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .navegacao,
  .controles {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .periodo {
    font-size: 15px;
    font-weight: 600;
    min-width: 150px;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }

  .navegacao .botao-discreto {
    padding: 6px 11px;
  }

  /* Alternador instalador/empresa: dois botões colados, um pressionado. */
  .alternador {
    display: flex;
    gap: 2px;
    padding: 2px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 999px;
  }

  .alternador .botao {
    border-radius: 999px;
    padding: 6px 13px;
    font-size: 12.5px;
  }

  .aviso {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    padding: 10px 14px;
    border: 1px solid var(--border-forte);
    border-left: 3px solid var(--amber);
    border-radius: var(--raio-pequeno);
    background: var(--surface);
    font-size: 12.5px;
    color: var(--text-2);
  }

  /* A grade rola junto nos dois eixos; a coluna de nomes fica grudada à
     esquerda para não se perder o dono da linha ao rolar a semana. */
  .grade-caixa {
    flex: 1;
    min-height: 0;
    overflow: auto;
    border: 1px solid var(--border);
    border-radius: var(--raio);
    background: var(--surface);
  }

  .grade {
    display: grid;
    grid-template-columns: 172px repeat(var(--colunas, 7), minmax(150px, 1fr));
    min-width: min-content;
  }

  .canto,
  .dia {
    position: sticky;
    top: 0;
    z-index: 2;
    background: var(--surface);
    border-bottom: 1px solid var(--border-forte);
    padding: 11px 13px;
  }

  .canto {
    left: 0;
    z-index: 3;
    border-right: 1px solid var(--border);
    font-size: 11px;
    font-weight: 650;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-3);
    display: flex;
    align-items: flex-end;
  }

  .dia {
    display: flex;
    align-items: baseline;
    gap: 7px;
    flex-wrap: wrap;
  }

  .dia-nome {
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-3);
  }

  .dia-numero {
    font-size: 18px;
    font-weight: 650;
    letter-spacing: -0.01em;
    font-variant-numeric: tabular-nums;
  }

  .dia-carga {
    width: 100%;
    font-size: 11px;
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
  }

  .dia.fds {
    background: var(--bg);
  }

  .dia.fds .dia-numero {
    color: var(--text-3);
  }

  .dia.hoje .dia-numero {
    color: var(--brand-ink);
  }

  .dia.hoje {
    box-shadow: inset 0 -2px 0 var(--brand);
  }

  .dia-envio {
    font-size: 9px;
    font-weight: 650;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--brand-ink);
    border: 1px solid var(--brand);
    border-radius: 999px;
    padding: 1px 6px;
  }

  .pessoa {
    position: sticky;
    left: 0;
    z-index: 1;
    display: flex;
    flex-direction: column;
    gap: 1px;
    justify-content: center;
    padding: 11px 13px;
    background: var(--surface);
    border-right: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
  }

  .pessoa-nome {
    font-size: 12.5px;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .pessoa-carga {
    font-size: 11px;
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
  }

  /* Obra sem instalador (ou sem empresa) é a linha que pede ação, e por isso
     vai no topo e marcada. */
  .pessoa-alerta .pessoa-nome {
    color: var(--brand-ink);
  }

  .celula {
    display: flex;
    flex-direction: column;
    gap: 5px;
    padding: 8px;
    border-bottom: 1px solid var(--border);
    border-left: 1px solid var(--border);
    min-height: 62px;
  }

  .celula-vazia {
    background: linear-gradient(
      135deg,
      transparent 46%,
      var(--border) 46%,
      var(--border) 48%,
      transparent 48%
    );
    background-size: 7px 7px;
    opacity: 0.55;
  }

  /* Duas obras no mesmo dia para a mesma pessoa. Não é erro do sistema, mas é
     a primeira coisa que quem monta a agenda precisa enxergar. */
  .celula-conflito {
    background: rgba(240, 180, 41, 0.07);
  }

  .obra {
    appearance: none;
    display: flex;
    flex-direction: column;
    gap: 3px;
    width: 100%;
    text-align: left;
    font: inherit;
    padding: 7px 9px;
    border: 1px solid var(--border-forte);
    border-left: 3px solid var(--brand);
    border-radius: var(--raio-pequeno);
    background: var(--surface-2);
    color: var(--text);
    cursor: pointer;
    transition: border-color 0.12s ease, transform 0.12s ease;
  }

  .obra:hover {
    border-color: var(--brand);
    transform: translateY(-1px);
  }

  .obra:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  .obra-conflito {
    border-left-color: var(--amber);
  }

  .obra-titulo {
    font-size: 12px;
    font-weight: 600;
    line-height: 1.3;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .obra-tipo {
    align-self: flex-start;
    font-size: 9px;
    font-weight: 650;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--brand-ink);
    background: var(--brand-soft);
    border-radius: 999px;
    padding: 1px 7px;
  }

  .obra-meta {
    font-size: 10.5px;
    color: var(--text-3);
  }

  .grade-vazia {
    grid-column: 1 / -1;
    margin: 0;
    padding: 34px 16px;
    text-align: center;
    color: var(--text-2);
    font-size: 13px;
  }

  .rodape {
    margin: 0;
  }

  /* Painel da obra. Conteúdo denso, moldura discreta: o dado é o protagonista. */
  .det {
    width: min(430px, 92vw);
    padding: 20px 22px 18px;
  }

  .texto {
    width: min(560px, 94vw);
    padding: 20px 22px 18px;
  }

  .det-topo {
    display: flex;
    align-items: flex-start;
    gap: 12px;
  }

  .det-topo h3 {
    margin: 0;
    font-size: 16px;
    line-height: 1.3;
    flex: 1;
  }

  .det-x {
    padding: 4px 9px;
    font-size: 13px;
  }

  .det-selos {
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
    margin-top: 11px;
  }

  .det-tipo {
    font-size: 10px;
    font-weight: 650;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--brand-contrast);
    background: var(--brand);
    border-radius: 999px;
    padding: 3px 9px;
  }

  .det-coluna {
    font-size: 11px;
    color: var(--text-2);
    border: 1px solid var(--border-forte);
    border-radius: 999px;
    padding: 2px 9px;
  }

  .det-corpo {
    display: flex;
    flex-direction: column;
    margin-top: 16px;
  }

  .det-linha {
    display: flex;
    gap: 14px;
    padding: 9px 0;
    border-bottom: 1px solid var(--border);
    font-size: 13px;
  }

  .det-linha:last-child {
    border-bottom: none;
  }

  .det-rotulo {
    width: 92px;
    flex: none;
    color: var(--text-3);
    font-size: 12px;
  }

  .det-valor {
    flex: 1;
    min-width: 0;
  }

  .det-acoes {
    display: flex;
    justify-content: flex-end;
    margin-top: 18px;
  }

  .det-acoes.espalhado {
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .texto-corpo {
    width: 100%;
    height: 320px;
    margin-top: 12px;
    padding: 12px 14px;
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-pequeno);
    font-family: var(--mono);
    font-size: 12px;
    line-height: 1.55;
    resize: vertical;
  }

  .texto-corpo:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }
</style>
