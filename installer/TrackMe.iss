[Setup]
AppId={{4A01D4E7-2C6A-4E63-B468-4C5F89E2AC08}
AppName=TrackMe
AppVersion=3.5.0
AppPublisher=TrackMe
DefaultDirName={autopf}\TrackMe
DefaultGroupName=TrackMe
DisableProgramGroupPage=yes
OutputDir=..\dist_installer
OutputBaseFilename=TrackMe-3.5.0-Setup
Compression=lzma
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=..\assets\trackme.ico
CloseApplications=yes
CloseApplicationsFilter=TrackMe.exe
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "..\dist\TrackMe.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\TrackMe"; Filename: "{app}\TrackMe.exe"
Name: "{autodesktop}\TrackMe"; Filename: "{app}\TrackMe.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TrackMe.exe"; Description: "Launch TrackMe"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if CurStep = ssInstall then
  begin
    Exec(ExpandConstant('{cmd}'), '/C taskkill /F /IM TrackMe.exe /T', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;
