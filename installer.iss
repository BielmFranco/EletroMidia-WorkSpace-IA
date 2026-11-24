; Instalador Windows do AI Demand Manager (Inno Setup).
;
; Empacota a pasta dist\AI Demand Manager\ (gerada por build.py) num setup.exe.
; Princípios, alinhados ao AGENTS.md:
;  - Instala POR USUÁRIO, sem admin (PrivilegesRequired=lowest): roda em PC
;    corporativo restrito sem pedir senha de administrador.
;  - Os DADOS DO USUÁRIO ficam em %LOCALAPPDATA%\AI-Demand-Manager, FORA de
;    {app}. Este instalador nunca cria, copia nem remove essa pasta — instalar,
;    atualizar ou desinstalar não encosta nos dados. (Regra: dados intocáveis.)
;  - Garante o WebView2 Runtime: se faltar, baixa e instala o bootstrapper
;    oficial da Microsoft.
;
; Compilar: python build_installer.py  (precisa do Inno Setup / ISCC.exe)

#define MyAppName "AI Demand Manager"
#define MyAppVersion "0.1.0-dev0"
#define MyAppPublisher "Eletromidia"
#define MyAppExeName "AI Demand Manager.exe"

[Setup]
AppId={{B9E9F4C2-5B1A-4E8D-9C3F-AID0M0MANAGER01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
; Sem admin: instala no perfil do usuário (%LOCALAPPDATA%\Programs\...).
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; App 64-bit (PyInstaller x64). "x64compatible" cobre x64 nativo e ARM64 com
; emulação x64; é o identificador preferido no Inno 6.7+.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
OutputDir=dist
OutputBaseFilename=AIDemandManager-Setup-{#MyAppVersion}
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na área de trabalho"; GroupDescription: "Atalhos adicionais:"

[Files]
; Toda a saída one-dir do PyInstaller. recursesubdirs pega a pasta _internal.
Source: "dist\{#MyAppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; NUNCA incluir aqui a pasta de dados (%LOCALAPPDATA%\AI-Demand-Manager):
; os dados do usuário não pertencem à instalação.

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir o {#MyAppName}"; Flags: nowait postinstall skipifsilent

; Sem seção [UninstallDelete]: desinstalar remove só {app}. A pasta de dados do
; usuário em %LOCALAPPDATA%\AI-Demand-Manager permanece — de propósito.

[Code]
// --- WebView2 Runtime -------------------------------------------------------
// O app desktop depende do runtime WebView2. Em Windows 11 e na maioria dos
// Windows 10 ele já existe; aqui garantimos para o resto.

function WebView2Instalado(): Boolean;
var
  pv: String;
begin
  // Chave de versão do runtime Evergreen (por máquina e por usuário).
  Result :=
    (RegQueryStringValue(HKLM,
      'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
      'pv', pv) and (pv <> '') and (pv <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU,
      'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
      'pv', pv) and (pv <> '') and (pv <> '0.0.0.0'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Result := '';
  if WebView2Instalado() then
    Exit;

  // Baixa o bootstrapper oficial da Microsoft e instala por usuário, sem admin.
  try
    DownloadTemporaryFile(
      'https://go.microsoft.com/fwlink/p/?LinkId=2124703',
      'MicrosoftEdgeWebview2Setup.exe', '', nil);
  except
    Result := 'O WebView2 Runtime é necessário e não pôde ser baixado '
      + '(sem internet?). Instale-o manualmente e rode o instalador de novo.';
    Exit;
  end;

  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'),
       '/silent /install', '', SW_SHOW, ewWaitUntilTerminated, ResultCode) then
    Result := 'Falha ao instalar o WebView2 Runtime.';
end;
