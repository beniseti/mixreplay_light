; Instaladores para Windows (Inno Setup 7 o 6). Se generan con packaging\build.bat, uno por edición:
;   ISCC /DEdition=full      installer.iss   → MixReplay-Completo-Setup-<versión>.exe (MixReplay + Mixlight)
;   ISCC /DEdition=mixreplay installer.iss   → MixReplay-Setup-<versión>.exe          (solo MixReplay)
;   ISCC /DEdition=mixlight  installer.iss   → Mixlight-Setup-<versión>.exe           (solo Mixlight)
; Nombre y versión: src\rkbx_practice\branding.py (build.bat los copia a build\defines-<edición>.iss).
#ifndef Edition
  #define Edition "full"
#endif
#include "build\defines-" + Edition + ".iss"

; Identificadores fijos en Windows: NO cambiarlos entre versiones. Completo y Solo MixReplay son el
; mismo programa (decisión del usuario: instalar uno sustituye al otro); Mixlight es otro y puede
; estar instalado a la vez.
#if Edition == "mixlight"
  #define Guid "544EE438-0347-416E-B83E-7475602065A0"
  #define OutName AppId + "-Setup-" + AppVersion
  #define IconFile "app_mixlight.ico"
#else
  #define Guid "DE78B4DE-8944-4BF0-B377-90E16EE6287D"
  #if Edition == "full"
    #define OutName AppId + "-Completo-Setup-" + AppVersion
  #else
    #define OutName AppId + "-Setup-" + AppVersion
  #endif
  #define IconFile "app.ico"
#endif

[Setup]
AppId={{{#Guid}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Se puede instalar para todos (Archivos de programa) o solo para el usuario actual
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename={#OutName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Iconos generados con packaging\make_icon.py (el .exe del programa lo lleva por el .spec)
SetupIconFile={#IconFile}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppName}.exe

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Al pasar de Completo a Solo MixReplay (o al revés) no deben quedar archivos de la otra edición,
; ni el antiguo complemento de luces (addons\lights), que taparía al Mixlight incluido.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\addons\lights"

[Files]
Source: "dist\{#AppId}-{#Edition}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

; Enlace mixreplay:// (botón «Grabar una nueva sesión» de la web): abre la app
#if Edition != "mixlight"
[Registry]
Root: HKA; Subkey: "Software\Classes\mixreplay"; ValueType: string; ValueName: ""; ValueData: "URL:{#AppName}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\mixreplay"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\mixreplay\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppName}.exe,0"
Root: HKA; Subkey: "Software\Classes\mixreplay\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppName}.exe"" ""%1"""
#endif

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; Al desinstalar se borran los complementos instalados dentro de la carpeta del programa.
; Los ajustes (%APPDATA%) y las grabaciones (Música) del usuario NO se tocan.
[UninstallDelete]
Type: filesandordirs; Name: "{app}\addons"
