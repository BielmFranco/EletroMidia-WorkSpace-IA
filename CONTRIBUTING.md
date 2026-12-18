# Contribuindo com o Eletromidia WorkSpace — AI Demand Manager

Obrigado pelo interesse em contribuir. Este projeto segue uma arquitetura *local-first* com foco em segurança, simplicidade operacional e confiabilidade de dados.

---

## Regras inegociáveis

Antes de abrir um *pull request*, leia [`AGENTS.md`](AGENTS.md). Em resumo:

1. **Privacidade falha-fechada:** nenhum dado sai da máquina sem ação explícita do usuário. Nunca adicione telemetria, CDN ou *fallback* silencioso para APIs externas.
2. **A IA propõe, o humano aprova:** novas ferramentas de IA nunca gravam diretamente no banco sem aprovação explícita validada pelo backend.
3. **Sem dados fictícios ou botões mortos:** todo indicador vem do banco SQLite; nenhum controle de interface pode existir sem comportamento real.
4. **CSP estrita (`self`):** não use `style` inline dinâmico (`setAttribute("style", ...)`) nem fontes/scripts externos no frontend.

---

## Ambiente local

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -c constraints.txt
copy .env.example .env
```

Para desenvolver sem tocar na sua base real em `%LOCALAPPDATA%\AI-Demand-Manager`, defina `AIDM_DATA_DIR=.dados-dev` no seu `.env` local (nunca versionado).

---

## Migrações de banco (Alembic)

- Crie migrações aditivas e seguras sobre bancos com dados reais (`env.py` utiliza `render_as_batch=True`).
- Nunca apague ou recrie tabelas existentes para renomear colunas.
- Sempre teste a subida sobre uma cópia isolada antes de enviar.

---

## Padrão de commits

Utilizamos **Conventional Commits** em português:

- `feat(escopo): descrição objetiva` (ex.: `feat(diario): pastas digitais com glassmorphism`)
- `fix(escopo): descrição objetiva`
- `docs: descrição objetiva`
- `refactor(escopo): descrição objetiva`
- `test(escopo): descrição objetiva`

---

## Checklist antes do Pull Request

```powershell
# 1. Testes de backend
python -m pytest

# 2. Testes e build do frontend (obrigatório quando alterar frontend/src/)
cd frontend
npm ci
npm test
npm run build
```

- Verifique que `git status` não inclui `.env`, bancos `.db`, planilhas `.xlsx`/`.csv` fora de `tests/fixtures/` ou binários de `dist/`/`build/`.
- Atualize `README.md` ou `docs/` quando introduzir funcionalidades ou alterar contratos de dados.
