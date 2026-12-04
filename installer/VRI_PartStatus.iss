; Instalador do VRI PartStatus (Inno Setup 6)
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6F2B1C7E-4A1D-4E7B-9C21-5B0D7A3E9F10}
AppName=VRI PartStatus
AppVersion={#AppVersion}
AppPublisher=VRI
DefaultDirName={autopf}\VRI PartStatus
DefaultGroupName=VRI PartStatus
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\Output
OutputBaseFilename=VRI_PartStatus_Setup_{#AppVersion}
SetupIconFile=..\assets\icone.ico
UninstallDisplayIcon={app}\VRI_PartStatus.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos:"
Name: "agendar"; Description: "Agendar verificação mensal automática (todo dia às 06:47 até concluir o mês)"; GroupDescription: "Automação:"; Flags: unchecked

[Files]
Source: "..\dist\VRI_PartStatus\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LEIAME.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\VRI PartStatus"; Filename: "{app}\VRI_PartStatus.exe"
Name: "{group}\Leia-me"; Filename: "{app}\LEIAME.md"
Name: "{group}\Desinstalar VRI PartStatus"; Filename: "{uninstallexe}"
Name: "{autodesktop}\VRI PartStatus"; Filename: "{app}\VRI_PartStatus.exe"; Tasks: desktopicon

[Run]
Filename: "schtasks.exe"; Parameters: "/Create /TN ""VRI PartStatus - verificacao mensal"" /TR ""\""{app}\VRI_PartStatus.exe\"" --auto"" /SC DAILY /ST 06:47 /F"; Flags: runhidden; Tasks: agendar
Filename: "{app}\VRI_PartStatus.exe"; Description: "Abrir o VRI PartStatus"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""VRI PartStatus - verificacao mensal"" /F"; Flags: runhidden; RunOnceId: "RemoverTarefa"
