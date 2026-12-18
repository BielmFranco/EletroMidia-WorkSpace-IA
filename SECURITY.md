# Política de Segurança e Privacidade

O **Eletromidia WorkSpace — AI Demand Manager** foi projetado como uma aplicação desktop *local-first* para ambientes corporativos Windows.

---

## Modelo de segurança

- **Superfície de rede local:** a API FastAPI escuta exclusivamente em `127.0.0.1` em porta efêmera por sessão.
- **Autenticação por sessão:** toda rota `/api/*` exige o cabeçalho `X-AIDM-Token` gerado aleatoriamente na inicialização (`401`/`403` sem token válido).
- **Content Security Policy (CSP) estrita:** `default-src 'self'`, sem scripts externos, sem CDNs e sem fontes remotas.
- **Privacidade de IA falha-fechada:**
  - Por padrão, a IA opera 100% offline via `llama-server.exe` em `127.0.0.1` ou permanece desligada.
  - O motor Google Gemini só é ativado quando `AIDM_IA_HABILITADA=true` **e** `AIDM_GEMINI_API_KEY` está configurada em `.env` (nunca versionado).
  - Não existe *fallback* automático do motor local para a nuvem.
- **Isolamento de dados:** banco SQLite, backups e logs ficam em `%LOCALAPPDATA%\AI-Demand-Manager`, fora da pasta de binários do aplicativo.
- **Proteção contra corrupção e downgrade:** backup automático via `sqlite3.backup` antes de migrações Alembic e recusa de abertura caso a versão do executável seja mais antiga que a revisão do banco.

---

## Como reportar uma vulnerabilidade

Se você encontrar uma falha de segurança, exposição indevida de dados ou problema de isolamento:

1. **Não abra uma issue pública** contendo detalhes exploráveis ou credenciais.
2. Envie o relato diretamente ao mantenedor do repositório via canal privado no GitHub (*Private Vulnerability Reporting* / contato direto) incluindo:
   - Versão ou hash do commit afetado.
   - Passos objetivos para reproduzir o comportamento.
   - Impacto observado e, se possível, sugestão de mitigação.

Segredos acidentais (como chaves de API) devem ser revogados imediatamente no provedor antes de qualquer limpeza de histórico.
