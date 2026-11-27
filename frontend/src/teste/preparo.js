import "@testing-library/jest-dom/vitest";

// O api.js lê o token de um <meta> que o servidor injeta na página. No teste
// o meta não existe, então ele entra aqui — sem isto, qualquer componente que
// importe o api.js quebra na montagem.
const meta = document.createElement("meta");
meta.name = "aidm-token";
meta.content = "token-de-teste";
document.head.append(meta);

// O jsdom não tem ResizeObserver, que o Svelte usa em bind:clientWidth (o
// gráfico de fluxo mede a própria largura). No WebView2 ele existe; aqui, um
// substituto que não observa nada basta para o componente montar.
globalThis.ResizeObserver ??= class {
  constructor(avisar) {
    this.avisar = avisar;
  }
  // Avisa a medida uma vez, como o navegador faz ao começar a observar. A
  // largura em si vem do clientWidth, que no jsdom é 0 — o teste que precisa
  // de largura a declara.
  observe(elemento) {
    queueMicrotask(() => this.avisar([{ target: elemento }], this));
  }
  unobserve() {}
  disconnect() {}
};
