; Emberkin for Windows: the setup program, Emberkin-Setup.exe (Inno Setup 6).
;
; Small on purpose: it downloads the launcher and its runtime (Python, MariaDB) from the newest release of
; madosa-dev/Emberkin, checks them against the sha256 sums in that release's manifest.json and sets them up as
; emberkin-install.ps1 does - for this user only (no administrator), in %USERPROFILE%\Games\Emberkin unless
; another folder is chosen. Server, database, map data and client the launcher does on its page "Einrichtung".
; So one setup program serves every release, and running it again brings a newer runtime.
;
; Uninstalling removes the launcher, the runtime and the shortcuts; the characters, the database, the server and
; the map data stay, unless the question at the start is answered with "Ja".
;
;   ISCC.exe emberkin-setup.iss [/DSetupVersion=2026.12.16] [/DReleaseUrl=https://…/download/]
;
; Silent (tests): Emberkin-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /DIR="…" /LOG="…"

#ifndef SetupVersion
  #define SetupVersion "1.0"
#endif
#ifndef ReleaseUrl
  #define ReleaseUrl "https://github.com/madosa-dev/Emberkin/releases/latest/download/"
#endif

[Setup]
AppId={{6E7C2F4A-8B1D-4E9A-9C3F-2D5B7A1E8F60}
AppName=Emberkin
AppVersion={#SetupVersion}
AppVerName=Emberkin
AppPublisher=Emberkin
AppPublisherURL=https://github.com/madosa-dev/Emberkin
AppSupportURL=https://github.com/madosa-dev/Emberkin/issues
AppComments=Solo durch die alte Welt
DefaultDirName={%USERPROFILE}\Games\Emberkin
DisableProgramGroupPage=yes
DisableWelcomePage=no
; what Emberkin takes in the end: runtime, server, proxy, database, map data (the download itself is small)
ExtraDiskSpaceRequired=3221225472
DirExistsWarning=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; tar.exe, which unpacks the release's archives, came with Windows 10 1803
MinVersion=10.0.17134
OutputBaseFilename=Emberkin-Setup
SetupIconFile=emberkin.ico
UninstallDisplayIcon={app}\app\contrib\eternity-launcher\icon.ico
UninstallDisplayName=Emberkin
WizardStyle=modern
WizardImageFile=wizard-164x314.bmp,wizard-246x459.bmp,wizard-328x604.bmp
WizardSmallImageFile=small-55x55.bmp,small-83x80.bmp,small-110x106.bmp
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no
RestartApplications=no
VersionInfoDescription=Emberkin Setup
VersionInfoProductName=Emberkin

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
WelcomeLabel1=Willkommen bei Emberkin
WelcomeLabel2=Solo durch die alte Welt, mit Begleitern, die mitdenken.%n%nDieses Setup lädt den Launcher und seine Laufzeit (Python, MariaDB, zusammen etwa 55 MB) aus dem neuesten Release und richtet sie für dich ein. Administratorrechte braucht es nicht.%n%nServer, Datenbank und Kartendaten richtet danach der Launcher auf seiner Seite „Einrichtung“ ein. Den WoW-Client 1.14.2 bringst du selbst mit.
FinishedHeadingLabel=Emberkin ist eingerichtet
FinishedLabelNoIcons=Im Launcher führt dich die Seite „Einrichtung“ durch den Rest: Server und Datenbank, Kartendaten und dein Client.
FinishedLabel=Im Launcher führt dich die Seite „Einrichtung“ durch den Rest: Server und Datenbank, Kartendaten und dein Client.%n%nEmberkin findest du im Startmenü.

[Tasks]
Name: "desktopicon"; Description: "Verknüpfung auf dem &Desktop"; GroupDescription: "Verknüpfungen:"

[Icons]
Name: "{userprograms}\Emberkin"; Filename: "{app}\runtime\python\pythonw.exe"; Parameters: """{app}\app\contrib\eternity-launcher\eternity_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\contrib\eternity-launcher\icon.ico"; Comment: "Solo durch die alte Welt"
Name: "{userdesktop}\Emberkin"; Filename: "{app}\runtime\python\pythonw.exe"; Parameters: """{app}\app\contrib\eternity-launcher\eternity_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\contrib\eternity-launcher\icon.ico"; Comment: "Solo durch die alte Welt"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\python\pythonw.exe"; Parameters: """{app}\app\contrib\eternity-launcher\eternity_launcher.py"""; WorkingDir: "{app}"; Description: "Emberkin jetzt starten"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\runtime.new"

[Code]
const
  ReleaseUrl = '{#ReleaseUrl}';

var
  DownloadPage: TDownloadWizardPage;
  ReleaseVersion, LauncherFile, LauncherSha, RuntimeFile, RuntimeSha: String;
  NewRuntime, DeleteEverything: Boolean;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Lädt Emberkin', 'Launcher und Laufzeit aus dem neuesten Release, mit Prüfsummen.', @OnDownloadProgress);
  DownloadPage.ShowBaseNameInsteadOfUrl := True;
end;

function FileText(const Path: String): String;
var
  Raw: AnsiString;
begin
  Result := '';
  if LoadStringFromFile(Path, Raw) then
    Result := String(Raw);
end;

// The value of "key": "…" in Json, the first one at or after From (manifest.json and installed.json are
// Python's json.dump with indent 2: "key": "value").
function JsonValue(const Json, Key: String; From: Integer): String;
var
  Rest: String;
  P, Q: Integer;
begin
  Result := '';
  if From < 1 then
    Exit;
  Rest := Copy(Json, From, Length(Json));
  P := Pos('"' + Key + '": "', Rest);
  if P = 0 then
    Exit;
  P := P + Length(Key) + 5;
  Q := P;
  while (Q <= Length(Rest)) and (Rest[Q] <> '"') do
    Q := Q + 1;
  Result := Copy(Rest, P, Q - P);
end;

// Where the object "name" begins in Json, 0 if there is none.
function JsonObject(const Json, Name: String): Integer;
begin
  Result := Pos('"' + Name + '": {', Json);
end;

// Emberkin's programs running from Dir: the launcher (python.exe, pythonw.exe) as " /PID n" for taskkill, and
// the names of everything else - the server, its database.
procedure FindProcesses(const Dir: String; var LauncherPids, Others: String);
var
  Locator, Service, List, Item: Variant;
  I, Count, Pid: Integer;
  Prefix, Path, Name: String;
begin
  LauncherPids := '';
  Others := '';
  Prefix := Lowercase(AddBackslash(Dir));
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    List := Service.ExecQuery('SELECT ProcessId, Name, ExecutablePath FROM Win32_Process');
    Count := List.Count;
    for I := 0 to Count - 1 do
    begin
      Item := List.ItemIndex(I);
      if VarIsNull(Item.ExecutablePath) then
        Continue;
      Path := Item.ExecutablePath;
      if Pos(Prefix, Lowercase(Path)) <> 1 then
        Continue;
      Name := Item.Name;
      Pid := Item.ProcessId;
      // the uninstaller lives in Dir too (unins000.exe), and a setup program might have been put there
      if (Pos('unins', Lowercase(Name)) = 1) or (Pos('setup', Lowercase(Name)) > 0) then
        Continue;
      if (Lowercase(Name) = 'python.exe') or (Lowercase(Name) = 'pythonw.exe') then
        LauncherPids := LauncherPids + ' /PID ' + IntToStr(Pid)
      else if Pos(Name, Others) = 0 then
      begin
        if Others <> '' then
          Others := Others + ', ';
        Others := Others + Name;
      end;
    end;
  except
    Log('Prozessliste nicht lesbar: ' + GetExceptionMessage);
  end;
end;

// The launcher's service, and its window (an Edge app window titled "Emberkin"), which would only say that the
// service does not answer any more. The window goes only when this installation's launcher runs: the title says
// nothing about which installation it belongs to (another one's window was closed in a test, 2026-12-16).
procedure StopLauncher(const Pids: String);
var
  RC, I: Integer;
  Wnd: HWND;
begin
  if Pids = '' then
    Exit;
  for I := 1 to 3 do
  begin
    Wnd := FindWindowByWindowName('Emberkin');
    if Wnd = 0 then
      Break;
    Log('Schließt das Launcher-Fenster.');
    PostMessage(Wnd, $0010, 0, 0);
    Sleep(300);
  end;
  Log('Beendet den Launcher:' + Pids);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T' + Pids, '', SW_HIDE, ewWaitUntilTerminated, RC);
  Sleep(1000);
end;

function ServerRunning(const Others, Afterwards: String): String;
begin
  Result := 'Der Emberkin-Server läuft noch (' + Others + '). Erst im Launcher „Server stoppen“, ' + Afterwards;
end;

function InitializeSetup: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\tar.exe'));
  if not Result then
    SuppressibleMsgBox('tar.exe fehlt - es gehört seit Windows 10 Version 1803 zu Windows. Bitte Windows aktualisieren.', mbCriticalError, MB_OK, IDOK);
end;

// Ready -> install: is a server running, what does the newest release have, then download what is needed.
function NextButtonClick(CurPageID: Integer): Boolean;
var
  Dir, Pids, Others, Manifest, Installed: String;
  P: Integer;
begin
  Result := True;
  if CurPageID <> wpReady then
    Exit;
  Dir := ExpandConstant('{app}');
  FindProcesses(Dir, Pids, Others);
  if Others <> '' then
  begin
    SuppressibleMsgBox(ServerRunning(Others, 'dann das Setup noch einmal.'), mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  DownloadPage.Clear;
  DownloadPage.Add(ReleaseUrl + 'manifest.json', 'manifest.json', '');
  DownloadPage.Show;
  try
    try
      DownloadPage.Download;
      Manifest := FileText(ExpandConstant('{tmp}\manifest.json'));
      ReleaseVersion := JsonValue(Manifest, 'version', 1);
      P := JsonObject(Manifest, 'runtime-windows');
      if (P = 0) or (JsonObject(Manifest, 'server-windows') = 0) then
        RaiseException('Das neueste Release (' + ReleaseVersion + ') hat noch keine Windows-Fassung.');
      RuntimeFile := JsonValue(Manifest, 'file', P);
      RuntimeSha := JsonValue(Manifest, 'sha256', P);
      P := JsonObject(Manifest, 'launcher');
      LauncherFile := JsonValue(Manifest, 'file', P);
      LauncherSha := JsonValue(Manifest, 'sha256', P);
      if (RuntimeFile = '') or (RuntimeSha = '') or (LauncherFile = '') or (LauncherSha = '') then
        RaiseException('Die manifest.json des Releases ist unvollständig.');
      Log('Release ' + ReleaseVersion + ': ' + LauncherFile + ' ' + LauncherSha + ', ' + RuntimeFile + ' ' + RuntimeSha);
      Installed := FileText(AddBackslash(Dir) + 'run\installed.json');
      NewRuntime := (JsonValue(Installed, 'runtime', 1) <> RuntimeSha) or not FileExists(AddBackslash(Dir) + 'runtime\python\pythonw.exe');
      DownloadPage.Clear;
      DownloadPage.Add(ReleaseUrl + LauncherFile, LauncherFile, LauncherSha);
      if NewRuntime then
        DownloadPage.Add(ReleaseUrl + RuntimeFile, RuntimeFile, RuntimeSha)
      else
        Log('Die Laufzeit ist schon auf diesem Stand.');
      DownloadPage.Download;
    except
      if DownloadPage.AbortedByUser then
        Log('Download abgebrochen.')
      else
        SuppressibleMsgBox('Emberkin ließ sich nicht laden: ' + GetExceptionMessage + #13#10#13#10 +
          'Besteht eine Internetverbindung? Dann bitte noch einmal versuchen.', mbCriticalError, MB_OK, IDOK);
      Result := False;
    end;
  finally
    DownloadPage.Hide;
  end;
end;

function Untar(const Archive, Target: String): Boolean;
var
  RC: Integer;
begin
  ForceDirectories(Target);
  Result := Exec(ExpandConstant('{sys}\tar.exe'), '-xzf "' + Archive + '" -C "' + Target + '"', '', SW_HIDE,
                 ewWaitUntilTerminated, RC) and (RC = 0);
  if not Result then
    Log('tar ' + Archive + ' -> ' + Target + ': ' + IntToStr(RC));
end;

function RecordScript: String;
begin
  Result :=
    'import datetime, json, os, sys' + #10 +
    'path, launcher, runtime = sys.argv[1:4]' + #10 +
    'state = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"version": None, "components": {}}' + #10 +
    'state.setdefault("components", {})' + #10 +
    'state["components"]["launcher"] = launcher   # the rest (and the version) come with "Herunterladen und einrichten"' + #10 +
    'state["components"]["runtime"] = runtime' + #10 +
    'state["updated"] = datetime.datetime.now().isoformat(timespec="seconds")' + #10 +
    'json.dump(state, open(path, "w", encoding="utf-8"), indent=2)' + #10;
end;

// The downloads are in the setup's temporary folder: the launcher's folders replace those in app\contrib, the
// runtime the folder runtime (if it changed), and run\installed.json says what is installed - as
// emberkin-install.ps1 does.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Dir, Tmp, Pids, Others, Name: String;
  FindRec: TFindRec;
  RC: Integer;
begin
  Result := '';
  Dir := ExpandConstant('{app}');
  Tmp := ExpandConstant('{tmp}');
  FindProcesses(Dir, Pids, Others);
  if Others <> '' then
  begin
    Result := ServerRunning(Others, 'dann das Setup noch einmal.');
    Exit;
  end;
  StopLauncher(Pids);

  if not Untar(Tmp + '\' + LauncherFile, Tmp + '\launcher') then
  begin
    Result := 'Das Launcher-Archiv lässt sich nicht entpacken.';
    Exit;
  end;
  ForceDirectories(Dir + '\app\contrib');
  ForceDirectories(Dir + '\run');
  if FindFirst(Tmp + '\launcher\contrib\*', FindRec) then
  try
    repeat
      Name := FindRec.Name;
      if (Name <> '.') and (Name <> '..') and (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) then
        DelTree(Dir + '\app\contrib\' + Name, True, True, True);
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
  if not Untar(Tmp + '\' + LauncherFile, Dir + '\app') then
  begin
    Result := 'Der Launcher lässt sich nicht nach ' + Dir + '\app entpacken.';
    Exit;
  end;

  if NewRuntime then
  begin
    DelTree(Dir + '\runtime.new', True, True, True);
    if not Untar(Tmp + '\' + RuntimeFile, Dir + '\runtime.new') then
    begin
      Result := 'Die Laufzeit lässt sich nicht entpacken.';
      Exit;
    end;
    if DirExists(Dir + '\runtime') and not DelTree(Dir + '\runtime', True, True, True) then
    begin
      Result := 'Der Ordner ' + Dir + '\runtime lässt sich nicht ersetzen - läuft noch etwas daraus?';
      Exit;
    end;
    if not RenameFile(Dir + '\runtime.new', Dir + '\runtime') then
    begin
      Result := 'Die neue Laufzeit lässt sich nicht an ihren Platz legen.';
      Exit;
    end;
  end;

  SaveStringToFile(Tmp + '\record.py', RecordScript, False);
  if not Exec(Dir + '\runtime\python\python.exe', '"' + Tmp + '\record.py" "' + Dir + '\run\installed.json" ' +
              LauncherSha + ' ' + RuntimeSha, Dir, SW_HIDE, ewWaitUntilTerminated, RC) or (RC <> 0) then
    Result := 'run\installed.json lässt sich nicht schreiben (' + IntToStr(RC) + ').';
end;

function InitializeUninstall: Boolean;
var
  Dir, Pids, Others: String;
begin
  Result := True;
  Dir := ExpandConstant('{app}');
  FindProcesses(Dir, Pids, Others);
  if Others <> '' then
  begin
    SuppressibleMsgBox(ServerRunning(Others, 'dann Emberkin entfernen.'), mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  StopLauncher(Pids);
end;

// "Everything": only what Emberkin put there, then the folder if nothing else is left in it (it may be a folder the
// player chose that holds other things, e.g. D:\Games: the setup does not warn about an existing folder)
procedure DeleteOwnDir(Dir, Name: String);
begin
  if DirExists(Dir + '\' + Name) then
    DelTree(Dir + '\' + Name, True, True, True);
end;

procedure DeleteOwn(Dir: String);
begin
  DeleteOwnDir(Dir, 'addon');
  DeleteOwnDir(Dir, 'app');
  DeleteOwnDir(Dir, 'backups');
  DeleteOwnDir(Dir, 'downloads');
  DeleteOwnDir(Dir, 'eternity-chat');
  DeleteOwnDir(Dir, 'mysql');
  DeleteOwnDir(Dir, 'proxy');
  DeleteOwnDir(Dir, 'proxy-active');
  DeleteOwnDir(Dir, 'run');
  DeleteOwnDir(Dir, 'runtime');
  DeleteOwnDir(Dir, 'runtime.new');
  DeleteOwnDir(Dir, 'server');
  DeleteOwnDir(Dir, 'sql');
  DeleteOwnDir(Dir, 'prefix');
  DeleteFile(Dir + '\launcher.json');
  DeleteFile(Dir + '\client.json');
  DeleteFile(Dir + '\client.env');
  RemoveDir(Dir);           // only when nothing else is left in it
end;

// after Windows' own "Sind Sie sicher …?": everything, or only the launcher and its runtime
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    DeleteEverything := SuppressibleMsgBox('Auch deine Charaktere löschen - mit Datenbank, Server und Kartendaten?' + #13#10#13#10 +
      'Mit „Nein“ bleiben sie in ' + ExpandConstant('{app}') + ', und eine spätere Installation macht dort weiter.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  if (CurUninstallStep = usPostUninstall) and DeleteEverything then
    DeleteOwn(ExpandConstant('{app}'));
end;
