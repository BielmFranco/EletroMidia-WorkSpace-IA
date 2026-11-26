import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

// Sem preprocessador de estilo nem de script: o CSS é CSS e o JS é JS. O
// `vitePreprocess` fica só para o Vite resolver os imports dentro do <style>.
export default {
  preprocess: vitePreprocess(),
};
