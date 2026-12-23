; Installer for SoloQ, built by tools/build.ps1 -Setup with Inno Setup 6.
; Installs for the current user only: no administrator rights, and SoloQ can go on updating its own files.
; The app's private data, see soloq/core/paths.py. A trial build may name another folder.
#ifndef Data
  #define Data "{localappdata}\SoloQ"
#endif
#define AppId "{7C1E6F0B-52D7-4B0E-9A53-5010A11C0001}"

[Setup]
AppId={{#AppId}
AppName=SoloQ
AppVersion={#Version}
AppVerName=SoloQ {#Version}
AppPublisher=SoloQ
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\SoloQ
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
WizardStyle=modern
SetupIconFile={#Root}\soloq\assets\icon.ico
UninstallDisplayIcon={app}\SoloQ.exe
UninstallDisplayName=SoloQ
OutputBaseFilename=SoloQ-Setup
Compression=lzma2/max
SolidCompression=yes
; SoloQ may sit in the notification area and would only hide when asked to close.
CloseApplications=force
RestartApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "sk"; MessagesFile: "compiler:Languages\Slovak.isl"

[CustomMessages]
en.StillRunning=SoloQ is running. Quit it, also from the notification area next to the clock, and choose Retry.
sk.StillRunning=SoloQ je spustený. Ukonči ho, aj v oznamovacej oblasti pri hodinách, a zvoľ Znova.
en.DeleteData=Do you also want to delete your SoloQ library, playlists and settings?%n%nThe songs in your music folder stay either way.
sk.DeleteData=Chceš odstrániť aj knižnicu, playlisty a nastavenia SoloQ?%n%nSkladby v priečinku s hudbou zostanú v oboch prípadoch.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; Files of another version must not mix with the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\SoloQ"; Filename: "{app}\SoloQ.exe"; AppUserModelID: "SoloQ.Player"
Name: "{autodesktop}\SoloQ"; Filename: "{app}\SoloQ.exe"; AppUserModelID: "SoloQ.Player"; Tasks: desktopicon

[Run]
Filename: "{app}\SoloQ.exe"; Description: "{cm:LaunchProgram,SoloQ}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Updates replace files that the installer doesn't know about.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\_internal.*"
Type: files; Name: "{app}\SoloQ.exe*"
Type: dirifempty; Name: "{app}"

[Code]
function InitializeUninstall(): Boolean;
begin
  Result := True;
  while Result and CheckForMutexes('SoloQ.Running') do
    Result := SuppressibleMsgBox(CustomMessage('StillRunning'), mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY;
end;

{ Only what SoloQ itself puts there: the folder could hold something of the user's, too. }
procedure DeleteData(Folder: String);
begin
  DelTree(Folder + '\covers', True, True, True);
  DelTree(Folder + '\cache', True, True, True);
  DelTree(Folder + '\temp', True, True, True);
  DelTree(Folder + '\webview', True, True, True);
  DelTree(Folder + '\engine', True, True, True);
  DelTree(Folder + '\tools', True, True, True);
  DelTree(Folder + '\update', True, True, True);
  DelTree(Folder + '\library.db*', False, True, False);
  DelTree(Folder + '\soloq.log*', False, True, False);
  DeleteFile(Folder + '\wallpaper.jpg');
  DeleteFile(Folder + '\instance.json');
  RemoveDir(Folder);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and DirExists(ExpandConstant('{#Data}')) then
    if SuppressibleMsgBox(CustomMessage('DeleteData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DeleteData(ExpandConstant('{#Data}'));
end;
