; Inno Setup script — builds PC-Activity-Tracker-Setup.exe
; ----------------------------------------------------------------------
; Prerequisites:
;   1. Build the portable exe first:  python -m PyInstaller packaging\tracker.spec
;   2. Download & install Inno Setup 6:  https://jrsoftware.org/isinfo.php
;   3. Compile this file with the Inno Setup Compiler (ISCC.exe).
; ----------------------------------------------------------------------

#define MyAppName "PC Activity Tracker"
#define MyAppVersion "0.1.0"
#define MyAppExeName "PC-Activity-Tracker.exe"

[Setup]
AppId={{7A2C5F8E-3B4D-4C6E-9A1F-2D8E6B4A5C3F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputBaseFilename=PC-Activity-Tracker-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Per-user install — avoids a UAC prompt and keeps data in %APPDATA%.
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"
Name: "autostart"; Description: "Start {#MyAppName} when I log in"; GroupDescription: "Startup:"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} now"; Flags: nowait postinstall skipifsilent

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"""; Tasks: autostart; Flags: uninsdeletevalue
