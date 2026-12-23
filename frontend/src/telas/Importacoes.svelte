<script>
  import { api, postar } from "../lib/api.js";
  import {
    app,
    PRACAS_FIXAS,
    carregarSaude,
    irParaQuadroDaImportacao,
  } from "../lib/estado.svelte.js";
  import { chaveValor, semAcento } from "../lib/formato.js";

  // Campos do ticket que o usuário pode alimentar da planilha. `obrigatorio`
  // marca o título; `palavras` tenta adivinhar a coluna pelo nome do cabeçalho.
  const CAMPOS = [
    { chave: "title", rotulo: "Título *", obrigatorio: true, palavras: ["titulo", "title", "demanda", "assunto", "tarefa"] },
    { chave: "priority", rotulo: "Prioridade", palavras: ["prioridade", "priority", "prio"] },
    { chave: "due_date", rotulo: "Prazo", palavras: ["prazo", "data", "vencimento", "due"] },
    { chave: "assignee", rotulo: "Responsável", palavras: ["responsavel", "assignee", "owner", "resp"] },
    { chave: "category", rotulo: "Categoria", palavras: ["categoria", "category", "tipo"] },
    { chave: "status", rotulo: "Situação (define a coluna)", palavras: ["status", "situacao", "etapa", "fase", "andamento"] },
    { chave: "description", rotulo: "Descrição", palavras: ["descricao", "description", "detalhe", "obs"] },
    { chave: "external_id", rotulo: "ID externo (dedup)", palavras: ["id", "ext", "external", "codigo", "chave"] },
    { chave: "installer", rotulo: "Instalador", palavras: ["instalador", "tecnico", "montador", "executante", "equipe"] },
    { chave: "tower", rotulo: "Torre / bloco", palavras: ["torre", "bloco"] },
    { chave: "address", rotulo: "Endereço", palavras: ["endereco", "logradouro", "rua", "local"] },
    { chave: "point_code", rotulo: "Cód. Ponto", palavras: ["cod ponto", "ponto", "codigo"] },
    { chave: "screens_count", rotulo: "Telas", palavras: ["telas", "elevadores"] },
    { chave: "state", rotulo: "Estado (UF)", palavras: ["estado", "uf"] },
    { chave: "start_date", rotulo: "Início do serviço", palavras: ["inicio", "agenda", "agendamento", "programacao", "visita"] },
    { chave: "end_date", rotulo: "Fim do serviço", palavras: ["fim", "termino", "conclusao", "entrega"] },
  ];

  let arquivo = $state({ nome: null, conteudo_b64: null, cabecalhos: [] });
  let mapa = $state({}); // campo do ticket -> cabeçalho da planilha
  let preset = $state(null);
  let presetMapa = $state(null); // traz o priority_map quando existe
  let valoresStatus = $state(null);
  let dePara = $state({}); // situação da planilha -> nome da coluna do quadro
  let previa = $state(null);
  let erro = $state("");
  let sucesso = $state("");
  let ocupado = $state(false);
  // Usada só quando a planilha não traz coluna de Estado (UF).
  let pracaSemColuna = $state(app.praca || "PE");

  /** Lê o arquivo escolhido e devolve o conteúdo em base64. */
  async function lerBase64(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binario = "";
    for (const b of bytes) binario += String.fromCharCode(b);
    return btoa(binario);
  }

  /** Procura, para um campo, o cabeçalho cujo nome mais combina.
   *
   * Casa por palavra inteira (token), não por substring: "id" não pode casar
   * com "prior-id-ade". Só palavras longas (4+) casam como pedaço, para pegar
   * "prioridade" a partir de "prio". */
  function adivinhar(campo) {
    for (const header of arquivo.cabecalhos) {
      const nome = semAcento(header);
      const tokens = nome.split(/[^a-z0-9]+/).filter(Boolean);
      const combina = campo.palavras.some(
        (p) => tokens.includes(p) || nome === p || (p.length >= 4 && nome.includes(p)),
      );
      if (combina) return header;
    }
    return "";
  }

  async function analisar(evento) {
    const file = evento.target.files?.[0];
    if (!file) return;
    erro = "";
    sucesso = "";
    previa = null;
    valoresStatus = null;
    ocupado = true;

    try {
      arquivo.nome = file.name;
      arquivo.conteudo_b64 = await lerBase64(file);
      const dados = await postar("/importacoes/analise", {
        nome: arquivo.nome,
        conteudo_b64: arquivo.conteudo_b64,
      });
      arquivo.cabecalhos = dados.cabecalhos;

      preset = dados.preset;
      presetMapa = dados.preset?.mapa ?? null;
      // Com preset, o mapeamento vem pronto; sem ele, cada campo tenta
      // adivinhar a coluna pelo nome do cabeçalho.
      mapa = {};
      for (const campo of CAMPOS) {
        const escolha = presetMapa ? (presetMapa[campo.chave] ?? "") : adivinhar(campo);
        if (escolha) mapa[campo.chave] = escolha;
      }
      await carregarValoresStatus();
    } catch (falha) {
      erro = `Não foi possível ler o arquivo: ${falha.message}`;
    } finally {
      ocupado = false;
    }
  }

  /** Busca os valores distintos da coluna de situação e monta o de/para. */
  async function carregarValoresStatus() {
    valoresStatus = null;
    dePara = {};
    const coluna = mapa.status;
    if (!coluna || !arquivo.conteudo_b64) return;

    try {
      valoresStatus = await postar("/importacoes/valores", {
        nome: arquivo.nome,
        conteudo_b64: arquivo.conteudo_b64,
        coluna,
      });
    } catch (falha) {
      erro = `Não foi possível ler os valores de "${coluna}": ${falha.message}`;
      return;
    }

    // Pré-seleciona quando a planilha já escreve o nome da coluna
    // ("Concluído"), ou quando um preset trouxe o de/para pronto.
    for (const item of valoresStatus.valores) {
      const doPreset = presetMapa?.status_map?.[item.valor];
      const igual = valoresStatus.colunas_kanban.find(
        (n) => chaveValor(n) === chaveValor(item.valor),
      );
      dePara[item.valor] = doPreset ?? igual ?? "";
    }
  }

  /** Monta o objeto de mapeamento para a API. */
  function montarMapa() {
    const saida = { ...mapa };
    for (const [campo, valor] of Object.entries(saida)) {
      if (!valor) delete saida[campo];
    }
    // Se o preset derivou prioridade e a coluna dela não foi trocada, leva
    // junto o mapa de valores (ex.: "Vencido" -> crítica).
    if (presetMapa?.priority_map && saida.priority === presetMapa.priority) {
      saida.priority_map = presetMapa.priority_map;
    }
    if (saida.status) {
      const mapaStatus = {};
      for (const [valor, coluna] of Object.entries(dePara)) {
        if (coluna) mapaStatus[valor] = coluna;
      }
      if (Object.keys(mapaStatus).length) saida.status_map = mapaStatus;
    }
    return saida;
  }

  function corpoPedido() {
    const m = montarMapa();
    const corpo = {
      nome: arquivo.nome,
      conteudo_b64: arquivo.conteudo_b64,
      mapa: m,
    };
    if (!m.state && pracaSemColuna) {
      corpo.estado_padrao = pracaSemColuna;
    }
    return corpo;
  }

  async function verPrevia() {
    erro = "";
    sucesso = "";
    if (!mapa.title) {
      erro = "Escolha a coluna do título antes de ver a prévia.";
      return;
    }
    ocupado = true;
    try {
      previa = await postar("/importacoes/previa", corpoPedido());
    } catch (falha) {
      erro = falha.message;
    } finally {
      ocupado = false;
    }
  }

  async function importar() {
    erro = "";
    ocupado = true;
    try {
      const feito = await postar("/importacoes", corpoPedido());
      const atualizados = feito.atualizados ? `, ${feito.atualizados} atualizada(s)` : "";
      const estados = feito.estados ?? [];
      const sufixoPraca =
        estados.length === 1
          ? ` · Praça ${estados[0]}`
          : estados.length > 1
            ? ` · Praças ${estados.join(", ")}`
            : "";
      const mensagem = `Importação ${feito.status}: ${feito.criados} demanda(s) gravada(s)${atualizados}${sufixoPraca}.`;
      sucesso = mensagem;
      previa = null; // prévia consumida
      carregarSaude();
      // Salta direto para o Kanban isolado da praça importada.
      irParaQuadroDaImportacao(mensagem, estados);
    } catch (falha) {
      erro = falha.message;
    } finally {
      ocupado = false;
    }
  }

  // Só atualizar também é trabalho: o botão não pode ficar morto.
  const podeImportar = $derived(
    previa !== null && (previa.validos > 0 || previa.atualizados > 0),
  );

  const notaStatus = $derived.by(() => {
    if (!valoresStatus) return "";
    if (!valoresStatus.valores.length) {
      return `A coluna "${mapa.status}" está vazia em todas as linhas. Todos os cards entram na primeira coluna do quadro.`;
    }
    const sobrando = valoresStatus.distintos - valoresStatus.valores.length;
    return sobrando
      ? `A coluna "${mapa.status}" tem ${valoresStatus.distintos} valores diferentes; aparecem os ${valoresStatus.valores.length} mais frequentes. Os demais entram na primeira coluna.`
      : "Entre parênteses, quantas linhas trazem cada situação. O que ficar em “primeira coluna” entra no começo do quadro.";
  });
