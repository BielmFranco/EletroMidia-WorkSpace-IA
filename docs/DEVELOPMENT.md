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
python -m pytest                # suíte completa
```

## Convenções

- Código, nomes, comentários e documentação em **português**.
- Comentário explica o **porquê** (regra, armadilha), não o que a linha faz.
- `from __future__ import annotations`, type hints, `dataclass(frozen=True)`.
- Erros previstos herdam de `AIDMError`; nada de `except` mudo.
- Nenhuma cor fixa em componente: tudo é token em `frontend/css/app.css`.
- Nada de CDN. A CSP recusa origem externa, então uma dependência remota
  simplesmente não carrega.
- Nenhum dado de exemplo na aplicação final. Tela sem dados diz que está vazia.

## Testes

Todo teste roda com `AIDM_DATA_DIR` apontando para um diretório temporário
(fixture `ambiente_limpo`). Nenhum teste encosta em
`%LOCALAPPDATA%\AI-Demand-Manager`.

`tests/test_servidor.py` sobe o uvicorn de verdade e faz uma requisição real —
é o que garante que a porta efêmera e o encerramento funcionam.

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
