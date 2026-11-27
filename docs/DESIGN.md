# DESIGN.md — direção visual do AI Demand Manager

Este arquivo tem duas partes:

1. **As referências** — o que foi observado em cada uma, quadro a quadro, e o
   que cada uma ensina para este projeto.
2. **O prompt** — o bloco de instruções que se cola numa conversa antes de
   pedir qualquer mudança de interface. É ele que mantém as telas parecidas
   umas com as outras sem que ninguém precise lembrar de tudo isto.

Se o código divergir deste texto, o código vale — corrija o texto no mesmo
commit. Os tokens de verdade moram em `frontend/src/estilo/base.css`.

---

## Parte 1 — As referências

Quatro peças, de inspora.design, escolhidas em 26/11/2026. Cada uma resolve
um problema diferente; nenhuma é para ser copiada inteira.

### 1. admin dashboard — Diwan Raj (affectUI)

> `inspora.design/posts/admin-dashboard` · Preto, cinza, azul, rosa, roxo ·
> Minimal, Interactive, Grid-Based

Painel escuro de gestão de usuários. **É a referência mestra deste projeto**:
mesma densidade, mesma natureza de dado (muitos registros, poucas ações).

O que tem:

- **Casca.** Lateral escura fixa (~200 px), conteúdo rolando ao lado, janela
  com cantos arredondados. A lateral e o conteúdo são tons de preto
  diferentes — a separação é de luz, não de borda grossa.
- **Lateral.** No topo, um cartão de contexto (avatar quadrado + nome do
  espaço + linha menor embaixo). Logo abaixo, busca. Depois os itens, em
  **grupos com rótulo minúsculo em caixa alta** (`WORKSPACE`, `FINANCE`,
  `PEOPLE`), ícone de traço fino à esquerda e, em alguns, **um número à
  direita**. O item ativo é uma faixa arredondada mais clara com texto branco.
  No rodapé, `Settings` e um cartão de uso de disco com barra de progresso.
- **Cabeçalho de conteúdo.** Migalha de pão (`Workspace / Users`), título
  grande e apertado (~30 px) e **uma linha de metadados abaixo**, separada por
  pontos: `2.847 clientes · 416 empresas · 4 planos · sincronizado há 2 min`.
  Essa linha é o que dá contexto sem ocupar um cartão.
- **Barra de filtros.** Grupo segmentado em pílula (`All plans | Active |
  Trials`), campo de busca com ícone, botão `Filter` com ícone, e **a ação
  principal encostada na direita**, numa pílula de cor cheia (`+ Invite user`).
- **Fileira de indicadores.** Três cartões de larguras diferentes, não quatro
  iguais:
  - um **largo, de cor pastel cheia** (lavanda), com rótulo pequeno no topo,
    número gigante (`2.184`), variação embaixo (`+8,2% vs out · 77% de 2.847`)
    e um aglomerado de avatares sobrepostos com uma ficha `+2,1 mil`;
  - um de **bolhas proporcionais** — três círculos pastel de tamanhos
    diferentes, encostados, com os valores dentro (`1.412 Free`, `482 Team`,
    `147 Enterprise`) e a legenda em texto miúdo embaixo;
  - um **escuro, estreito**, empilhando dois indicadores pequenos
    (`Novos no mês 186`, `Convites pendentes 23`).
- **Alternador de visão.** Um controle segmentado com ícone (`Tabela |
  Cartões`) muda a mesma lista entre tabela densa e grade de cartões. É a
  mesma informação em duas densidades, não duas telas.
- **Tabela.** Cabeçalho em caixa alta miúda. Linha com: avatar + nome + e-mail
  em duas linhas, **pílula de plano** (cinza para os comuns, violeta para o
  diferente), empresa, **ponto colorido + palavra** para situação, uma
  **mini-barra de uso** com o número ao lado, e a última atividade. Caixa de
  seleção aparece à esquerda; a linha marcada ganha fundo mais claro.

**O que este projeto tira daqui:** a linha de metadados sob o título, a barra
de filtros com a ação principal à direita, indicadores de larguras diferentes,
ponto colorido + palavra para situação, mini-barra dentro da linha da tabela,
e o alternador tabela/cartões.

### 2. fluid tooltip animation — Anthony Lorenzo

> `inspora.design/posts/fluid-tooltip-animation` · Azul, preto, branco, cinza ·
> Minimal, Micro-Interaction

