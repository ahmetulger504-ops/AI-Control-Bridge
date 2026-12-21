#ifndef AppVersion
  #error Pass /DAppVersion to ISCC
#endif

[Setup]
AppId=AIControlBridge
AppName=AI Control Bridge
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\AI Control Bridge
DefaultGroupName=AI Control Bridge
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\release-windows
OutputBaseFilename=AI-Control-Bridge-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\..\LICENSE
UninstallDisplayIcon={app}\aicb.exe

[Files]
Source: "..\..\dist\aicb\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"
Source: "..\..\README.md"; DestDir: "{app}"
Source: "Kurulum-Rehberi.txt"; DestDir: "{app}"

[Icons]
Name: "{group}\Control Lab (simulation)"; Filename: "{app}\aicb.exe"; Parameters: "dashboard"; WorkingDir: "{app}"
Name: "{group}\Connect to Codex"; Filename: "{app}\aicb.exe"; Parameters: "codex-setup"; WorkingDir: "{app}"
Name: "{group}\Kurulum Rehberi (Turkce)"; Filename: "{sys}\notepad.exe"; Parameters: """{app}\Kurulum-Rehberi.txt"""; WorkingDir: "{app}"
Name: "{group}\Uninstall AI Control Bridge"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\aicb.exe"; Parameters: "codex-setup"; Description: "Configure the Codex MCP connection (requires a local Codex installation)"; WorkingDir: "{app}"; Flags: postinstall unchecked skipifsilent nowait
