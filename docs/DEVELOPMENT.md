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
- Nada de CDN. A CSP recusa origem externa, então uma dependência remota
  simplesmente não carrega.
- Nenhum dado de exemplo na aplicação final. Tela sem dados diz que está vazia.

## Testes

Todo teste roda com `AIDM_DATA_DIR` apontando para um diretório temporário
(fixture `ambiente_limpo`). Nenhum teste encosta em
`%LOCALAPPDATA%\AI-Demand-Manager`.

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

## Pendências conhecidas

- `StarletteDeprecationWarning: Using httpx with starlette.testclient is
  deprecated; install httpx2 instead` — apenas aviso nos testes. Migrar quando
  o `httpx2` estiver estável.
- O console do Windows mostra acentos errados no stdout. O `app.log` é UTF-8 e
  está correto; é ele que vale para investigar.
- `docs/DATABASE.md`, `docs/IMPORTS.md` e `docs/AI_AGENT.md` serão escritos nas
  fases 2, 3 e 6, quando houver o que descrever.
