# Estado do projeto

Documento vivo. Diz onde o AI Demand Manager está hoje, o que falta e em que
ordem seguir. Atualize-o quando o estado mudar, em vez de acumular versões.

Última atualização: **18/12/2026**. Código em `origin/main` até `adcf02a`.
Suíte: **514 testes backend verdes** (`python -m pytest`) e **82 testes frontend verdes** (`npm test`).

---

## 1. Para que serve

Transformar as planilhas de demanda que já existem na operação em um quadro
Kanban com indicadores reais, rodando **no computador do usuário**, sem servidor
e sem mandar dado para fora. O assistente de IA é um acréscimo que nasce
desligado — o produto tem que servir mesmo com ele desligado para sempre.

Três regras que decidem quase toda discussão de escopo:

1. Dado nenhum sai da máquina enquanto o usuário não ligar a IA.
2. O modelo nunca executa; ele consulta e propõe, o usuário clica e o backend
   valida.
3. Nada de número de exemplo. Tela sem dado diz que está vazia.

---

## 2. O que já está de pé

| Área | Situação | Como sei |
|---|---|---|
| Janela desktop + API local com token | funcionando | app abre; testes de servidor |
| Banco SQLite + migrações automáticas | funcionando | migração roda na abertura |
| Importar .xlsx/.csv com mapeamento e prévia | funcionando | 5.780 cards importados de verdade |
| Importar já na coluna certa | **novo em 25/11** | verificado na tela, base temporária |
| Kanban: ler, arrastar, criar, editar, excluir | funcionando | verificado na tela |
| Busca e filtro por prioridade | funcionando | verificado nos 5.780 |
| Panorama com dados reais (hoje no Consultor) | funcionando | verificado na tela |
| Analytics (lead time, taxa de conclusão) | funcionando | verificado na tela |
| Consultor Gemini (só consulta) | funciona com chave pessoal | testado ponta a ponta |
| Consultor: agenda por dia/período, lista de coluna, mover card com aprovação | **novo em 29/11** | testes + modelo local numa cópia dos dados reais; janela instalada não conferida |
| Nome de instalador padronizado pelo cadastro ("GLEIDSON", "JF" → Gleidson, JF Serviços) | **novo em 29/11** | testes; agenda junta grafias antigas sem reescrever o banco |
| Cópia de segurança automática + restaurar | **novo em 25/11** | verificado na tela |
| Lixeira: card excluído volta ou some de vez | **novo em 25/11** | verificado na tela |
| Instalador, torre e período do serviço | **novo em 25/11** | relatório real importado |
| Filtros do quadro (6 eixos, combinam) | **novo em 25/11** | verificado na tela |
| Agenda da semana (instalador e empresa) | **novo em 26/11** | verificado na tela |
| Data lida do título da obra | **novo em 26/11** | verificado na tela |
| Agenda em texto, pronta para enviar | **novo em 26/11** | verificado na tela |
| Colunas do quadro editáveis | **novo em 26/11** | verificado na tela |
| Interface em Svelte 5 + Vite | **novo em 26/11** | 8 telas conferidas na tela |
| Interface no padrão Linear/Vercel (Inter embutida, ícones de status e prioridade) | **novo em 26/11** | telas conferidas no navegador; janela reaberta |
| Coluna "Instalação marcada" e card com data de instalação indo para ela | **novo em 26/11** | testes + migração aplicada no banco real; diálogo conferido na tela |
| Cadastro de instaladores (Configurações), seleção no card, linha por instalador na agenda, aviso "Ver na agenda" ao salvar | **novo em 27/11** | testes + migração no banco real; telas conferidas |
| Trava: programa mais velho que o banco (ou banco ilegível) não abre | **novo em 27/11** | testes; aceita o banco real sem alterá-lo |
| Quadro rola sozinho ao arrastar o card até a borda (horizontal e dentro da coluna) | **novo em 27/11** | testes da velocidade + arrasto simulado no navegador |
| "+ Adicionar instalador" no card (cadastra e grava de uma vez) | **novo em 27/11** | testes + fluxo completo conferido numa pasta isolada |
| Agenda: linha "Disponíveis" por dia e dias disponíveis por instalador | **novo em 27/11** | testes + conferido na tela |
| Dashboard e Assistente viram uma aba só, **Consultor**: panorama local (alertas, 4 indicadores, o dia de hoje) em cima e o chat Gemini embaixo; o panorama funciona com a IA desligada. Gráfico de fluxo, rosca e `/painel/fluxo` saíram | **novo em 27/11** | testes + conferido na tela nos dois temas |
| O Gemini ganhou duas consultas só de leitura (panorama e agenda da semana) e a busca passou a ver instalador e data de instalação | **novo em 27/11** | testes |
| Faixa de alertas no Kanban, com "Ver no Consultor" | **novo em 27/11** | conferido na tela |
| Consultor com **modelo local** (llama.cpp + Qwen3.5-2B, nada sai da máquina), ao lado do Gemini; trava que recusa pedido de alteração antes do modelo | **novo em 29/11** | testes + bancada de 20 perguntas (19/20) + pergunta real pela tela |
| Mover os cards selecionados para uma coluna | **novo em 27/11** | testes + conferido na tela |
| Analytics removido (a regra de data de conclusão continua testada) | **27/11** | suíte completa |
| Tema claro, fundo da marca, folha de caderno, Central de Acessibilidade | **novo em 27/11** | testes + varredura de 7 telas × 2 temas com fonte 125% |
| Seleção de cards por bolinha | **novo em 26/11** | verificado na tela |
| Estado (UF) como campo e filtro | **novo em 25/11** | relatório real importado |
| Busca que ignora acento e caixa | **novo em 25/11** | verificado na tela |
| Reimportação que atualiza o card | **novo em 25/11** | relatório real reimportado |
| Lead time pelas datas reais do serviço | **novo em 25/11** | verificado na tela |
| Instalador Windows sem admin | funcionando | instalado em PC corporativo limpo |
| Edição de início e término de obras prolongadas no card | **entregue** | testes + validado na tela |
| Filtro global por Praça/Estado (`PE`, `RS`, `PR` e `Todas`) em todo o sistema | **entregue** | testes (`test_pracas.py`, `pracas.teste.js`) + validado no app |
| Aba Diário com 4 pastas digitais em Glassmorphism, visão dedicada estilo bloco de notas e leitura cruzada por IA no Painel Geral | **entregue** | testes (`test_diario.py`, `Diario.teste.js`) + QA visual + `llama-server` real |
| Campo `Endereço` na obra (migração `a9e4c1b72d08`, preset de importação, card e novo modelo editável da Agenda semanal) | **entregue** | testes (`test_agenda_semana.py`) + migração validada |

