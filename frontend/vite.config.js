import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

// O build sai em `frontend/dist`, que é o que o servidor local serve e o que
// o PyInstaller embute. `base: "/assets/"` com `assetsDir` vazio põe os
// arquivos na raiz de dist/ e faz o HTML apontar para /assets/<arquivo>, que
// é exatamente onde o FastAPI monta a pasta — nenhum rewrite no meio.
//
// Nada aqui busca nada na rede em tempo de execução: o bundle é local, a CSP
// do servidor é `self`, e é assim que o app continua abrindo sem internet.
export default defineConfig({
  plugins: [svelte()],
  base: "/assets/",
  // Sob o Vitest, o Svelte precisa resolver para a build de navegador: a que
  // o Vitest escolhe sozinho é a de servidor, que não monta componente nenhum
  // e falha com "lifecycle_function_unavailable".
  //
  // O espalhamento condicional é de propósito. Deixar `conditions: []` no
  // build normal SUBSTITUI as condições padrão do Vite, `browser` entre elas,
  // e o app sai empacotado com a build de servidor do Svelte: a janela abre
  // em branco, sem erro no empacotamento e sem teste nenhum falhando.
  ...(process.env.VITEST ? { resolve: { conditions: ["browser"] } } : {}),
  build: {
    outDir: "dist",
    assetsDir: "",
    emptyOutDir: true,
    // Sem sourcemap no pacote: o instalador é de duplo clique e o mapa só
    // engordaria o download sem servir a ninguém na máquina do usuário.
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/teste/preparo.js"],
    include: ["src/**/*.teste.js"],
    restoreMocks: true,
  },
});