Trilha de ícones sobre azul-ardósia. Uma única **bolha preta de dica desliza**
de um ícone para o outro conforme o cursor passa — ela não aparece e some em
cada item, ela **se move**, esticando no caminho.

Detalhes que importam:

- A bolha é preta sólida, cantos totalmente arredondados, texto branco e,
  **depois do texto, o atalho de teclado num cinza mais fraco** (`Tarefas ⌘2`).
  Rótulo e atalho na mesma pílula, com o atalho claramente secundário.
- O ícone sob o cursor ganha um **quadrado arredondado de realce suave**, do
  tamanho do alvo de clique — o realce é do alvo, a bolha é do nome.
- Item sem atalho (o avatar, no fim da trilha) mostra só o nome.

**O que este projeto tira daqui:** a dica que desliza em vez de piscar, o
atalho dentro da mesma pílula, e o realce quadrado no alvo. Os atalhos aqui
são `Ctrl`, não `⌘` — isto é um app Windows.

### 3. Folders UI — David

> `inspora.design/posts/folders-ui` · Cinza, preto, azul, branco, amarelo,
> roxo · Minimal, Modern, 3D, Glassmorphic

Base de conhecimento escura. O que vale aqui é a **lateral com árvore**, não
as pastas em 3D.

- Cabeçalho da lateral: quadrado com as iniciais (`AC`), nome do espaço,
  `3 membros` embaixo, uma seta de trocar à direita. Tudo dentro de um cartão.
- Busca com a **dica do atalho dentro do campo**, encostada à direita (`⌘K`).
- Seção com rótulo em caixa alta e **um `+` na mesma linha** — criar está onde
  a lista está, não num botão distante.
- **Árvore de verdade:** triângulo de abrir/fechar, recuo por nível, guia
  vertical ligando os filhos, ícone de pasta colorido por grupo, e **a
  contagem de itens alinhada à direita em cada linha**.
- Conteúdo: migalha de pão, título de seção (`Pastas`), uma fileira de cartões
  grandes, e abaixo `Arquivos` numa tabela com ícone por tipo de arquivo e a
  coluna `Adicionado por` com avatar + nome.

**O que este projeto tira daqui:** a árvore com contagem à direita, o `+` ao
lado do rótulo da seção, o atalho dentro do campo de busca, e a sequência
migalha → título de seção → conteúdo.

**O que não entra:** as pastas em 3D e o vidro fosco. São ilustrações, pedem
arquivos de imagem, pesam na janela e não dizem nada sobre uma obra.

### 4. Sticky-note app — Rehan Ahmed (affectUI)

> `inspora.design/posts/sticky-note-app` · Amarelo, verde, rosa, roxo, branco,
> preto · Clean, Modern, Paper, Hand-Drawn

Agenda de celular, clara, com recados em papel. Oposto deste projeto em tom —
e por isso útil: ensina **como um compromisso vira um objeto**.

- **Pilha de cartões**: o da frente inteiro, os de trás aparecendo pela borda
  de baixo, levemente girados e em cores diferentes. A pilha diz "tem mais"
  sem precisar de texto.
- O cartão da frente carrega, em quatro cantos: **categoria** em caixa alta
  miúda (`PESSOAL`, `ESCOLA`), **contagem regressiva** à direita (`em 6h 24m`),
  o conteúdo no meio com **a hora sublinhada**, e no rodapé a **ação com seta**
  (`Entrar em 6h 24m ↗`) sobre o link em fonte monoespaçada e miúda.
- **Paginação em cima**: `2/7` com dois botões circulares de anterior e
  próximo, ao lado da contagem (`7 reuniões Hoje`).
- Abaixo da pilha, **pílulas de categoria** (`Todos | Trabalho | Escola |
  Pessoal`) e, embaixo, a lista de verdade: **ficha de horário colorida à
  esquerda** (`11:00` sobre pêssego, `14:00` sobre menta), título, linha de
  metadados com pontos, seta à direita.
- Título de dia separando os blocos (`Segunda 28 set`).

**O que este projeto tira daqui:** a ficha de horário colorida à esquerda da
linha, a contagem regressiva como informação de primeira classe, a paginação
circular, e o cartão que mostra categoria + tempo + ação sem virar formulário.

**O que não entra:** a fonte manuscrita (exigiria embutir um arquivo de fonte
e brigaria com a leitura de uma tela densa) e o tom claro de papel.

---

## Parte 2 — O prompt

Cole o bloco abaixo antes de pedir qualquer tela ou ajuste de interface.