### O que entrou hoje (Pacote A)

- `c52edd5` — **backup**. O banco é copiado ao abrir o app (no máximo 1 a cada
  12h, guardando as 10 mais recentes), pela API `sqlite3.backup`, porque o banco
  roda em WAL e copiar o arquivo direto pode gravar estado inconsistente. A
  cópia acontece **antes** da migração, de propósito. Em Configurações dá para
  copiar na hora e **restaurar em dois cliques**; antes de sobrescrever, o estado
  atual também vira cópia, então restaurar errado tem volta.
- `b3bf23a` — **coluna na importação**. A situação da planilha ("Em obra",
  "Finalizada") passa a definir a coluna do quadro, com um de/para montado na
  tela a partir dos valores reais do arquivo. Situação desconhecida não derruba
  a linha: o card entra na primeira coluna e a prévia avisa quantos e quais.
- `33f9bff` — README: a tabela de fases marcava como "a fazer" coisa entregue
  havia dias.
- **Lixeira**. Excluir um card nunca apagou a linha — era soft delete desde a
  Fase 2 —, mas não havia como ver nem desfazer. Agora há tela própria, com
  restaurar (o card volta ao fim da coluna de onde saiu) e apagar de vez, o
  único lugar do sistema que remove a linha do banco.

---

## 3. O que falta

Ordenado por quanto protege ou destrava, não por dificuldade.

### Bloco B — o que a operação vai pedir primeiro

| # | Item | Por que importa | Tamanho |
|---|---|---|---|
| B1 | **Exportar** o quadro (CSV/xlsx) | hoje o dado entra e não sai; quem precisa mandar status para fora fica preso | 1 sessão |
| B3 | **Alertas e monitoramento** | o que você chamou de "agente": regras determinísticas (prazo vencido, parado há N dias) rodando sem IA nenhuma | 2 sessões |

### Como a reimportação se comporta

Reimportar o relatório **atualiza** o card que já existe, em vez de pular a
linha. A regra é: **a planilha manda nos campos que ela traz**. O que foi
escrito só no app, numa coluna que o usuário não mapeou, fica intocado.

A consequência menos óbvia: se alguém arrastou um card de coluna e a planilha
continua dizendo outra coisa, a reimportação **devolve o card para a coluna da
planilha**. A prévia diz quantos cards mudam de coluna antes do clique.

### Bloco C — arestas conhecidas

| # | Item | Hoje |
|---|---|---|
| C1 | Configurações só mostra, não muda nada | ligar/desligar IA, retenção de backup e pasta são só leitura |
| C4 | A suíte não cobre a janela | já houve processo vivo, servidor no ar e janela em branco |

