; Setup für Windows, ohne Administratorrechte. Bauen mit:
;   iscc /DAppVersion=2.6.0 installer\PultApp.iss
#ifndef AppVersion
  #error AppVersion fehlt, zum Beispiel /DAppVersion=2.6.0
#endif

[Setup]
; Die AppId darf sich nie ändern, sonst installiert ein Update die App doppelt.
AppId={{6E1B7B0E-5C0F-4C0B-9A35-6B8A5D1F2C77}
AppName=PultApp
AppVersion={#AppVersion}
AppPublisher=Matthias Machnik
DefaultDirName={autopf}\PultApp
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=PultApp-Setup
SetupIconFile=..\pultapp\resources\mixer.ico
UninstallDisplayIcon={app}\PultApp.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
CloseApplications=force
RestartApplications=no
WizardStyle=modern

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[InstallDelete]
; Reste der alten Fassung entfernen. Einstellungen liegen in der Registry.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\PultApp\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autodesktop}\PultApp"; Filename: "{app}\PultApp.exe"
Name: "{autoprograms}\PultApp"; Filename: "{app}\PultApp.exe"
Name: "{autoprograms}\PultApp (Simulation)"; Filename: "{app}\PultApp.exe"; Parameters: "--simulation"

[Run]
; Nach der ersten Installation nur die Simulation anbieten: Sie sendet nichts ans Pult.
Filename: "{app}\PultApp.exe"; Parameters: "--simulation"; Description: "PultApp als Simulation starten (sendet nichts an das Mischpult)"; Flags: nowait postinstall skipifsilent unchecked
; Nach einem Update so weitermachen wie vorher.
Filename: "{app}\PultApp.exe"; Flags: nowait; Check: UpdateFromLive
Filename: "{app}\PultApp.exe"; Parameters: "--simulation"; Flags: nowait; Check: UpdateFromSimulation

[Code]
function UpdateFromLive: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:SIMULATION|}') = '0');
end;

function UpdateFromSimulation: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:SIMULATION|}') = '1');
end;