> **Direção revista em 26/11/2026.** A primeira versão deste prompt seguia as
> peças da Parte 1 ao pé da letra — cor por categoria, traço colorido no
> topo de cada cartão, raio grande — e o resultado ficou com cara de
> template. A direção agora é a das ferramentas de trabalho sérias: **Linear,
> Vercel, Cursor e OpenAI**. As peças da Parte 1 continuam valendo pelos
> padrões de interação (dica com atalho, árvore com contagem, linha de
> metadados, ficha de horário), não pela paleta.

---

### PROMPT — Interface do AI Demand Manager

**Papel.** Você desenha e implementa a interface de um aplicativo de desktop
Windows de gestão de demandas de campo (obras de elevador): quadro Kanban,
agenda semanal, importação de planilhas, indicadores e um assistente de IA.
Quem usa passa o dia inteiro nele, numa tela só, com centenas de registros.
Densidade e legibilidade vencem efeito visual, sempre.

**Referência.** Linear (quadro, lateral, ícones de status e prioridade),
Vercel (indicadores, gráficos, cartões), Cursor (casca escura com painel
recuado) e ChatGPT (assistente). O que eles têm em comum é o que este app
tem de ter: **quase monocromático, linha fina em vez de caixa, raio pequeno,
nenhum brilho, tipografia trabalhada, e a cor aparecendo só onde significa
alguma coisa.** Se a tela parece um template, é porque tem cor, sombra ou
moldura sobrando.

#### Restrições que não se quebram

1. **Nada de rede.** CSP é `self`. Nenhum CDN, nenhuma fonte baixada da
   internet, nenhum pacote de ícones remoto. A fonte (Inter) vem embutida do
   pacote `@fontsource-variable/inter`, copiada para `dist/` pelo Vite.
   Ícone é SVG inline em `componentes/Icone.svelte`.
2. **Nada de dado falso.** Nenhum avatar de pessoa inventada, nenhum número de
   exemplo. Tela sem dado diz que está vazia e de onde o dado viria. Botão ou
   atalho sem ação não entra — a dica `Ctrl K` existe porque o atalho existe.
3. **Toda cor é token.** Nenhum componente escreve cor fixa. Os tokens vivem
   em `frontend/src/estilo/base.css`; o estilo de uma tela vive no `<style>`
   do componente dela.
4. **Nada de estilo em string.** A CSP bloqueia `setAttribute("style", …)` e
   `cssText`. O `style="..."` de um componente Svelte passa, porque vira
   CSSOM. Ver `docs/FERRAMENTAS.md`.
5. **Windows.** Atalho é `Ctrl`, nunca `⌘`. Data é `dd/mm/aaaa`. Português do
   Brasil.
6. **A interface é compilada.** Depois de mexer: `npm test`, `npm run build` e
   abrir `python -m app.main` para conferir na tela.

#### Fundamentos

**Casca.** A lateral fica no fundo da janela (`--bg`); o conteúdo é um painel
recuado (`--surface`), com 8 px de margem, borda fina e raio de 12 px. É o
que faz o app parecer ferramenta, não página.

**Superfícies:**

| Token | Valor | Onde |
|---|---|---|
| `--bg` | `#08090a` | fundo da janela, lateral |
| `--surface` | `#0f1012` | painel de conteúdo |
| `--surface-2` | `#151619` | card, cartão, diálogo |
| `--surface-3` | `#1c1d21` | botão, balão, elemento sobre o card |
| `--hover` / `--ativo` | branco 4% / 7% | hover e item ativo de lista |
| `--border` / `--border-forte` | branco 7% / 12% | divisória / contorno de controle |

Separe com luz antes de separar com borda. Coluna do quadro é uma **raia**
(fundo um tom acima, sem borda); a borda fica para o card.

**Texto:** `--text #eeeef0`, `--text-2 #9b9ca4`, `--text-3 #6b6d75`. Três
níveis, nunca um quarto.

**Tipografia:** Inter Variable, com eixo de tamanho óptico. Base de **13 px**
(densidade de ferramenta), `letter-spacing: -0.005em`; título com `-0.015em`
a `-0.03em`. Escala: `11 · 12 · 13 · 15 · 18 · 28`. Peso **500** para rótulo e
item de lista, **600** para título e número — 700 quase nunca. Número sempre
com `tabular-nums`. **Nada de caixa alta espaçada**: rótulo de grupo é frase
normal, cinza, 12 px.

**Cor — quatro papéis, e só eles:**