### Bloco D — distribuição

| # | Item | Hoje |
|---|---|---|
| D1 | Sem atualização automática | nova versão = mandar o instalador de novo, na mão |
| D2 | Executável sem assinatura | SmartScreen avisa "fornecedor desconhecido"; assinar é pago |

### Fase 7 — autonomia com aprovação

Começou em 29/11 com a primeira ação: **mover card**. O Consultor prepara a
proposta, a tela mostra Aprovar/Cancelar e só o clique executa, validado no
backend (`proposta_service`). Criar, editar e apagar continuam fora. Com o
motor local, não depende mais da API do Gemini no PC corporativo.

---

## 4. Riscos e bloqueios

| O quê | Efeito | Dono | Próximo passo |
|---|---|---|---|
| **A API do Gemini não é alcançável no PC corporativo** | toda a parte de IA (6b, 7, assistente) fica inútil no ambiente alvo | você | rodar os 4 diagnósticos abaixo ou abrir chamado na TI |
| Cota do free tier (20 req/dia) | o assistente trava no meio de um dia de uso real | você | decidir entre billing, modelo local (Ollama) ou aceitar o limite |
| A janela WebView2 não é testada automaticamente | uma quebra só aparece abrindo o app | eu | C4: smoke test que abre a janela e tira um print |
| Instalador sem assinatura | cada colega vê o aviso do SmartScreen e pode desistir | você | decisão de produto: pagar a assinatura ou orientar o contorno |
| Dedup só por `external_id` | planilha sem Nº de obra duplica a cada reimportação | você | exigir a coluna de Nº no relatório |
**Os 4 diagnósticos do PC corporativo** (rodar lá, no PowerShell, e me mandar a
saída):

```powershell
Test-NetConnection generativelanguage.googleapis.com -Port 443
```

```powershell
netsh winhttp show proxy
```

```powershell
Get-Command gemini -ErrorAction SilentlyContinue
```

```powershell
Get-Command ollama -ErrorAction SilentlyContinue
```

O primeiro diz se a porta abre; o segundo, se há proxy obrigatório; os dois
últimos, se a empresa já disponibilizou alguma ferramenta de IA local ou CLI que
dê para usar em vez da API.

---

## 5. Marcos sugeridos

Cada marco só é "pronto" quando o critério ao lado for verdade — não quando o
código existir.

| Marco | Entrega | Pronto quando |
|---|---|---|
| **M-A** (feito) | backup + restaurar + coluna na importação | suíte verde e fluxo clicado na tela ✔ |
| **M-B1** | exportar o quadro | um arquivo exportado abre no Excel com os mesmos cards do quadro |
| **M-B2** (feito) | reimportação que atualiza | reimportar muda o card existente ✔ |
| **M-C4** | smoke test da janela | um teste abre a janela, confirma que a tela carregou e falha se vier em branco |
| **M-piloto** | um colega usando de verdade | alguém que não é você importou um relatório, mexeu no quadro e disse o que atrapalhou |
| **M-7** | propor e aprovar | o assistente propõe uma alteração, o usuário clica, o backend executa e registra no histórico — bloqueado pela IA no ambiente corporativo |

**Caminho crítico:** M-B1 não depende de nada externo e pode começar a
qualquer momento. M-7 depende inteiramente do bloqueio de rede: enquanto não houver
resposta dos diagnósticos ou da TI, investir nele é apostar.

**Recomendação:** **B1 (exportar)**. É a menor peça com valor sozinha e fecha o
ciclo "entra planilha, sai planilha".

---

## 6. Como retomar

```powershell
cd C:\Users\bia_m\AI-Demand-Manager
```

```powershell
.\.venv\Scripts\python.exe -m pytest
```

```powershell
.\.venv\Scripts\python.exe -m app.main
```

O terceiro abre a janela de verdade, com os dados reais em
`%LOCALAPPDATA%\AI-Demand-Manager`. Para mexer na interface sem o WebView2 no
meio, use `python -m app.main --servidor`, que imprime a URL com o token.

**O instalador que está no PC corporativo é anterior ao Pacote A** — não tem
backup nem a coluna na importação. Precisa de um build novo para testar lá.

---

## 7. O que ainda não foi verificado

Registro honesto, para não confundir "escrito" com "funcionando":

- O Pacote A inteiro foi verificado no **navegador**, não na **janela WebView2**.
  O HTML, o CSS e o JS são os mesmos, mas o motor não.
- Backup e restauração nunca rodaram contra o banco real de 5.780 cards — só
  contra bases temporárias.
- Da validação em máquina limpa, falta confirmar que os dados sobrevivem a
  fechar e reabrir, e o ciclo desinstalar/reinstalar.
