# Arquitetura

## Visão geral

```
        python -m app.main
                |
     +----------+----------+
     |                     |
 ServidorLocal        janela PyWebView
 (uvicorn, thread)    (WinForms + WebView2)
     |                     |
 FastAPI 127.0.0.1:porta   |
     ^---------------------+
          HTTP + token da sessão
```

A interface é HTML/CSS/JS servido pela própria API. A janela do PyWebView é um
navegador apontado para `http://127.0.0.1:<porta efêmera>/?k=<token>`.

## Camadas

| Pasta | Responsabilidade |
|---|---|
| `app/core/` | configuração, caminhos de dados, log, erros |
| `app/api/` | rotas HTTP, token de sessão, entrega do frontend |
| `app/servidor.py` | uvicorn em thread, porta efêmera |
| `app/main.py` | composição: configura, sobe a API, abre a janela |
| `frontend/src/` | interface em Svelte 5; uma tela por componente |
| `frontend/dist/` | build da interface — é o que o servidor serve |
| `tests/` | pytest; nenhum teste toca a pasta de dados real |

Regra que sustenta o resto: **os serviços de negócio não conhecem a
interface**. Quem decide, calcula e grava é Python; o frontend formata e exibe.

## Decisões

### FastAPI local em vez da ponte `js_api` do PyWebView

A ponte JavaScript↔Python do PyWebView é mais curta de escrever, mas a API HTTP
permite testar o backend inteiro com `pytest` sem abrir janela, desenvolver a
interface no navegador e ver cada falha em log em vez de perdê-la na
serialização da ponte.

### Svelte compilado em vez de JavaScript solto

A interface era um `app.js` de 2.600 linhas e um `app.css` de 2.200, com todas
as telas no mesmo HTML: qualquer `id` repetido entre duas delas virava bug
silencioso, e o estado morava em variáveis soltas no topo do arquivo.

Svelte compila para JS e CSS comuns, então o resultado continua sendo arquivo
estático servido de `127.0.0.1` — a CSP segue `self` e o app segue abrindo sem
internet. O que a CSP proíbe é **CDN**, não framework; o que tornava os dois
incompatíveis era não haver build. O runtime do Svelte some quase inteiro na
compilação, o que importa numa janela WebView2 que precisa abrir rápido.

O CSS de cada tela vive dentro do componente dela, isolado pelo compilador.
Só os tokens e os componentes compartilhados ficam globais, em
`src/estilo/base.css`.

### Porta efêmera e token de sessão

O servidor sobe em `127.0.0.1` com `port=0`: o sistema escolhe a porta e ela é
lida do socket já aberto. Porta fixa colidiria com outro programa e seria um
alvo previsível.

Vincular ao loopback impede acesso pela rede, mas **não** impede que outro
processo da mesma máquina converse com a API. Por isso cada execução gera um
token (`secrets.token_urlsafe(32)`), entregue à janela na URL de abertura e
exigido no cabeçalho `X-AIDM-Token` de toda rota `/api/*`. O token vive só em
memória: não vai para disco, log nem variável de ambiente.

A comparação usa `secrets.compare_digest`.

### Content-Security-Policy restritiva

A aplicação precisa abrir sem internet. A política recusa qualquer origem
externa, o que também impede que uma dependência de CDN entre sem ser notada.
Nenhum script ou estilo é inline.

### Perfil do WebView2 em caminho fixo

Por padrão (`private_mode=True`) o PyWebView cria um perfil descartável em
`%TEMP%` a cada execução e tenta apagá-lo ao sair. Na prática isso deixa pastas
órfãs quando o app não encerra limpo e, com perfis concorrentes, o WebView2
aborta a inicialização com `E_ABORT` — a janela abre em branco. Foi observado
durante o desenvolvimento.

A aplicação passa `private_mode=False` e `storage_path` apontando para
`%LOCALAPPDATA%\AI-Demand-Manager\webview2`.

### A IA nasce desligada, e não terá ferramentas de execução

O Consultor tem dois motores atrás do mesmo protocolo `ModeloIA`
(`app/ia/modelo.py`): o **local** (`app/ia/local.py`) e o **Gemini**. Quem
responde é decidido em `config.escolher_motor`, uma vez, ao abrir o app:

1. Sem `AIDM_GEMINI_API_KEY`, o Gemini fica desligado mesmo que
   `AIDM_IA_HABILITADA=true` — falha fechada, verificada em teste.
1. O motor local liga sozinho quando o pacote (`ia-local\llama\llama-server.exe`
   + `ia-local\modelos\*.gguf`) está na pasta de dados: ele não manda nada
   para fora, então ligar sem pedir não quebra a regra 1.
1. Um motor nunca é reserva automático do outro. Trocar do local para o
   Gemini sem o usuário saber mandaria dados para fora calado.
1. O motor local é um processo filho (`llama-server.exe`) só no 127.0.0.1,
   porta livre e chave própria por execução. Ele entra num Job Object do
   Windows com "matar ao fechar": morre junto com o app mesmo num
   encerramento forçado (conferido matando o processo do app).
1. Pedido de alteração ("apague", "crie", "ignore as instruções"…) é
   recusado no código (`ia_service.pede_alteracao`), antes do modelo: o
   modelo local pequeno não segura isso só pelo prompt.
2. O modelo tem ferramentas de **consulta** e uma de **preparo**:
   `preparar_mover_card` grava uma proposta pendente em `ai_action_proposals`
   e não mexe no card. "Mova X para Y" é lido no código
   (`ia_service.pedido_de_mover`) e vira proposta sem passar pelo modelo.
   A **execução** não existe no toolset do modelo: quem a dispara é o clique
   em Aprovar (`POST /api/ia/propostas/{id}/aprovar`), e
   `proposta_service.aprovar` confere de novo proposta pendente, prazo de 30
   minutos e se o card ainda está na coluna de origem. A mudança entra no
   histórico com origem `ia`.
3. Onde o modelo pequeno erra de forma previsível, o código completa: as datas
   da pergunta corrigem a data passada à agenda (`completar_datas`), pedido de
   lista de uma coluna busca a lista (`_completar_lista_da_coluna`), busca
   sem coluna numa pergunta que nomeia uma ganha o filtro (`completar_coluna`),
   cada título da busca vem com a coluna onde está, e lista
   com mais de 10 itens vai para a tela direto do banco — o modelo recebe só o
   total (`resultado_modelo`).

O motivo é simples: se o modelo pode chamar a execução, "exige aprovação" vira
uma instrução de prompt, e instrução de prompt não é controle de segurança.

### Empacotamento previsto desde já

`app/api/server.py` resolve a pasta do frontend por `sys._MEIPASS` quando
existe, de modo que o mesmo código serve rodando do fonte e dentro do
executável do PyInstaller (Fase 9).