- `--brand #ff3b00`: o símbolo, o foco, a seleção e **a ação principal**.
  Um botão laranja por tela, chapado, sem sombra colorida.
- `--green` / `--amber` / `--red`: estado — concluído, em andamento ou
  atenção, falhou.
- `--p-critica`..`--p-baixa`: prioridade. Nos cards ela é **ícone**, não
  etiqueta; só a crítica tem cor.
- `--grafico`: a barra de gráfico é neutra. Ganha cor só quando a série
  significa algo (prioridade).

Não há paleta de categorias. Coluna não ganha cor por posição, cartão não
ganha traço colorido. Se uma cor não responde "o que isto significa?", ela
sai.

**Forma:** `--raio-pequeno 6px` (botão, campo, item), `--raio 8px` (card),
`--raio-g 12px` (painel, raia, diálogo), `--pill` só para etiqueta e
compositor. Controles têm **30 px** de altura.

**Elevação:** sombra só no que flutua — diálogo (`--sombra-3`), barra de
seleção e compositor (`--sombra-2`). Card em repouso tem só `--sombra-1`.

#### Catálogo de componentes

**Lateral.** Marca (quadrado laranja de 20 px + nome) · busca com ícone e a
tecla `Ctrl K` dentro do campo · grupos com rótulo em frase normal · item de
30 px, 13 px, peso 500, ícone de 16 px em `--text-3` · item ativo com
`--ativo` e texto e ícone brancos, **sem faixa colorida** · rodapé com o
cadeado de "dados só nesta máquina" e a versão.

**Cabeçalho.** 48 px, uma trilha: `Eletromidia / [ícone] Seção`. Nada de
título grande nem subtítulo — o item aceso na lateral já diz onde se está. À
direita, o estado da conexão com um ponto.

**Barra de visão.** Fileira rente, sem moldura: busca, filtros, e a ação
principal encostada à direita. `select` com no máximo ~180 px.

**Indicadores.** Faixa única com contorno, células divididas por linha fina
(o desenho da Vercel). Rótulo em cima (13 px, `--text-2`), número embaixo
(28 px, peso 600). Número que pede ação ganha a cor do estado; o resto é
branco.

**Card do quadro** (anatomia do Linear). Identificador miúdo no alto
(`Nº 21033`, e a UF à direita) · título 13 px peso 500 · fileira de
metadados começando pelo **ícone de prioridade** (barras de sinal; quadrado
laranja com "!" na crítica), período, prazo e **etiquetas com contorno** ·
responsável em `--text-3` por último. Hover acende borda e fundo; não pula.

**Coluna.** Raia sem borda. Cabeçalho de 40 px com o **ícone de status**
(`IconeStatus`): círculo tracejado na primeira, pizza âmbar enchendo nas do
meio, check verde cheio na última — que é a que conclui, pela mesma regra do
backend. Contagem em `--text-3`. O `⋯` só acende com a raia em uso.

**Gráfico.** Trilho de 6 px em `--grafico-trilho`, barra em `--grafico`,
número à direita em branco.

**Diálogo.** `--surface-2`, raio 12, sem borda colorida, fundo escurecido
atrás. Rodapé com linha fina e os botões à direita. Entra subindo 4 px em
160 ms.

**Consultor.** Duas partes com o mesmo cabeçalho (título, de onde vem o
dado, ação à direita): o panorama local em cima — alertas, quatro
indicadores com a cobertura da agenda em destaque invertido, e a linha de
hoje — e a conversa embaixo. Com a IA desligada, a conversa vira um aviso
curto com cadeado; o panorama não muda. Uma rolagem só: o panorama sobe e
o compositor fica preso ao pé. A conversa segue o desenho do ChatGPT.

**Conversa do Consultor** (desenho do ChatGPT). Coluna central de 760 px, sem moldura
em volta da conversa. Pergunta do usuário num balão `--surface-3` à direita;
resposta em texto corrido com a marca pequena ao lado. Compositor
arredondado com botão circular claro e seta, apagado enquanto o campo está
vazio. Sugestões em etiquetas com contorno.

**Estado vazio.** Centralizado, título de 15 px, uma frase dizendo **de onde
o dado viria**. Nunca um vão preto.

#### Caderno, temas e acessibilidade (27/11/2026)

