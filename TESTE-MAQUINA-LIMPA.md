# Teste em máquina limpa — AI Demand Manager (M2)

Objetivo: provar que o instalador funciona num PC parecido com o do time
(sem Python nem ferramentas de dev), sem admin, e **sem tocar nos dados**.

## O que levar

Só **um arquivo**: `AIDemandManager-Setup-0.1.0-dev0.exe` (±38 MB).
É autossuficiente — carrega o app, o runtime e o banco embutidos. Copie por
pendrive ou link (não precisa de mais nada da pasta do projeto).

## Máquina ideal para o teste

- Windows 10 ou 11, 64-bit.
- **Sem** Python, .NET SDK ou qualquer dev tool (é o cenário real do colega).
- **Com internet** — se o WebView2 Runtime faltar, o instalador o baixa da
  Microsoft. (Windows 11 e a maioria dos Windows 10 já têm.)
- Windows Sandbox ou uma VM nova servem perfeitamente.

## Passo a passo

1. Copie o `setup.exe` para a máquina e dê **duplo-clique**.
2. **SmartScreen** pode aparecer ("O Windows protegeu o seu PC"):
   clique em **"Mais informações" → "Executar assim mesmo"**. É esperado —
   o app ainda não é assinado. Não é vírus.
3. O assistente abre em **português**. Avance e instale.
   Não deve pedir **senha de administrador** (instala no seu usuário).
4. Abra o app pelo atalho (Menu Iniciar ou Área de trabalho).

## Checklist de aceite (marque cada um)

- [ ] Instalou **sem pedir admin**.
- [ ] A **janela abre** (não fica em branco).
- [ ] O Kanban mostra as **5 colunas** (Backlog … Concluído).
- [ ] Dá para **criar um card** manual.
- [ ] Dá para **importar uma planilha** (.xlsx/.csv).
- [ ] Mover um card para **Concluído** e abrir **Analytics** mostra números.
- [ ] **Fechar e reabrir** o app mantém os cards (dados persistem).
- [ ] Desinstalar por "Adicionar ou remover programas" e **reinstalar**:
      ao reabrir, **os cards continuam lá** (dados não foram apagados).

Onde ficam os dados (não mexa à mão, só confira que existe):
`%LOCALAPPDATA%\AI-Demand-Manager`

## Se algo falhar

O log fica em:
`%LOCALAPPDATA%\AI-Demand-Manager\logs\app.log`

Me mande as últimas linhas desse arquivo e em que passo travou.
Casos conhecidos a observar:
- **Janela em branco** com o processo vivo → provável problema do WebView2.
- Erro citando **WebView2** na instalação → máquina sem internet e sem o
  runtime; teste numa com internet.
