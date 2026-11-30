# AI Demand Manager

Aplicação desktop para Windows que transforma planilhas de demandas em tickets
organizados num quadro Kanban, com indicadores calculados a partir dos dados
reais e, mais adiante, um assistente de IA capaz de consultar, recomendar e —
mediante aprovação explícita — executar alterações.

Os dados ficam no computador do usuário. Nada é enviado para fora enquanto o
assistente de IA estiver desligado, que é como ele nasce.

## Estado

| Fase | Entrega | Situação |
|---|---|---|
| 1 | Fundação: janela desktop, API local, log, configuração | **pronta** |
| 2 | Persistência: SQLite, modelos, Alembic, serviços | **pronta** |
| 3 | Importação de planilhas com mapeamento e prévia | **pronta** |
| 4 | Kanban com drag-and-drop persistido | **pronta** |
| 5 | Panorama com dados reais, hoje dentro do Consultor (Dashboard e Analytics saíram em 27/11) | **pronta** |
| 6 | Integração Gemini (consulta) | **pronta** |
| 7 | Autonomia híbrida: propostas e aprovação | em andamento (mover card) |
| 8 | Testes, backup, segurança | **pronta** |
| 9 | Executável Windows (PyInstaller) | **pronta** |

A interface mostra, em cada tela ainda não implementada, de que fase ela
depende. Nenhum número de exemplo é exibido em lugar nenhum.

## Requisitos

- Windows 10 ou 11
- Python 3.12 (3.14 ainda tropeça em wheels de algumas dependências)
- Microsoft Edge WebView2 Runtime — já vem no Windows 11 e na maioria das
  instalações do Windows 10

## Instalação

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -c constraints.txt
copy .env.example .env
```

O `.env` é opcional: sem ele a aplicação usa os padrões e grava em
`%LOCALAPPDATA%\AI-Demand-Manager`.

## Execução

```powershell
python -m app.main
```

Para desenvolver a interface no navegador, sem a janela:

```powershell
python -m app.main --servidor
```

O comando imprime a URL completa, com o token da sessão. Sem esse token a
página não abre — é o que impede outro programa da máquina de conversar com a
API local.

## Onde ficam os dados

```
%LOCALAPPDATA%\AI-Demand-Manager\
├── database\   banco SQLite
├── imports\    planilhas importadas
├── backups\    cópias do banco
├── logs\       app.log (UTF-8, rotativo)
├── config\     preferências
└── webview2\   perfil do navegador embutido
```

Ficam fora da pasta do programa de propósito: reinstalar ou atualizar a
aplicação não encosta em nada disso.

## Documentação

- [docs/ESTADO.md](docs/ESTADO.md) — o que está pronto, o que falta e o que vem
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — camadas e decisões técnicas
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — comandos, testes e convenções
- [AGENTS.md](AGENTS.md) — regras para quem (ou o que) mexer no código
