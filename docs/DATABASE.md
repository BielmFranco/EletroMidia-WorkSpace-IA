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
iniciar, que faz backup automático, verifica compatibilidade de versão (recusa
abrir banco mais novo que o executável), aplica `upgrade head` e semeia as
colunas padrão quando o quadro está vazio. Migrações ficam em
`app/database/migrations/versions/` e são empacotadas no `.exe`.

Migração nova, em desenvolvimento:

```powershell
$env:AIDM_DATA_DIR = "$env:TEMP\aidm_dev"
python -m alembic revision --autogenerate -m "descricao"
```

Revise o arquivo gerado antes de commitar — autogenerate acerta quase tudo, mas
renomear coluna ele lê como drop+create (perderia dados). `env.py` usa
`render_as_batch=True`, obrigatório para `ALTER` no SQLite.

## Tabelas

**`tickets`** — a demanda (centro do sistema).
- `status_id` → FK `kanban_columns`. Status é a coluna, não um texto: renomear
  a coluna não deixa o ticket órfão.
- `priority` — `baixa` \| `media` \| `alta` \| `critica` (CHECK no banco).
- `assignee`, `installer`, `tower`, `address`, `state` (UF) — dados operacionais
  da obra (empresa de elevadores, instalador, torre, endereço e praça).
- `start_date` / `end_date` — período do serviço usado pela Agenda semanal. Sem
  coluna de data na planilha, a data pode ser lida do título da obra; coluna
  mapeada sempre vence o texto livre.
- `excluido_em` — soft delete. Preenchido, o ticket vai para a Lixeira,
  recuperável até exclusão definitiva.
- `(source_import_id, external_id)` único — rastreabilidade da planilha de
  origem; a deduplicação entre importações usa `external_id` + `state`.
- `created_at` / `updated_at` / `completed_at` — UTC, com fuso.

**`ticket_history`** — trilha de auditoria imutável de toda alteração, com
`source` (`manual` \| `ia` \| `importacao`). FK para `tickets` com
`ON DELETE CASCADE`.

**`kanban_columns`** — `name` (único), `position`, `marca_instalacao`. Semeada
com Backlog, A fazer, Em andamento, Em revisão e Concluído apenas quando o
quadro está vazio. A coluna marcada com `marca_instalacao` recebe
automaticamente cards que ganham data de instalação; a coluna de maior
`position` marca conclusão.

**`installers`** — cadastro canônico da equipe de campo (`name` único), usado
pelo card e pela Agenda para padronizar grafias.

**`imports`** — `filename`, `imported_at`, `records_count`, `updated_count`,
`status` (`concluida` \| `erro` \| `parcial`).

**`diario_entradas`** — registros da aba **Diário** (`caderno`: `anotacoes` \|
`pauta` \| `lembretes` \| `painel_geral`, `data_referencia`, `titulo`,
`conteudo`, `detalhes_json`, `prioritario`, `concluido`, `state`,
`resposta_ia`, `ia_motor`, `ia_modelo`, `ia_erro`). Indexada por `caderno`,
`data_referencia` e `state`.

**`ai_conversations`, `ai_messages`, `ai_action_proposals`** — histórico do
Consultor e propostas de ação da IA (`payload` JSON, `status` e `expires_at`
para impedir execução de proposta expirada ou repetida).

## IDs

Inteiro sequencial (simples e legível para uso local). Se um dia houver
sincronização entre máquinas, vira migração para UUID.

## Backup e restauração

Backup automático rotativo via `sqlite3.backup` antes de migrações (máximo 1 a
cada 12h, mantendo os 10 mais recentes) e backup/restauração manual pela aba
**Configurações**. Antes de restaurar, o estado atual também é salvo em cópia
de segurança.
