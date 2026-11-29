# Desenvolvimento

## Ambiente

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -c constraints.txt
```

`constraints.txt` guarda as versões exatas testadas. Ao mudar dependência:
deixe o `pytest` verde e regenere com
`pip freeze --exclude-editable > constraints.txt`.

Python **3.12**. No 3.14 algumas dependências ainda não têm wheel pronta.

## Comandos

```powershell
python -m app.main              # janela desktop
python -m app.main --servidor   # só a API, imprime a URL com o token
python -m pytest                # suíte do backend
```

A interface é compilada. Dentro de `frontend/`:

```powershell
npm install                     # uma vez
npm run build                   # gera frontend/dist, que o servidor serve
npm test                        # suíte da interface (Vitest)
```

O servidor entrega `frontend/dist`, não o fonte: **mexeu na interface, rode
`npm run build`**, senão a tela continua a antiga. `python build.py` confere
isso antes de empacotar e para com a instrução na tela se o build estiver
atrasado.

`frontend/dist` vai versionado de propósito, para empacotar não exigir Node.

## Convenções

- Código, nomes, comentários e documentação em **português**.
- Comentário explica o **porquê** (regra, armadilha), não o que a linha faz.
- `from __future__ import annotations`, type hints, `dataclass(frozen=True)`.
- Erros previstos herdam de `AIDMError`; nada de `except` mudo.
- Nenhuma cor fixa em componente: tudo é token em
  `frontend/src/estilo/base.css`. O estilo de uma tela mora no `<style>`
  do componente dela, onde o Svelte o isola.
- Preferências visuais (tema, brilho, opacidade, fonte) ficam no
  `localStorage`, em `lib/preferencias.svelte.js`: são conveniência de quem
  está na frente da tela, não dado do sistema, e nunca vão para o banco.
- Antes de mexer em tela, leia `docs/DESIGN.md`: as referências visuais, o
  catálogo de componentes e o prompt que se cola na conversa.
  `docs/FERRAMENTAS.md` diz o que a janela aguenta e o que vale instalar.
- **Nunca `setAttribute("style", …)` nem `el.style.cssText = …`.** A CSP é
  `style-src 'self'` sem `unsafe-inline`: o estilo montado em string é
  bloqueado e some sem quebrar teste nenhum. O CSSOM
  (`el.style.setProperty(...)`) passa — e é o que o Svelte compila a partir
  de `style="width: {x}%"` num componente, então essa forma é segura.
  Biblioteca de animação só entra depois de testada contra a CSP.
- A cor tem quatro papéis e só eles: `--brand` é a marca, o foco e a ação
  principal; `--green`, `--amber` e `--red` dizem estado; `--p-*` dizem
  prioridade; `--grafico` é a barra neutra. Não há paleta de categorias —
  cor que não responde "o que isto significa?" sai.
- A fonte é a Inter, embutida de `@fontsource-variable/inter` (OFL-1.1) por
  `src/estilo/fonte.css`. Só os recortes `latin` e `latin-ext` entram no
  `dist/`; a licença vai junto em `public/LICENSE-Inter.txt`.
- Nada de CDN. A CSP recusa origem externa, então uma dependência remota
  simplesmente não carrega.
- Nenhum dado de exemplo na aplicação final. Tela sem dados diz que está vazia.

## Testes

Todo teste roda com `AIDM_DATA_DIR` apontando para um diretório temporário
(fixture `ambiente_limpo`). Nenhum teste encosta em
`%LOCALAPPDATA%\AI-Demand-Manager`.

**Programa mais velho que o banco não abre.** Em 27/11/2026 o app instalado,
de dois dias antes, abriu o banco de uma versão mais nova, leu-o como vazio e
gravou o quadro padrão por cima de páginas do banco real. Só não houve perda
porque a gravação ficou no WAL. Desde então `migracao.verificar_compatibilidade`
roda no `main` antes de qualquer gravação — inclusive o backup de rotina — e
recusa abrir quando o banco está numa revisão que o programa não conhece ou
quando o arquivo tem conteúdo e nenhuma tabela de versão. Ela lê em modo
imutável. Consequência prática: **depois de mudar o banco, gere um instalador
novo** — o antigo, instalado na máquina, passa a recusar abrir (com uma
caixa de mensagem explicando), o que é melhor do que estragar os dados.

**Migração se testa com banco cheio.** A fixture migra um banco vazio, e foi
assim que uma migração passou na suíte toda e quebrou na primeira abertura do
banco real: ela usava `batch_alter_table`, que recria a tabela, e a chave
estrangeira dos cards barrou o `DROP TABLE`. Banco vazio não tem card
apontando para nada. Toda migração nova ganha um caso em
`tests/test_migracao_com_dados.py`: leva o banco à revisão anterior, põe card
dentro e só então migra. Para acrescentar coluna no SQLite, `op.add_column`
direto — sem batch.

`tests/test_servidor.py` sobe o uvicorn de verdade e faz uma requisição real —
é o que garante que a porta efêmera e o encerramento funcionam.

A interface tem suíte própria (`npm test`, arquivos `*.teste.js`). Ela cobre
o que erra em silêncio: o índice de destino do arrasto, o escape do markdown
do assistente e a data que não pode andar um dia por causa de fuso. O que
nenhuma das duas cobre é a janela WebView2 em si — já houve processo vivo,
servidor no ar e janela em branco.

## Verificar a janela

Os testes cobrem a API, não o WebView2. Para conferir que a janela abre **e**
que a interface carrega dentro dela, rode `python -m app.main` e veja. O que
falhou silenciosamente uma vez foi exatamente isto: processo vivo, servidor no
ar e janela em branco.

Se a janela abrir vazia, procure no log por `E_ABORT` e confira se há
`msedgewebview2.exe` órfão com `Temp\tmp` na linha de comando.

## Consultor com modelo local

O pacote local não entra no git nem no instalador (são gigabytes). Ele mora na
pasta de dados, em `ia-local\`:

```
ia-local\llama\llama-server.exe   + as DLLs do zip "win-cpu-x64" do llama.cpp
ia-local\modelos\Qwen3.5-2B-Q4_K_M.gguf
```

Com o pacote lá, o app abre com o Consultor no modo local. Para desenvolver
sem copiar nada, aponte `AIDM_IA_LOCAL_DIR` para a pasta do pacote.

**Por que o 2B.** Bancada de 20 perguntas reais, no laço do próprio
Consultor, num PC de mesa (29/11/2026):

| Modelo | Acerto da ferramenta | Mediana | Pior caso | Memória do servidor |
|---|---|---|---|---|
| Qwen3.5-2B (Q4_K_M) | 19/20 | 10 s | 37 s | 2,2 GB |
| Qwen3.5-4B (Q4_K_M) | 19/20 | 33 s | 88 s | 3,7 GB |

O 4B não acertou mais e foi três vezes mais lento; num PC de 8 GB ele
disputa memória com o resto do dia. A pergunta que os dois erram ("qual
empresa tem mais obras?") vai à agenda da semana em vez do total.

O que a bancada mudou no código: o panorama passou a mandar `frases` prontas
(o 2B confundia "total" com "em aberto" lendo só as chaves), a busca passou a
devolver `total_encontradas` (a contagem saía igual ao tamanho da página) e o
pedido de alteração é recusado antes do modelo.

## Pendências conhecidas

- `StarletteDeprecationWarning: Using httpx with starlette.testclient is
  deprecated; install httpx2 instead` — apenas aviso nos testes. Migrar quando
  o `httpx2` estiver estável.
- O console do Windows mostra acentos errados no stdout. O `app.log` é UTF-8 e
  está correto; é ele que vale para investigar.
- `docs/DATABASE.md`, `docs/IMPORTS.md` e `docs/AI_AGENT.md` serão escritos nas
  fases 2, 3 e 6, quando houver o que descrever.
