; Inno Setup script for deej Studio  ->  "deej Studio Setup.exe"
; Built by "Build installer.bat" (you don't need to open this file).

#define AppName      "deej Studio"
#ifndef AppVersion
  #define AppVersion "2.0"
#endif
#define AppExe       "deej Studio.exe"

[Setup]
AppId={{6B7D2C41-8E35-4F0A-9C1E-DEE15D10A201}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
; files below are relative to the main deej Studio folder
SourceDir=..
; installs for the current user only: no admin prompt, and the app can write next to itself
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=installer\Output
OutputBaseFilename=deej Studio Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; closes a running deej Studio before installing or uninstalling
AppMutex=deejStudioMutex
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put a deej Studio icon on the desktop"; GroupDescription: "Shortcuts:"
Name: "startup"; Description: "Start deej Studio when Windows starts (in the tray)"; GroupDescription: "Startup:"

[Files]
; the app (built by PyInstaller into dist\deej Studio)
Source: "dist\deej Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
; the Arduino sketch, so it's easy to find and upload
Source: "deej_studio_mixer\deej_studio_mixer.ino"; DestDir: "{app}\deej_studio_mixer"; Flags: ignoreversion
; empty GIF file for the sketch — never overwrites a GIF you already saved
Source: "installer\sleep_gif_empty.h"; DestDir: "{app}\deej_studio_mixer"; DestName: "sleep_gif.h"; Flags: onlyifdoesntexist

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\{#AppName} Arduino sketch"; Filename: "{app}\deej_studio_mixer"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DeejStudio"; \
    ValueData: """{app}\{#AppExe}"" --tray"; Tasks: startup; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open deej Studio now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; settings in %USERPROFILE%\.deej_studio are kept, so reinstalling keeps your knobs
Type: dirifempty; Name: "{app}"
