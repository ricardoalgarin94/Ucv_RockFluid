; ============================================================================
;  UCV RockFluid - Script de Inno Setup 6 (https://jrsoftware.org/isdl.php)
;  Genera:  installer\UCV_RockFluid_Setup.exe
;  Requiere haber construido antes  dist\UCV_RockFluid.exe  (build_windows.bat lo hace todo).
; ============================================================================
#define AppName      "UCV RockFluid"
#define AppVersion   "2.1"
#define AppPublisher "UCV"
#define AppExe       "UCV_RockFluid.exe"

[Setup]
; GUID propio de esta aplicacion: no lo cambies, permite actualizar versiones sobre la anterior.
AppId={{B3F2A6D1-7C4E-4E58-9A0B-5D2E8F1C7A93}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion={#AppVersion}.0.0
; Instalacion por usuario: NO pide permisos de administrador (si el usuario es admin puede elegir "para todos").
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer
OutputBaseFilename=UCV_RockFluid_Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el &Escritorio"; GroupDescription: "Accesos directos:"; Flags: checkedonce

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "LEEME.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppName} ahora"; Flags: nowait postinstall skipifsilent
