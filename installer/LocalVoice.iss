#define AppVersion Trim(FileRead(FileOpen("..\VERSION")))
[Setup]
AppId={{B1E08EA9-55C7-41A1-B550-5879DAD179E4}
AppName=LocalVoice
AppVersion={#AppVersion}
DefaultDirName={localappdata}\LocalVoice
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=LocalVoice-Setup-x64
Compression=lzma2
SolidCompression=yes
UninstallDisplayName=LocalVoice
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
[Files]
Source: "..\dist\portable\app\*"; DestDir: "{app}\app"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\dist\portable\updater\*"; DestDir: "{app}\updater"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\dist\portable\licenses\*"; DestDir: "{app}\licenses"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\extension\dist\*"; DestDir: "{app}\extension"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\README.md"; DestDir: "{app}"
Source: "..\README_EN.md"; DestDir: "{app}"
Source: "..\DEVELOPMENT_STATUS.md"; DestDir: "{app}"
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: recursesubdirs createallsubdirs ignoreversion
[Run]
Filename: "{app}\app\LocalVoice.Register.exe"; Parameters: "--root ""{app}\app"""; Flags: runhidden waituntilterminated
[UninstallRun]
Filename: "{app}\app\LocalVoice.Register.exe"; Parameters: "--remove --root ""{app}\app"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoveLocalVoiceHost"
