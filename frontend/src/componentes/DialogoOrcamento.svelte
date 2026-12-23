<script>
  import { api, postar, consulta } from "../lib/api.js";

  const MODELOS = [
    { id: "pequena", rotulo: "Empresa pequena" },
    { id: "tke_otis", rotulo: "TKE / OTIS" },
    { id: "atlas", rotulo: "ATLAS" },
  ];

  let dialogo = $state(null);
  let ticketId = $state(null);
  let dados = $state(null);
  let modelo = $state("");
  let telas = $state("");
  let horas = $state(3);
  let horario = $state("09:00");
  let para = $state("");
  let textoEditavel = $state("");
  let erro = $state("");
  let aviso = $state("");
  let carregando = $state(false);
  let editandoPerfil = $state(false);
  let salvandoPerfil = $state(false);
  let perfil = $state({
    autorizado_por: "",
    cargo: "Analista de Instalação",
    cpf: "",
    rg: "",
    data_nascimento: "",
    telefone: "",
    email: "",
  });

  export async function abrir(id) {
    ticketId = id;
    modelo = "";
    telas = "";
    horas = 3;
    horario = "09:00";
    para = "";
    erro = "";
    aviso = "";
    editandoPerfil = false;
    dialogo?.showModal();
    await carregar(true);
  }

  async function carregar(inicial = false) {
    if (!ticketId) return;
    carregando = true;
    erro = "";
    try {
      const q = consulta({
        modelo: inicial ? "" : modelo,
        telas: inicial ? "" : telas,
        horas,
        horario,
        para,
      });
      const res = await api(`/tickets/${ticketId}/orcamento${q}`);
      dados = res;
      if (inicial) {
        modelo = res.modelo;
        telas = res.telas != null ? String(res.telas) : "";
      }
      textoEditavel = res.texto;
      if (res.perfil) perfil = { ...perfil, ...res.perfil };
    } catch (falha) {
      erro = `Não foi possível montar o orçamento: ${falha.message}`;
    } finally {
      carregando = false;
    }
  }

  async function trocarModelo(novo) {
    modelo = novo;
    aviso = "";
    await carregar(false);
  }

  async function salvarPerfil(evento) {
    evento.preventDefault();
    salvandoPerfil = true;
    erro = "";
    try {
      await api("/orcamento/perfil", {
        method: "PUT",
        body: JSON.stringify(perfil),
      });
      editandoPerfil = false;
      aviso = "Dados de faturamento salvos localmente.";
      await carregar(false);
    } catch (falha) {
      erro = `Não foi possível salvar o perfil: ${falha.message}`;
    } finally {
      salvandoPerfil = false;
    }
  }

  async function copiarFormatado() {
    if (!dados) return false;
    try {
      if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
        const item = new ClipboardItem({
          "text/html": new Blob([dados.html], { type: "text/html" }),
          "text/plain": new Blob([textoEditavel], { type: "text/plain" }),
        });
        await navigator.clipboard.write([item]);
        aviso = "E-mail formatado copiado (com destaque em vermelho/amarelo e tabela). Cole no Gmail com Ctrl+V.";
        return true;
      }
      await navigator.clipboard.writeText(textoEditavel);
      aviso = "Texto copiado. Cole no Gmail com Ctrl+V.";
      return true;
    } catch {
      aviso = "Não foi possível copiar automaticamente — selecione o texto abaixo e use Ctrl+C.";
      return false;
    }
  }

  async function copiarEAbrirGmail() {
    if (!dados || !ticketId) return;
    await copiarFormatado();
    try {
      await postar(`/tickets/${ticketId}/orcamento/abrir-gmail`, {
        url: dados.gmail_url_vazio,
      });
    } catch (falha) {
      erro = `Não foi possível abrir o Gmail: ${falha.message}`;
    }
  }

  async function abrirGmailPreenchido() {
    if (!dados || !ticketId) return;
    erro = "";
    try {
      const params = new URLSearchParams({
        view: "cm",
        fs: "1",
        su: dados.assunto,
        cc: dados.cc,
        body: textoEditavel,
      });
      if (para.trim()) params.set("to", para.trim());
      await postar(`/tickets/${ticketId}/orcamento/abrir-gmail`, {
        url: `https://mail.google.com/mail/?${params.toString()}`,
      });
      aviso = "Rascunho aberto no Gmail para revisão antes do envio.";
    } catch (falha) {
      erro = `Não foi possível abrir o Gmail: ${falha.message}`;
    }
  }

  async function copiarTexto() {
    try {
      await navigator.clipboard.writeText(textoEditavel);
      aviso = "Texto copiado.";
    } catch {
      aviso = "Selecione o texto e use Ctrl+C.";
    }
  }
