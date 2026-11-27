# AGENTS.md — AI Demand Manager

Leia antes de mexer. Complementos: `README.md`, `docs/ARCHITECTURE.md`,
`docs/DEVELOPMENT.md` e, para qualquer mudança de interface,
`docs/DESIGN.md` (o prompt da direção visual) e `docs/FERRAMENTAS.md` (o que
a janela aguenta e o que vale instalar). Se o código divergir deste texto, o
código vale — corrija o texto no mesmo commit.

## Regras que não se quebram

1. **Nenhum dado sai da máquina sem o usuário ligar a IA.** Ela nasce
   desligada e, sem chave, continua desligada mesmo com a variável em `true`.
2. **O modelo nunca executa.** Ferramentas de consulta e `prepare_*` para o
   modelo; `execute_*` só pelo clique de aprovação do usuário, validado no
   backend. O modelo não acessa o SQLite.
3. **Nada de dado falso.** Indicador vem do banco. Tela sem dados diz que está
   vazia e de que fase depende. Botão sem ação não entra.
4. **Segredos fora do git e dos logs.** `.env`, chave do Gemini e o token da
   sessão nunca aparecem em commit, log, URL de erro ou resposta da API.
5. **Os dados do usuário são intocáveis.** Vivem em `%LOCALAPPDATA%`, fora da
   pasta do programa. Atualizar a aplicação não pode encostar neles. Nenhum
   teste escreve lá.
6. **Pergunte antes do irreversível:** push, apagar dados, mexer em
   configuração da máquina do usuário.

## Antes de dizer que está pronto

```powershell
python -m pytest
```

Mexeu na interface? Ela é compilada: dentro de `frontend/`, `npm test` e
`npm run build` — o servidor entrega `frontend/dist`, não o fonte, então sem
o build a tela continua a antiga.

Depois abra `python -m app.main` e confira na tela. Nenhuma das duas suítes
cobre o WebView2 — já houve caso de processo vivo, servidor no ar e janela em
branco, e já houve build que passou em tudo e abriu em branco por resolver o
Svelte para a versão de servidor.

Relate o que **não** foi verificado. Não chame de verificado o que não rodou.

## Commits

Conventional Commits em português: `feat(kanban): ...`, `fix(importacao): ...`,
`docs: ...`. Assunto curto; o corpo explica o problema e a correção.