- **O app é um caderno de fichário**:
  - a **lateral é a capa**, com costura tracejada por dentro da borda;
  - a **folha** tem furos e aros metálicos alinhados desde o topo, **margem
    dupla** vermelha de cima a baixo e **pauta** (azul-clara no tema claro,
    discreta no escuro) que rola junto com o conteúdo;
  - atrás dela, **folhas empilhadas** aparecem pela borda e pelo canto de
    baixo, que é **dobrado** (recorte por máscara, não triângulo pintado);
  - o cabeçalho tem o campo **Data** com a data de hoje sublinhada;
  - cada tela entra virando a folha.
  Os cartões são opacos por cima da pauta: o caderno é a moldura, nunca
  disputa leitura com o dado.
- **Dois temas**: escuro (padrão) e claro, que é papel — fundo creme, folhas
  brancas. Cor nova sempre como token nos dois blocos de `base.css`
  (`:root` e `:root[data-tema="claro"]`); `rgba(255,255,255,…)` solto em
  componente vira mancha branca no tema claro.
- **Contraste medido**: os três níveis de texto passam 4,5:1 (WCAG AA) sobre
  painel, cartão e campo nos dois temas.
- **Central de Acessibilidade** (ícone no cabeçalho): tema, brilho (80–115%),
  opacidade dos painéis (60–100%) e fonte em quatro níveis. A fonte é `zoom`
  no `.app` e no `.dialogo` — escala tudo junto, sem sobrepor nem cortar.
  Diálogo fica na camada de cima e não herda o zoom: precisa do próprio.
- **Elemento absoluto dentro de área com rolagem** (o `.sr-only`, por exemplo)
  precisa de um ancestral posicionado dentro dela, senão escapa da rolagem e
  empurra a tela inteira de lado.

#### Movimento

- 100–180 ms, `ease` ou `cubic-bezier(.2,.8,.2,1)`. Nada passa de 240 ms.
- Anime só `transform`, `opacity`, `background-color`, `border-color` e
  `box-shadow`.
- Hover troca luz, não posição. Nada de escala, rotação ou card que sobe.
- `prefers-reduced-motion: reduce` desliga tudo (já está em `base.css`).

#### Anti-objetivos

- Brilho, gradiente decorativo, sombra colorida e vidro fosco **dentro das
  telas**. As duas exceções são de propósito e moram só na casca: o fundo da
  janela (a atmosfera da foto da Eletromidia — brilho âmbar, marrom e
  azul-petróleo desfocados, com grão) e o painel de conteúdo, que é vidro
  sobre esse fundo, com a opacidade escolhida na Central de Acessibilidade.
- Cor por posição ou por enfeite: arco-íris de colunas, traço colorido em
  cartão, etiqueta de prioridade cheia.
- Caixa alta espaçada como rótulo.
- Raio acima de 12 px fora de etiqueta e compositor.
- Moldura em volta de tudo: toolbar dentro de caixa, conversa dentro de
  caixa, raia com borda.
- Subtítulo explicando a tela que o próprio conteúdo já explica.
- Ilustração, avatar de pessoa, fonte baixada da rede.
- Inventar indicador que o banco não calcula.

#### Antes de dizer que está pronto

- [ ] A tela passa no teste do "quantas cores tem?": marca, estado,
      prioridade — e nada mais.
- [ ] A hierarquia continua de pé em escala de cinza.
- [ ] Toda tela sem dado tem estado vazio honesto.
- [ ] Nenhum `select` ou campo estica a barra para fora da tela.
- [ ] Foco visível com teclado em tudo que clica.
- [ ] `npm test` e `npm run build` passaram; a janela foi aberta e conferida.
- [ ] Relate o que **não** foi verificado.

### FIM DO PROMPT

---

## Parte 3 — O que não dá para copiar, e o que entra no lugar

| Na referência | Por que não entra | O que entra |
|---|---|---|
| Avatares de pessoas | Não temos foto de ninguém; inventar é dado falso | Só o nome, em `--text-3` |
| Pastas e objetos em 3D | Pedem arquivos de imagem e pesam na janela | Ícone de traço |
| Fonte manuscrita | Cansa em tela densa | Inter embutida, com peso e espaçamento trabalhados |
| Cartões pastel e traço colorido | Viram arco-íris e cara de template | Superfície escura, linha fina, cor só com significado |
| Atalhos `⌘` | É um app Windows | `Ctrl` |
| Vidro fosco em todo cartão | Custa composição no WebView2 e tira a leitura do dado | Vidro só no painel de fora; cartões sempre mais opacos que ele |
| Tom claro de papel | A identidade do produto é escura | Escuro, com a cor aparecendo em áreas pequenas |
