import "@testing-library/jest-dom/vitest";

// O api.js lê o token de um <meta> que o servidor injeta na página. No teste
// o meta não existe, então ele entra aqui — sem isto, qualquer componente que
// importe o api.js quebra na montagem.
const meta = document.createElement("meta");
meta.name = "aidm-token";
meta.content = "token-de-teste";
document.head.append(meta);
