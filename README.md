# Eletromidia WorkSpace — AI Demand Manager

[![CI](https://github.com/BielmFranco/EletroMidia-WorkSpace-IA/actions/workflows/ci.yml/badge.svg)](https://github.com/BielmFranco/EletroMidia-WorkSpace-IA/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![Svelte](https://img.shields.io/badge/Svelte-5-FF3E00?logo=svelte&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL%20Local--First-003B57?logo=sqlite&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6)

Aplicação desktop *local-first* para Windows (**Eletromidia Workspace**) que transforma relatórios operacionais em planilhas (`.xlsx` e `.csv`) em gestão visual completa: quadro Kanban, agenda semanal de campo por instalador, filtro global por praça (`PE`, `RS`, `PR` e `Todas`), Diário operacional com leitura cruzada por IA e Consultor determinístico + assistido — tudo com privacidade falha-fechada e aprovação humana obrigatória para alterações.

Todos os dados permanecem na máquina do usuário. A aplicação opera 100% offline por padrão, sem telemetria, sem servidor externo e sem dependências de CDN.

---

## Princípios de engenharia

1. **Privacidade falha-fechada:** nenhum dado sai do computador a menos que o usuário habilite explicitamente o motor Gemini com chave válida. O motor local (`llama.cpp`) roda apenas em `127.0.0.1` e nunca faz *fallback* silencioso para a nuvem.
2. **A IA propõe, o humano aprova:** o modelo possui apenas ferramentas de leitura e de preparo de proposta (`preparar_*`). A escrita no banco só ocorre após clique explícito em **Aprovar**, revalidada pelo backend com prazo de expiração e verificação de estado. No **Diário**, a IA atua exclusivamente em modo leitura cruzada (sugestão).
3. **Zero dados fictícios:** todo indicador, alerta, prévia documental e listagem vem de consultas reais ao SQLite. Telas sem registros informam claramente o estado vazio.
4. **Isolamento de dados do usuário:** banco, backups, logs, perfil WebView2 e modelos locais vivem em `%LOCALAPPDATA%\AI-Demand-Manager`, separados dos binários da aplicação para permitir atualizações e reinstalações sem risco aos dados.

---

## Funcionalidades principais

- **Filtro global por Praça / Estado (`PE`, `RS`, `PR` e `Todas`):** seletor persistente na barra superior que isola Kanban, Agenda, Consultor, Diário, Importações e Lixeira por estado sem misturar operações entre praças.
- **Quadro Kanban completo:** colunas criáveis, renomeáveis e reordenáveis; *drag-and-drop* com rolagem automática; coluna de *Instalação marcada* acionada automaticamente ao definir data de serviço; edição de obras de um ou vários dias (início e término); campo de **Endereço**; busca tolerante a acentos e caixa; filtros combinados em 6 eixos e ações em lote (mover e excluir).
- **Importação e reimportação transacional:** leitura de `.xlsx` e `.csv`, reconhecimento automático de layout por *presets* (`Status Obras` mapeando `Ponto`, `Nº Obra`, `Estado`, `Endereço`, `Manutenção dos Elevadores`, `Instalador`, datas e `Status`), mapeamento *de/para* de colunas, prévia sem escrita no banco e deduplicação/atualização incremental por `external_id` + `state`, preservando campos editados apenas no app.
- **Agenda semanal de campo:** grade semanal agrupada por instalador ou empresa, ocupação diária para serviços de múltiplos dias, linha de instaladores disponíveis por dia, cadastro com padronização automática de grafias e exportação da programação em texto editável pronto para envio (`Nome da Obra`, `Endereço`, `Data de Início`, `Previsão de Término`, `Empresa de Elevador`).
- **Diário operacional:** quatro pastas digitais em Glassmorphism (`Painel Geral`, `Anotações do dia`, `Pauta de reunião` e `Importante / Lembretes`) com prévias reais dos registros, visão dedicada estilo bloco de notas com busca em tempo real e **Painel Geral** integrando resumo ao vivo de Kanban + Agenda com leitura cruzada pela IA local (`Qwen3.5-2B`) ou Gemini.
- **Consultor (Panorama + IA):**
  - *Panorama determinístico:* alertas operacionais, obras críticas sem instalador, cobertura da agenda e resumo do dia — funciona mesmo com a IA desligada.
  - *Chat assistido:* consultas em português sobre demandas, colunas e agenda e proposta de movimentação de cards com aprovação na interface.
- **Proteção e recuperação de dados:** Lixeira (*soft delete* com restauração ou exclusão definitiva), backup automático rotativo via `sqlite3.backup` antes de migrações, restauração pela interface e trava de compatibilidade que impede versões antigas do executável de abrirem um banco mais recente.
- **Acessibilidade e personalização visual:** temas escuro e claro, controle de escala tipográfica, brilho e opacidade na Central de Acessibilidade e respeito a `prefers-reduced-motion`.

---

## Stack técnica

| Camada | Tecnologias |
|---|---|
| **Janela desktop** | `PyWebView 6` sobre Microsoft Edge WebView2 Runtime |
| **API local** | `Python 3.11 / 3.12`, `FastAPI`, `Uvicorn` (`127.0.0.1`, porta efêmera + token `X-AIDM-Token`) |
| **Persistência** | `SQLite` (modo WAL), `SQLAlchemy 2`, `Alembic` (migrações automáticas na abertura) |
| **Planilhas** | `openpyxl` (`.xlsx`) e `csv` da biblioteca padrão (sem `pandas`/`numpy` para manter o instalador leve) |
| **Frontend** | `Svelte 5`, `Vite 7`, CSS escopado por tokens e fonte `Inter Variable` embutida offline (CSP `self`) |
| **Inteligência Artificial** | Motor local `llama.cpp` (`Qwen3.5-2B-Q4_K_M.gguf`) ou `google-genai` (API Gemini) |
| **Qualidade e Build** | `pytest` (514 testes), `Vitest` + Testing Library (82 testes), GitHub Actions CI, `PyInstaller` e `Inno Setup` |

---

## Estado das entregas

| Fase | Escopo | Situação |
|---|---|---|
| 1 | Fundação: janela desktop, API local autenticada por sessão, log rotativo, configuração | **Concluída** |
| 2 | Persistência: SQLite em WAL, modelos, migrações Alembic e camada de serviços | **Concluída** |
| 3 | Importação e reimportação de planilhas com *presets*, endereço, mapeamento e prévia | **Concluída** |
| 4 | Kanban com *drag-and-drop*, filtros, praças (`PE`/`RS`/`PR`), seleção em lote, Agenda semanal e Lixeira | **Concluída** |
| 5 | Panorama operacional com indicadores e alertas reais integrado ao Consultor | **Concluída** |
| 6 | Consultor de IA e Diário operacional com leitura cruzada (motor local `llama.cpp` offline e Gemini) | **Concluída** |
| 7 | Autonomia híbrida: propostas de ação com aprovação explícita | **Em andamento** (mover card entregue) |
| 8 | Suíte de testes automatizados, CI, backup/restauração, CSP estrita e travas de banco | **Concluída** |
| 9 | Empacotamento Windows (`PyInstaller`) e instalador sem privilégio de administrador (`Inno Setup`) | **Concluída** |

---

## Estrutura do repositório

```text
├── .github/workflows/  # Pipeline CI (pytest no Windows + Vitest/Vite build)
├── app/
│   ├── api/            # Rotas FastAPI, CSP, autenticação por token e entrega do frontend
│   ├── core/           # Configuração (.env), diretórios de dados, logging e exceções
│   ├── database/       # Modelos SQLAlchemy, sessão SQLite e migrações Alembic
│   ├── ia/             # Protocolo ModeloIA, cliente Gemini, servidor local llama.cpp e ferramentas
│   ├── importacao/     # Leitores (.xlsx/.csv), normalização e presets de relatórios
│   ├── schemas/        # Contratos e validações Pydantic
│   ├── services/       # Regras de negócio (tickets, kanban, agenda, diário, importação, painel, backup, IA)
│   ├── main.py         # Ponto de entrada: migra banco, sobe servidor local e abre WebView2
│   └── servidor.py     # Servidor Uvicorn em thread com porta efêmera
├── frontend/
│   ├── src/            # Código-fonte Svelte 5 (telas, componentes, diário, estado e tokens CSS)
│   └── dist/           # Build estático versionado entregue pela API e pelo PyInstaller
├── tests/              # Suíte pytest (isolada em diretórios temporários)
├── docs/               # Arquitetura, banco, design system, desenvolvimento e estado do projeto
├── build.py            # Empacotamento do executável Windows via PyInstaller
├── build_installer.py  # Geração do instalador Setup.exe via Inno Setup
└── installer.iss       # Script de instalação por usuário (sem exigir administrador)
```

---

## Requisitos

- **Sistema operacional:** Windows 10 ou Windows 11
- **Python:** 3.11 ou 3.12 (recomendado 3.12 para empacotamento)
- **Microsoft Edge WebView2 Runtime:** nativo no Windows 11 e na maioria das instalações atualizadas do Windows 10
- **Node.js 20+ e npm:** necessários apenas ao modificar o código-fonte em `frontend/src/` (`frontend/dist/` já vai compilado no repositório)

---

## Instalação e execução

### 1. Preparar o ambiente Python

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -c constraints.txt
copy .env.example .env
```

O arquivo `.env` é opcional: sem ele, a aplicação utiliza os padrões seguros e armazena os dados em `%LOCALAPPDATA%\AI-Demand-Manager`.

### 2. Executar a aplicação

```powershell
# Abre a janela desktop (WebView2)
python -m app.main

# Modo servidor (para desenvolvimento de interface no navegador)
python -m app.main --servidor
```

No modo `--servidor`, o terminal imprime a URL completa contendo o token efêmero da sessão (`http://127.0.0.1:<porta>/?k=<token>`). Requisições sem esse token são recusadas com `403 Forbidden`.

---

## Desenvolvimento, testes e build

### Rodar os testes

```powershell
# Backend (Python / FastAPI / SQLite)
python -m pytest

# Interface (Svelte 5 / Vitest)
cd frontend
npm ci
npm test
```

Nenhum teste lê ou escreve na pasta real `%LOCALAPPDATA%\AI-Demand-Manager`.

### Recompilar a interface

Sempre que alterar arquivos em `frontend/src/`, gere um novo `frontend/dist/`:

```powershell
cd frontend
npm run build
```

### Gerar executável e instalador Windows

```powershell
python build.py             # Gera dist\AI Demand Manager\ (PyInstaller)
python build.py --sem-ia    # Variante enxuta sem o SDK google-genai
python build_installer.py   # Gera dist\AIDemandManager-Setup-*.exe (requer Inno Setup 6)
```

`build.py` interrompe o empacotamento automaticamente caso `frontend/src/` tenha alterações mais recentes que `frontend/dist/`.

---

## Configuração (`.env`) e diretórios de dados

Principais variáveis suportadas (veja todos os detalhes em [`.env.example`](.env.example)):

| Variável | Padrão | Descrição |
|---|---|---|
| `AIDM_DATA_DIR` | `%LOCALAPPDATA%\AI-Demand-Manager` | Pasta raiz de dados (útil para isolar ambiente de desenvolvimento) |
| `AIDM_LOG_LEVEL` | `INFO` | Nível de log (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `AIDM_IA_MOTOR` | *(automático)* | `local`, `gemini` ou `desligado` |
| `AIDM_IA_LOCAL_DIR` | `<dados>\ia-local` | Pasta com `llama\llama-server.exe` e `modelos\*.gguf` |
| `AIDM_IA_HABILITADA` | `false` | Habilita o motor Gemini (exige `AIDM_GEMINI_API_KEY`) |
| `AIDM_GEMINI_API_KEY` | *(vazio)* | Chave da API Google Gemini (nunca versionada) |

Estrutura criada na pasta de dados do usuário:

```text
%LOCALAPPDATA%\AI-Demand-Manager\
├── database\   # Banco SQLite (ai_demand.db em modo WAL)
├── imports\    # Histórico de planilhas importadas
├── backups\    # Cópias automáticas e manuais do banco
├── logs\       # app.log (UTF-8, rotativo)
├── config\     # Preferências locais
├── webview2\   # Perfil fixo do navegador embutido
└── ia-local\   # (Opcional) llama-server.exe + modelos .gguf para IA 100% offline
```

---

## Documentação complementar

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — visão em camadas, modelo de segurança local e arquitetura dos motores de IA
- [`docs/DATABASE.md`](docs/DATABASE.md) — modelagem relacional, regras de migração e integridade no SQLite
- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — fluxo de desenvolvimento, convenções de código, testes e benchmark do modelo local
- [`docs/DESIGN.md`](docs/DESIGN.md) — sistema visual, tokens de cor, tipografia e anatomia dos componentes
- [`docs/FERRAMENTAS.md`](docs/FERRAMENTAS.md) — recursos suportados pelo WebView2 sob CSP estrita
- [`docs/ESTADO.md`](docs/ESTADO.md) — histórico de entregas, riscos mapeados e próximos marcos
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — guia de contribuição, commits e validação
- [`SECURITY.md`](SECURITY.md) — política de segurança, privacidade local-first e relato de vulnerabilidades
- [`AGENTS.md`](AGENTS.md) — diretrizes inegociáveis de segurança, privacidade e verificação
