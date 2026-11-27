# FERRAMENTAS.md — o que usar para chegar ao nível das referências

Complementa `docs/DESIGN.md`, que diz **como** a interface deve parecer. Este
diz **com o quê** ela se constrói, e por que cada coisa entra ou fica de fora.

Medido em 26/11/2026 contra o servidor local de verdade, com a CSP ligada.
Onde o texto disser "verificado", foi rodado; onde não disser, não foi.

---

## 1. Com o que as referências foram feitas

As quatro peças de `docs/DESIGN.md` foram publicadas no X como **vídeo**.
Nenhuma delas é um site: são peças de design, não código entregue.

| Peça | Autor | Ferramenta declarada |
|---|---|---|
| admin dashboard | [@desdivj](https://x.com/desdivj/status/2120464164854608106) (Divan Raj) | não declarada |
| fluid tooltip animation | [@Anthony99_s](https://x.com/Anthony99_s/status/2114869597577023821) (Anthony Lorenzo) | não declarada |
| Folders UI | [@david_visuals_](https://x.com/david_visuals_/status/2110699870600515737) (David) | não declarada |
| Sticky-note app | [@rehanxahmed](https://x.com/rehanxahmed/status/2104103142766076328) (Rehan Ahmed) | não declarada na peça |

**Nenhum dos quatro disse a ferramenta.** Li os posts e os perfis. O único
sinal direto é o post fixado de Rehan Ahmed, que diz ter feito o site da
agência dele em **HTML, CSS e JavaScript puros, com IA** — o que combina com
peças em código, não em vídeo renderizado.

O resto seria chute. O que dá para dizer com honestidade é qual é o
ferramental desse tipo de peça hoje:

- **Figma** para a tela, com o **Figma Motion** (timeline e keyframes dentro
  do próprio Figma, em beta desde junho de 2026) para o movimento.
- **Jitter** — motion design no navegador, troca camadas com o Figma mantendo
  a animação.
- **Rive** — máquinas de estado interativas, o mais forte para
  micro-interação de verdade; exporta `.riv`.
- **After Effects** — peso pesado, exporta Lottie.

**Nada disso é ferramenta de front-end.** São ferramentas de desenhar. A
pergunta útil para nós é outra: *o que a nossa janela aguenta para chegar
naquele acabamento?* É o resto deste arquivo.

---

## 2. O que a janela aguenta — medido

O WebView2 instalado nesta máquina é **158.0.4370.45** (Chromium 158). As
capacidades abaixo foram testadas **na página do app, com a CSP real**
(`default-src 'self'; script-src 'self'; style-src 'self'; …`), a partir de um
Chromium 156:

| Recurso | Resultado |
|---|---|
| `document.startViewTransition` | disponível |
| `element.animate()` (WAAPI) | funciona sob a CSP |
| `el.style.setProperty(...)` | funciona sob a CSP |
| `el.setAttribute("style", …)` | **BLOQUEADO pela CSP** |
| Popover API | disponível |
| CSS anchor positioning (`anchor-name`) | disponível |
| `@starting-style` / `transition-behavior: allow-discrete` | disponível |
| `interpolate-size: allow-keywords` | disponível |

### O achado que mais importa

`style-src 'self'` **sem `unsafe-inline`** bloqueia aplicar um atributo
`style` montado em string. O erro no console é:

> Applying inline style violates the following Content Security Policy
> directive 'style-src 'self''. The action has been blocked.

O que **não** é bloqueado é o CSSOM: `el.style.setProperty("width", "...")`.
É exatamente o que o Svelte compila quando se escreve `style="width: {x}%"`
num componente — por isso as larguras das barras do Dashboard e a grade da
Agenda (`--colunas`) funcionam. Verificado na época com valores computados
reais: barras de `7px`, `73.8px` e `123px`, cada uma com a cor da sua
prioridade.

**Regra que nasce daí:** nunca escrever `setAttribute("style", …)` nem
`el.style.cssText = …` em código nosso, e **testar qualquer biblioteca de
animação contra a CSP antes de adotar** — a que mexer no estilo por string
morre em silêncio, sem quebrar teste nenhum. Já temos cicatriz desse tipo de
falha (a janela em branco da build de servidor do Svelte).

**Não verificado:** nada disso foi medido dentro da janela WebView2 em si,
só no mesmo servidor por um Chromium 156. O runtime do usuário final é
evergreen, mas pode estar atrás numa máquina corporativa — por isso tudo o
que a seção 3 recomenda vem com guarda (`@supports`, `if (api)`).

---

## 3. O que adotar

### Camada 0 — já está na janela, custa zero byte

É daqui que sai quase todo o acabamento das referências. **Esgotar esta
camada antes de instalar qualquer coisa.**

| Recurso | O que resolve aqui |
|---|---|
| **View Transitions API** | A troca tabela ↔ cartões do `admin dashboard`, e a troca de tela sem pisca. `document.startViewTransition(() => { … })` com guarda. |
| **`animate:flip`** (`svelte/animate`) | Card que muda de posição no quadro **desliza** em vez de pular. Já vem no Svelte. |
| **`crossfade`** (`svelte/transition`) | Card que vai de uma coluna para outra "voa" entre elas. |
| **Popover API + CSS anchor positioning** | A dica deslizante do `fluid tooltip`, sem biblioteca de posicionamento. |
| **`@starting-style` + `allow-discrete`** | Animar a entrada de algo que acabou de existir (barra de seleção, aviso) sem um só `setTimeout`. |
| **`interpolate-size: allow-keywords`** | Abrir e fechar para `height: auto` — o editor de coluna, o aviso da agenda. |
| **`color-mix()`** | Derivar hover e versão suave de um token sem inventar mais tokens. |
| **Scroll-driven animations** (`animation-timeline: view()`) | Revelar linha ao rolar, sem observer e sem JS. |
| **`:has()`, container queries, `text-wrap: balance`, `field-sizing: content`** | Layout e tipografia que se ajustam sozinhos. |

**Pegadinha:** os pseudo-elementos `::view-transition-*` vivem na raiz do
documento. O CSS com escopo do Svelte **não os alcança** — eles têm de ficar
em `frontend/src/estilo/base.css`, sob `:root`.

### Camada 1 — vale instalar, em ordem de retorno

1. **`svelte-check`** — *dev, zero runtime.* Acusa a11y, CSS morto, props
   erradas e `{#each}` sem chave no build. É o maior ganho por esforço da
   lista, e acha a classe de erro que hoje só aparece abrindo a tela.
2. **Playwright** — *dev, zero runtime.* O teste que falta: subir o `dist` e
   garantir que a tela **renderiza**, não só que o processo vive. Cobre
   exatamente o bug que já nos pegou duas vezes (servidor no ar, janela em
   branco). Não dirige o WebView2, mas pega 90% do risco.
3. **`prettier` + `prettier-plugin-svelte`** — formatação sem discussão.
4. **`motion`** (motion.dev) — *só se a camada 0 não bastar.* Usa WAAPI, que
   já verificamos passar na CSP; o `animate()` fica em torno de 3–4 kB. Traz
   spring e sequência encadeada, que o CSS não faz bem. Instalar **quando**
   aparecer a animação que o CSS não resolve, não antes.
5. **`@tanstack/svelte-virtual`** — *só quando a lista passar de ~500 linhas.*
   Hoje o limite é 200 cards por coluna, então ainda não é problema.

### Camada 2 — não adotar, e por quê

| Ferramenta | Por que não |
|---|---|
| **Tailwind** | Trocaria o CSS com escopo do Svelte por classes utilitárias. Os tokens já fazem esse trabalho; a migração custaria caro e não melhoraria uma tela sequer. |
| **Rive / Lottie-WASM** | Exigiria `wasm-unsafe-eval` na CSP. Afrouxar a segurança do app por enfeite é troca ruim. |
| **Lottie (JS puro)** | Passa na CSP, mas são 100–250 kB por animação, e a janela precisa abrir rápido. |
| **`@lucide/svelte`** | Tree-shakable e feito para Svelte 5, mas desenhar doze ícones à mão custa menos que uma dependência. Reavaliar se um dia forem sessenta. |
| **shadcn-svelte / bits-ui / Melt UI** | Hoje usamos `<dialog>`, `<select>` e `<input type="date">` nativos, que custam zero e já estão acessíveis. Reavaliar quando precisarmos de combobox ou date-picker de verdade. |
| **Storybook** | Peso alto para uma dúzia de componentes. |

---

## 4. Ordem sugerida

1. `svelte-check` no fluxo (acha o que já está errado hoje).
2. Teste de tela com Playwright (fecha o buraco do "abriu em branco").
3. View Transitions na troca de tela e no alternador tabela ↔ cartões.
4. Dica deslizante com Popover + anchor positioning.
5. `animate:flip` e `crossfade` no quadro.
6. `motion` só quando o CSS não der conta.

---

## Fontes

- [Motion — feature comparison](https://motion.dev/docs/feature-comparison) e
  [pacote `motion` no npm](https://npmjs.com/package/motion)
- [Svelte — view transitions](https://svelte.dev/blog/view-transitions) ·
  [MDN `Document.startViewTransition()`](https://developer.mozilla.org/en-US/docs/Web/API/Document/startViewTransition) ·
  [Chrome — same-document view transitions](https://developer.chrome.com/docs/web-platform/view-transitions/same-document)
- [Lucide para Svelte](https://lucide.dev/docs/lucide-svelte) ·
  [`@lucide/svelte` no npm](https://www.npmjs.com/package/%40lucide%2Fsvelte)
- [Figma lança o Motion, Code Layers e recursos de IA](https://alternativeto.net/news/2026/6/figma-launches-a-new-integrated-motion-design-tool-alongside-code-layers-and-new-ai-features/) ·
  [Jitter](https://jitter.video/product/) ·
  [Melhores ferramentas de motion design em 2026](https://lottiefiles.com/blog/design-guides-and-tips/best-motion-design-tools-ranked-by-use-case)
  (publicado por quem vende ferramenta concorrente — leia como opinião)