</script>

<dialog class="dialogo dialogo-orcamento" bind:this={dialogo}>
  <div class="topo">
    <div>
      <h3>Enviar orçamento</h3>
      {#if dados}
        <p class="sub">
          {dados.empresa || "Empresa não informada"}
          {#if dados.estado} · Praça {dados.estado}{/if}
          {#if dados.cnpj} · CNPJ {dados.cnpj}{/if}
        </p>
      {/if}
    </div>
    <button
      class="botao botao-discreto botao-mini"
      type="button"
      aria-label="Fechar"
      onclick={() => dialogo?.close()}
    >
      ✕
    </button>
  </div>

  {#if erro}<p class="erro">{erro}</p>{/if}

  {#if dados?.alertas?.length}
    <ul class="alertas-orc">
      {#each dados.alertas as item (item)}
        <li>{item}</li>
      {/each}
    </ul>
  {/if}

  <div class="modelos" role="group" aria-label="Modelo de e-mail">
    {#each MODELOS as m (m.id)}
      <button
        type="button"
        class="pilula-modelo"
        class:ativa={modelo === m.id}
        onclick={() => trocarModelo(m.id)}
      >
        {m.rotulo}
      </button>
    {/each}
    <span class="espaco"></span>
    <button
      type="button"
      class="botao botao-discreto botao-mini"
      onclick={() => (editandoPerfil = !editandoPerfil)}
    >
      {editandoPerfil ? "Fechar perfil" : "Meus dados de faturamento"}
    </button>
  </div>

  {#if editandoPerfil}
    <form class="perfil-form" onsubmit={salvarPerfil}>
      <div class="grade-perfil">
        <label>
          Autorizado por
          <input class="campo" type="text" bind:value={perfil.autorizado_por} />
        </label>
        <label>
          Cargo
          <input class="campo" type="text" bind:value={perfil.cargo} />
        </label>
        <label>
          CPF
          <input class="campo" type="text" bind:value={perfil.cpf} />
        </label>
        <label>
          RG
          <input class="campo" type="text" bind:value={perfil.rg} />
        </label>
        <label>
          Data de nascimento
          <input class="campo" type="text" placeholder="dd/mm/aaaa" bind:value={perfil.data_nascimento} />
        </label>
        <label>
          Telefone
          <input class="campo" type="text" bind:value={perfil.telefone} />
        </label>
        <label class="largo">
          Seu e-mail (entra em cópia)
          <input class="campo" type="email" bind:value={perfil.email} />
        </label>
      </div>
      <div class="perfil-acoes">
        <span class="nota">Salvo só neste computador (nunca vai para o GitHub).</span>
        <button class="botao botao-primario botao-mini" type="submit" disabled={salvandoPerfil}>
          Salvar dados
        </button>
      </div>
    </form>
  {/if}

  <div class="controles-rapidos">
    <label class="campo-para">
      Para (e-mail da empresa)
      <input
        class="campo"
        type="email"
        placeholder="orcamento@empresa.com.br (opcional)"
        bind:value={para}
      />
    </label>
    <label class="campo-num">
      Telas / Elev.
      <input
        class="campo"
        type="number"
        min="1"
        max="99"
        bind:value={telas}
        onchange={() => carregar(false)}
      />
    </label>
    {#if modelo === "pequena"}
      <label class="campo-num">
        Horas
        <input
          class="campo"
          type="number"
          min="1"
          max="24"
          bind:value={horas}
          onchange={() => carregar(false)}
        />
      </label>
      <label class="campo-num">
        A partir de
        <input
          class="campo"
          type="text"
          bind:value={horario}
          onchange={() => carregar(false)}
        />
      </label>
    {/if}
  </div>

  {#if dados}
    <div class="meta-email">
      <div><strong>Assunto:</strong> {dados.assunto}</div>
      <div><strong>Cópias (Cc):</strong> {dados.cc}</div>
    </div>

    <textarea
      class="campo corpo-email"
      rows="13"
      aria-label="Texto do e-mail de orçamento"
      bind:value={textoEditavel}
    ></textarea>
  {:else if carregando}
    <p class="nota">Montando orçamento…</p>
  {/if}

  {#if aviso}<p class="aviso-ok">{aviso}</p>{/if}

  <div class="rodape-orc">
    <button class="botao botao-discreto" type="button" onclick={copiarTexto} disabled={!dados}>
      Copiar texto
    </button>
    <span class="espaco"></span>
    <button class="botao" type="button" onclick={abrirGmailPreenchido} disabled={!dados}>
      Abrir Gmail preenchido
    </button>
    <button class="botao botao-primario" type="button" onclick={copiarEAbrirGmail} disabled={!dados}>
      Copiar formatado + Abrir Gmail
    </button>
  </div>
</dialog>

<style>
  .dialogo-orcamento {
    width: min(720px, 94vw);
    max-height: 90vh;
    overflow: auto;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .dialogo-orcamento:not([open]) {
    display: none;
  }

  .topo {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .topo h3 {
    margin: 0;
    font-size: var(--t-lg);
    font-weight: 600;
  }

  .sub {
    margin: 3px 0 0;
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .alertas-orc {
    margin: 0;
    padding: 8px 12px 8px 26px;
    border-radius: var(--raio-pequeno);
    border: 1px solid color-mix(in srgb, var(--amber) 45%, transparent);
    background: color-mix(in srgb, var(--amber) 12%, transparent);
    color: var(--amber);
    font-size: var(--t-xs);
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .modelos {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }

  .pilula-modelo {
    height: 30px;
    padding: 0 12px;
    border-radius: var(--pill);
    border: 1px solid var(--border-forte);
    background: var(--surface-2);
    color: var(--text-2);
    font-family: var(--fonte);
    font-size: var(--t-xs);
    font-weight: 500;
    cursor: pointer;
  }

  .pilula-modelo.ativa {
    background: var(--brand);
    border-color: var(--brand);
    color: var(--brand-contrast);
    font-weight: 600;
  }

  .perfil-form {
    padding: 12px;
    border: 1px solid var(--border-forte);
    border-radius: var(--raio);
    background: var(--surface-2);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .grade-perfil {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px 12px;
  }

  .grade-perfil label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: var(--t-xs);
    color: var(--text-2);
  }

  .grade-perfil .largo {
    grid-column: 1 / -1;
  }

  .perfil-acoes {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .controles-rapidos {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }

  .controles-rapidos label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: var(--t-xs);
    color: var(--text-2);
  }

  .campo-para {
    flex: 1;
    min-width: 200px;
  }

  .campo-num {
    width: 96px;
  }

  .meta-email {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 8px 12px;
    border-radius: var(--raio-pequeno);
    border: 1px solid var(--border);
    background: var(--surface-2);
    font-size: var(--t-xs);
    color: var(--text-2);
  }

  .corpo-email {
    height: auto;
    min-height: 240px;
    padding: 10px 12px;
    font-family: var(--mono);
    font-size: 12px;
    line-height: 1.55;
    resize: vertical;
  }

  .aviso-ok {
    margin: 0;
    font-size: var(--t-xs);
    color: var(--green);
  }

  .nota {
    margin: 0;
    font-size: var(--t-xs);
    color: var(--text-3);
  }

  .rodape-orc {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .espaco {
    flex: 1;
  }
</style>
