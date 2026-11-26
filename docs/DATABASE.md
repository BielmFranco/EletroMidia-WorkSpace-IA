# Banco de dados

SQLite único, em `%LOCALAPPDATA%\AI-Demand-Manager\database\ai_demand.db`.
Fora da pasta do programa de propósito: reinstalar ou atualizar o app não
encosta nos dados.

## Por que SQLite

App local de um usuário. SQLite é um arquivo, sem servidor, sem porta, sem
instalação — é o que torna o app distribuível como instalador de duplo-clique.
Postgres/MySQL exigiriam o usuário instalar e manter um servidor; morreria a
facilidade. (Decisão detalhada em `docs/ARCHITECTURE.md`.)

## Pragmas (por conexão, em `connection.py`)

| Pragma | Valor | Por quê |
|---|---|---|
| `foreign_keys` | ON | O SQLite vem **OFF**. Sem isto, as FKs não valeriam nada |
| `journal_mode` | WAL | Leitura não trava escrita |
| `synchronous` | NORMAL | Seguro com WAL, bem mais rápido que FULL |

## Migrações (Alembic)

O usuário **nunca** roda `alembic`. A aplicação chama `preparar_banco()` ao
iniciar, que aplica `upgrade head` e semeia as colunas padrão. Migrações ficam
em `app/database/migrations/versions/` e são empacotadas no `.exe` (Fase 9).

Migração nova, em desenvolvimento:

```powershell
$env:AIDM_DATA_DIR = "$env:TEMP\aidm_dev"
python -m alembic revision --autogenerate -m "descricao"
```

Revise o arquivo gerado antes de commitar — autogenerate acerta quase tudo, mas
renomear coluna ele lê como drop+create (perderia dados). `env.py` usa
`render_as_batch=True`, obrigatório para `ALTER` no SQLite.

## Tabelas

**`tickets`** — a demanda.
- `status_id` → FK `kanban_columns`. Status é a coluna, não um texto: renomear
  a coluna não deixa o ticket órfão.
- `priority` — `baixa` \| `media` \| `alta` \| `critica` (CHECK no banco).
- `excluido_em` — soft delete. Preenchido, o ticket some das telas mas fica no
  banco, recuperável.
- `(source_import_id, external_id)` único — o mesmo registro não reimporta
  duplicado.
- `created_at` / `updated_at` / `completed_at` — UTC, com fuso.

**`ticket_history`** — toda alteração, com `source` (`manual` \| `ia` \|
`importacao`). Nunca editada. É a trilha que a Fase 7 exige da IA. FK para
`tickets` com `ON DELETE CASCADE`.

**`kanban_columns`** — `name` (único), `position`. Semeada com Backlog, A fazer,
Em andamento, Em revisão, Concluído na primeira abertura. Só semeia quadro
vazio, para não recriar coluna que o usuário removeu. A partir daí o quadro
é do usuário: criar, renomear, reordenar e excluir coluna sai pela tela
(`/api/colunas`). A coluna de maior `position` é a que marca conclusão.

`tickets.start_date` / `end_date` são o período do serviço, e é por eles
que a agenda monta a semana. Sem coluna de data na planilha, a data é lida
do próprio título da obra ("Residencial Horizonte - 11/12/2026"); coluna
mapeada sempre vence o texto livre.

**`imports`** — `filename`, `imported_at`, `records_count`, `status`
(`concluida` \| `erro` \| `parcial`). Preenchida na Fase 3.

**`ai_conversations`, `ai_messages`, `ai_action_proposals`** — criadas agora,
**vazias**. Usadas nas fases 6 e 7. Entram já para não haver migração nova só
para elas depois. `ai_action_proposals` guarda a ação da IA (`payload` JSON),
com `status` e `expires_at` para impedir execução de proposta velha ou repetida.

## IDs

Inteiro sequencial (decisão do usuário, 15/11/2026). Simples e legível para um
usuário. Se um dia houver sincronização entre máquinas, vira migração para UUID.

## Backup

Backup/restauração entra na Fase 8. Por ora, o banco é um arquivo: copiar
`ai_demand.db` (com o app fechado) é um backup válido.
