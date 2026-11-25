# Estado do projeto

Documento vivo. Diz onde o AI Demand Manager está hoje, o que falta e em que
ordem seguir. Atualize-o quando o estado mudar, em vez de acumular versões.

Última atualização: **25/11/2026**. Código em `origin/main` até `33f9bff`.
Suíte: **178 testes verdes** (`python -m pytest`, rodado em 25/11).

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
| Dashboard com dados reais | funcionando | verificado na tela |
| Analytics (lead time, taxa de conclusão) | funcionando | verificado na tela |
| Assistente Gemini (só consulta) | funciona com chave pessoal | testado ponta a ponta |
| Cópia de segurança automática + restaurar | **novo em 25/11** | verificado na tela |
| Lixeira: card excluído volta ou some de vez | **novo em 25/11** | verificado na tela |
| Instalador, torre e período do serviço | **novo em 25/11** | relatório real importado |
| Filtros do quadro (6 eixos, combinam) | **novo em 25/11** | verificado na tela |
| Agenda do instalador | **novo em 25/11** | verificado na tela |
| Instalador Windows sem admin | funcionando | instalado em PC corporativo limpo |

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
| B2 | **Reimportação que atualiza** | hoje reimportar o mesmo relatório pula o que já existe; o que mudou na planilha não chega ao card | 1–2 sessões |
| B3 | **Alertas e monitoramento** | o que você chamou de "agente": regras determinísticas (prazo vencido, parado há N dias) rodando sem IA nenhuma | 2 sessões |

**B2 tem uma decisão de produto antes do código:** se alguém editou o card à
mão e a planilha vem diferente, quem ganha? Sugestão: a planilha ganha nos
campos que ela controla (situação, prazo), e o que foi escrito no app (descrição,
responsável trocado à mão) fica. Decidir isso é seu, não meu.

### Pendência de produto aberta em 25/11

O preset do relatório **Status Obras** mapeia a categoria do card para a coluna
**"Estado"** da planilha, que nesse relatório é a **UF**: os cards importados
ficam com a categoria "PE" ou "PR". O dado que descreve o tipo de edificação
está na coluna **"Ambiente"** ("Edifícios Residenciais", "Edifícios
Comerciais"). Trocar o mapeamento é uma linha em `app/importacao/presets.py`,
mas é decisão do usuário — por isso ficou como está.

### Bloco C — arestas conhecidas

| # | Item | Hoje |
|---|---|---|
| C1 | Configurações só mostra, não muda nada | ligar/desligar IA, retenção de backup e pasta são só leitura |
| C2 | Busca não faz case-fold com acento | "LÂMPADA" não acha "lâmpada"; nº de obra e nome funcionam |
| C3 | Colunas do Kanban são fixas | as 5 padrão; renomear/criar só no banco |
| C4 | A suíte não cobre a janela | já houve processo vivo, servidor no ar e janela em branco |

### Bloco D — distribuição

| # | Item | Hoje |
|---|---|---|
| D1 | Sem atualização automática | nova versão = mandar o instalador de novo, na mão |
| D2 | Executável sem assinatura | SmartScreen avisa "fornecedor desconhecido"; assinar é pago |

### Fase 7 — autonomia com aprovação

É a fase que o projeto ainda não tem: o assistente **propor** uma ação
(`propor_acao`) e o usuário aprovar com um clique, com o backend executando e
validando. A arquitetura já foi desenhada para isso (o modelo só tem ferramenta
de leitura), mas depende da IA funcionar onde o app vai rodar — veja o bloqueio
abaixo.

---

## 4. Riscos e bloqueios

| O quê | Efeito | Dono | Próximo passo |
|---|---|---|---|
| **A API do Gemini não é alcançável no PC corporativo** | toda a parte de IA (6b, 7, assistente) fica inútil no ambiente alvo | você | rodar os 4 diagnósticos abaixo ou abrir chamado na TI |
| Cota do free tier (20 req/dia) | o assistente trava no meio de um dia de uso real | você | decidir entre billing, modelo local (Ollama) ou aceitar o limite |
| A janela WebView2 não é testada automaticamente | uma quebra só aparece abrindo o app | eu | C4: smoke test que abre a janela e tira um print |
| Instalador sem assinatura | cada colega vê o aviso do SmartScreen e pode desistir | você | decisão de produto: pagar a assinatura ou orientar o contorno |
| Demanda importada já concluída tem lead time 0 | o Analytics mistura conclusão real com conclusão importada | você | decidir se essas entram ou não na média |
| Dedup só por `external_id` | planilha sem Nº de obra duplica tudo numa reimportação | — | cai dentro do B2 |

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
| **M-B2** | reimportação que atualiza | reimportar o relatório muda o card existente em vez de pular, com a decisão de produto registrada |
| **M-C4** | smoke test da janela | um teste abre a janela, confirma que a tela carregou e falha se vier em branco |
| **M-piloto** | um colega usando de verdade | alguém que não é você importou um relatório, mexeu no quadro e disse o que atrapalhou |
| **M-7** | propor e aprovar | o assistente propõe uma alteração, o usuário clica, o backend executa e registra no histórico — bloqueado pela IA no ambiente corporativo |

**Caminho crítico:** M-B1 e M-B2 não dependem de nada externo e podem começar
amanhã. M-7 depende inteiramente do bloqueio de rede: enquanto não houver
resposta dos diagnósticos ou da TI, investir nele é apostar.

**Recomendação para amanhã:** começar por **B1 (exportar)**. É a menor peça com
valor sozinha, fecha o ciclo "entra planilha, sai planilha", e não depende de
decisão de produto nenhuma — ao contrário do B2.

---

## 6. Como retomar

```powershell
cd C:\Users\usuario\AI-Demand-Manager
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
