; RoboDrop installer (Inno Setup 6)
; Wraps the portable build in dist\RoboDrop (see make_release.ps1).
; make_release.ps1 passes the version: ISCC /DMyAppVersion=x.y.z

#define MyAppName "RoboDrop"
#ifndef MyAppVersion
  #define MyAppVersion "1.1.3"
#endif
#define MyAppPublisher "dieroboter"
#define MyAppURL "https://github.com/dieroboter/robodrop"
#define MyAppExeName "RoboDrop.exe"

[Setup]
AppId={{33A20B32-E62B-42AC-981F-B01AA66C5489}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=RoboDrop-{#MyAppVersion}-setup
SetupIconFile=src\robodrop\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\RoboDrop\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app\robodrop\__pycache__"
Type: filesandordirs; Name: "{app}\Lib\site-packages\PySide6\__pycache__"
Type: filesandordirs; Name: "{app}\Lib\site-packages\PySide6\support\__pycache__"
Type: filesandordirs; Name: "{app}\Lib\site-packages\shiboken6\__pycache__"
Type: dirifempty; Name: "{app}\Lib\site-packages\PySide6\support"
Type: dirifempty; Name: "{app}\Lib\site-packages\PySide6"
Type: dirifempty; Name: "{app}\Lib\site-packages\shiboken6"
Type: dirifempty; Name: "{app}\Lib\site-packages"
Type: dirifempty; Name: "{app}\Lib"
Type: dirifempty; Name: "{app}\app\robodrop"
Type: dirifempty; Name: "{app}\app"

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