</script>

<section class="view">
  <div class="cartao cartao-largo">
    <h2>Importar planilha</h2>
    <p class="nota">
      Aceita .xlsx e .csv. Nada é gravado até você revisar a prévia e confirmar.
    </p>

    <div class="linha">
      <input type="file" accept=".xlsx,.csv" onchange={analisar} disabled={ocupado} />
    </div>

    {#if erro}<p class="erro">{erro}</p>{/if}

    {#if arquivo.cabecalhos.length}
      <div class="etapa">
        <h3>Mapear colunas</h3>
        {#if preset}
          <p class="preset">
            Formato reconhecido: {preset.nome}. Mapeamento preenchido
            automaticamente — é só ver a prévia e importar.
          </p>
        {/if}
        <p class="nota">
          Ligue cada campo do ticket a uma coluna da planilha. Só o título é
          obrigatório.
        </p>

        <dl class="mapa">
          {#each CAMPOS as campo (campo.chave)}
            <dt>{campo.rotulo}</dt>
            <dd>
              <select
                bind:value={mapa[campo.chave]}
                onchange={campo.chave === "status" ? carregarValoresStatus : undefined}
              >
                <option value="">{campo.obrigatorio ? "— escolher —" : "— não importar —"}</option>
                {#each arquivo.cabecalhos as header (header)}
                  <option value={header}>{header}</option>
                {/each}
              </select>
            </dd>
          {/each}
        </dl>

        {#if !mapa.state}
          <div class="status">
            <h4>Praça das demandas</h4>
            <p class="nota">
              Esta planilha não tem coluna de Estado (UF) mapeada. Escolha a
              praça onde os cards entram para não misturar com outros estados.
            </p>
            <dl class="mapa">
              <dt>Praça destino</dt>
              <dd>
                <select bind:value={pracaSemColuna}>
                  {#each PRACAS_FIXAS as sigla (sigla)}
                    <option value={sigla}>{sigla}</option>
                  {/each}
                  <option value="">Sem praça definida</option>
                </select>
              </dd>
            </dl>
          </div>
        {/if}

        {#if valoresStatus}
          <div class="status">
            <h4>Situação da planilha para coluna do quadro</h4>
            <p class="nota">{notaStatus}</p>
            <dl class="mapa">
              {#each valoresStatus.valores as item (item.valor)}
                <dt>{item.valor} ({item.linhas})</dt>
                <dd>
                  <select bind:value={dePara[item.valor]}>
                    <option value="">— primeira coluna —</option>
                    {#each valoresStatus.colunas_kanban as nome (nome)}
                      <option value={nome}>{nome}</option>
                    {/each}
                  </select>
                </dd>
              {/each}
            </dl>
          </div>
        {/if}

        <button class="botao" type="button" disabled={ocupado} onclick={verPrevia}>
          Ver prévia
        </button>
      </div>
    {/if}

    {#if previa}
      <div class="etapa">
        <h3>Prévia</h3>
        {#if previa.estados?.length === 1}
          <p class="preset">
            Praça identificada: <strong>{previa.estados[0]}</strong>. Ao
            importar, o sistema abrirá automaticamente o Kanban de {previa.estados[0]}.
          </p>
        {:else if (previa.estados?.length ?? 0) > 1}
          <p class="nota">
            Praças na planilha: <strong>{previa.estados.join(", ")}</strong>. Ao
            importar, o quadro abrirá em Todas as praças.
          </p>
        {/if}
        <ul class="resumo">
          <li class="ok"><span class="num">{previa.validos}</span>entram</li>
          <li class="upd"><span class="num">{previa.atualizados ?? 0}</span>atualizam</li>
          <li class="dup"><span class="num">{previa.duplicados.length}</span>sem mudança</li>
          <li class="rej"><span class="num">{previa.rejeitados.length}</span>recusadas</li>
        </ul>

        {#if previa.rejeitados.length}
          <div class="aviso">
            <h4>Linhas recusadas</h4>
            <ul>
              {#each previa.rejeitados as r (r.linha)}
                <li>Linha {r.linha}: {r.motivo}</li>
              {/each}
            </ul>
          </div>
        {/if}

        <!-- Mudar card de coluna é o efeito menos esperado de uma reimportação:
             dizer quantos antes do clique, não depois. -->
        {#if previa.atualizados}
          <div class="aviso">
            <h4>Cards que já existem</h4>
            <p class="nota">
              {previa.mudam_de_coluna
                ? `${previa.atualizados} card(s) já existem e serão atualizados; ${previa.mudam_de_coluna} mudam de coluna.`
                : `${previa.atualizados} card(s) já existem e serão atualizados.`}
            </p>
            <ul>
              {#each previa.exemplos_atualizados ?? [] as item (item.titulo)}
                <li>
                  {item.titulo}: {item.campos.length ? item.campos.join(", ") : "coluna"}{item.muda_coluna
                    ? " (muda de coluna)"
                    : ""}
                </li>
              {/each}
            </ul>
          </div>
        {/if}

        <!-- Situações que não casaram com coluna nenhuma: dizer antes de
             gravar, não deixar o usuário descobrir no quadro. -->
        {#if (previa.status_ignorados ?? []).length}
          <div class="aviso">
            <h4>Situações sem coluna correspondente</h4>
            <p class="nota">
              Estes cards entram na primeira coluna do quadro. Para colocá-los
              em outra, volte e escolha a coluna de destino de cada situação.
            </p>
            <ul>
              {#each previa.status_ignorados as item (item.valor)}
                <li>{item.valor}: {item.linhas} card(s)</li>
              {/each}
            </ul>
          </div>
        {/if}

        <button
          class="botao botao-primario"
          type="button"
          disabled={!podeImportar || ocupado}
          onclick={importar}
        >
          Importar
        </button>
      </div>
    {/if}

    {#if sucesso}<p class="sucesso">{sucesso}</p>{/if}
  </div>
</section>

<style>
  .linha {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 18px;
    flex-wrap: wrap;
  }

  .linha input {
    color: var(--text-2);
    font: inherit;
    max-width: 100%;
  }

  .etapa {
    margin-top: 26px;
    padding-top: 22px;
    border-top: 1px solid var(--border);
  }

  .etapa h3 {
    margin: 0 0 6px;
    font-size: 14px;
    font-weight: 600;
  }

  .preset {
    margin: 10px 0;
    font-size: 13px;
    color: var(--green);
  }

  .mapa {
    display: grid;
    grid-template-columns: 180px 1fr;
    gap: 10px 20px;
    margin: 16px 0 20px;
    align-items: center;
  }

  .mapa dt {
    color: var(--text-2);
  }

  .mapa dd {
    margin: 0;
  }

  .mapa select {
    width: 100%;
    appearance: none;
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid var(--border-forte);
    border-radius: var(--raio-pequeno);
    padding: 8px 10px;
    font: inherit;
  }

  .mapa select:focus-visible {
    outline: 2px solid var(--brand-ink);
    outline-offset: 1px;
  }

  /* De/para entre a situação da planilha e a coluna do quadro. */
  .status {
    margin: 4px 0 20px;
    padding: 14px 16px;
    border: 1px solid var(--border);
    border-radius: var(--raio-pequeno);
    background: var(--surface-2);
  }

  .status h4 {
    margin: 0 0 6px;
    font-size: 13px;
    font-weight: 600;
    color: var(--text);
  }

  .status .mapa {
    margin-bottom: 0;
    grid-template-columns: minmax(140px, 240px) 1fr;
  }

  .status .mapa dt {
    color: var(--text);
  }

  .resumo {
    list-style: none;
    padding: 0;
    margin: 14px 0;
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }

  .resumo li {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: var(--raio-pequeno);
    padding: 10px 14px;
    font-variant-numeric: tabular-nums;
  }

  .resumo .num {
    font-size: 18px;
    font-weight: 600;
    margin-right: 6px;
  }

  .resumo li.ok .num {
    color: var(--green);
  }
  .resumo li.upd .num {
    color: var(--brand-ink);
  }
  .resumo li.dup .num {
    color: var(--amber);
  }
  .resumo li.rej .num {
    color: var(--red);
  }

  /* O h4 aqui avisa de problema, por isso o âmbar. */
  .aviso h4 {
    margin: 14px 0 6px;
    font-size: 13px;
    font-weight: 600;
    color: var(--amber);
  }

  .aviso ul {
    margin: 0;
    padding-left: 18px;
    color: var(--text-2);
    font-size: 13px;
  }
</style>
