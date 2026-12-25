; Emberkin for Windows: the setup program, Emberkin-Setup.exe (Inno Setup 6).
;
; Small on purpose: it downloads the launcher and its runtime (Python, MariaDB) from the newest release of
; madosa-dev/Emberkin, checks them against the sha256 sums in that release's manifest.json and sets them up as
; emberkin-install.ps1 does - for this user only (no administrator), in %USERPROFILE%\Games\Emberkin unless
; another folder is chosen. Server, database, map data and client the launcher does on its page "Setup".
; So one setup program serves every release, and running it again brings a newer runtime.
;
; Uninstalling removes the launcher, the runtime and the shortcuts; the characters, the database, the server and
; the map data stay, unless the question at the start is answered with "Yes".
;
;   ISCC.exe emberkin-setup.iss [/DSetupVersion=2026.12.16] [/DReleaseUrl=https://.../download/]
;
; Silent (tests): Emberkin-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /DIR="..." /LOG="..."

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
AppComments=Solo in the old world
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
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel1=Welcome to Emberkin
WelcomeLabel2=Solo in the old world, with companions who think for themselves.%n%nAlready installed? Quit Emberkin via Tools > Quit first. Setup repairs the launcher and checks your update channel.%n%nNew here? Setup downloads the launcher and runtime (about 55 MB). No administrator rights needed. The launcher sets up the rest. Bring your own WoW client 1.14.2.
FinishedHeadingLabel=Emberkin is set up
FinishedLabelNoIcons=In the launcher, the "Setup" page walks you through the rest: server and database, map data and your client.
FinishedLabel=In the launcher, the "Setup" page walks you through the rest: server and database, map data and your client.%n%nYou will find Emberkin in the Start menu.

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "lanfirewall"; Description: "Allow hosting on private networks in Windows Firewall (administrator approval required)"; GroupDescription: "Local co-op (only on the host PC):"; Flags: unchecked checkedonce

[Files]
Source: "update_runtime.pyz"; Flags: dontcopy

[Icons]
Name: "{userprograms}\Emberkin"; Filename: "{app}\runtime\python\pythonw.exe"; Parameters: """{app}\app\contrib\eternity-launcher\eternity_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\contrib\eternity-launcher\icon.ico"; Comment: "Solo in the old world"
Name: "{userdesktop}\Emberkin"; Filename: "{app}\runtime\python\pythonw.exe"; Parameters: """{app}\app\contrib\eternity-launcher\eternity_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\contrib\eternity-launcher\icon.ico"; Comment: "Solo in the old world"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\python\pythonw.exe"; Parameters: """{app}\app\contrib\eternity-launcher\eternity_launcher.py"""; WorkingDir: "{app}"; Description: "Start Emberkin now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\runtime.new"

[Code]
const
  ReleaseUrl = '{#ReleaseUrl}';

var
  DownloadPage: TDownloadWizardPage;
  RepairPage: TOutputProgressWizardPage;
  Repair, Bootstrap: Boolean;
  ReleaseVersion, LauncherFile, LauncherSha, RuntimeFile, RuntimeSha: String;
  NewRuntime, DeleteEverything: Boolean;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Downloading Emberkin', 'The launcher and runtime from the newest release, with checksums.', @OnDownloadProgress);
  DownloadPage.ShowBaseNameInsteadOfUrl := True;
  RepairPage := CreateOutputProgressPage('Repairing Emberkin', 'Checking your update channel.');
end;

function FileText(const Path: String): String;
var
  Raw: AnsiString;
begin
  Result := '';
  if LoadStringFromFile(Path, Raw) then
    Result := String(Raw);
end;

// The value of "key": "..." in Json, the first one at or after From (manifest.json and installed.json are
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
    Log('Cannot read the process list: ' + GetExceptionMessage);
  end;
end;

function FindWindowW(ClassName, WindowName: String): HWND;
  external 'FindWindowW@user32.dll stdcall';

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
    // (with the class of Edge's app windows: an Explorer window of the install folder has the same title)
    Wnd := FindWindowW('Chrome_WidgetWin_1', 'Emberkin');
    if Wnd = 0 then
      Break;
    Log('Closing the launcher window.');
    PostMessage(Wnd, $0010, 0, 0);
    Sleep(300);
  end;
  Log('Stopping the launcher:' + Pids);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T' + Pids, '', SW_HIDE, ewWaitUntilTerminated, RC);
  Sleep(1000);
end;

function ServerRunning(const Others, Afterwards: String): String;
begin
  Result := 'The Emberkin server is still running (' + Others + '). Click "Stop server" in the launcher first, ' + Afterwards;
end;

function InitializeSetup: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\tar.exe'));
  if not Result then
    SuppressibleMsgBox('tar.exe is missing - it has been part of Windows since Windows 10 version 1803. Please update Windows.', mbCriticalError, MB_OK, IDOK);
end;

// Restore before even probing Python: a power loss between renames leaves only runtime.old.
function RestoreRuntime(const Dir: String): Boolean;
var
  I: Integer;
begin
  Result := True;
  if DirExists(Dir + '\runtime') or not DirExists(Dir + '\runtime.old') then
    Exit;
  for I := 0 to 5 do
  begin
    if RenameFile(Dir + '\runtime.old', Dir + '\runtime') then
      Exit;
    if I < 5 then Sleep(1000);
  end;
  Result := False;
end;

function ExistingInstall(const Dir: String): Boolean;
begin
  Result := DirExists(Dir + '\runtime') or DirExists(Dir + '\app\contrib\eternity-launcher') or
    FileExists(Dir + '\run\installed.json') or FileExists(Dir + '\launcher.json');
end;

function UsablePython(const Dir: String): Boolean;
var
  RC: Integer;
begin
  Result := FileExists(Dir + '\runtime\python\pythonw.exe') and
    Exec(Dir + '\runtime\python\python.exe', '-I -B -c "import psutil, pymysql, anthropic"',
         Dir, SW_HIDE, ewWaitUntilTerminated, RC) and (RC = 0) and
    Exec(Dir + '\runtime\mariadb\bin\mariadbd.exe', '--no-defaults --version', Dir, SW_HIDE, ewWaitUntilTerminated, RC) and (RC = 0);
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
    SuppressibleMsgBox(ServerRunning(Others, 'then run the setup again.'), mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  if Pids <> '' then
  begin
    SuppressibleMsgBox('Quit Emberkin via Tools > Quit before running Setup.', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  if not RestoreRuntime(Dir) then
  begin
    SuppressibleMsgBox('Cannot restore runtime.old. Close Emberkin and try again.', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  Repair := ExistingInstall(Dir);
  Bootstrap := Repair and not UsablePython(Dir);
  if Repair and not Bootstrap then
    Exit;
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
        RaiseException('The newest release (' + ReleaseVersion + ') has no Windows version yet.');
      RuntimeFile := JsonValue(Manifest, 'file', P);
      RuntimeSha := JsonValue(Manifest, 'sha256', P);
      P := JsonObject(Manifest, 'launcher');
      LauncherFile := JsonValue(Manifest, 'file', P);
      LauncherSha := JsonValue(Manifest, 'sha256', P);
      if (RuntimeFile = '') or (RuntimeSha = '') or (LauncherFile = '') or (LauncherSha = '') then
        RaiseException('The release''s manifest.json is incomplete.');
      Log('Release ' + ReleaseVersion + ': ' + LauncherFile + ' ' + LauncherSha + ', ' + RuntimeFile + ' ' + RuntimeSha);
      Installed := FileText(AddBackslash(Dir) + 'run\installed.json');
      NewRuntime := Bootstrap or (JsonValue(Installed, 'runtime', 1) <> RuntimeSha) or not FileExists(AddBackslash(Dir) + 'runtime\python\pythonw.exe');
      DownloadPage.Clear;
      if not Repair then
        DownloadPage.Add(ReleaseUrl + LauncherFile, LauncherFile, LauncherSha);
      if NewRuntime then
        DownloadPage.Add(ReleaseUrl + RuntimeFile, RuntimeFile, RuntimeSha)
      else
        Log('The runtime is already up to date.');
      DownloadPage.Download;
    except
      if DownloadPage.AbortedByUser then
        Log('Download cancelled.')
      else
        SuppressibleMsgBox('Emberkin could not be downloaded: ' + GetExceptionMessage + #13#10#13#10 +
          'Are you connected to the internet? Then please try again.', mbCriticalError, MB_OK, IDOK);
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

function RefreshRuntime(const Dir, Tmp: String): String;
var
  Args, Python, MsgPath, Detail: String;
  Lines: TArrayOfString;
  RC: Integer;
  OK: Boolean;
begin
  Result := '';
  MsgPath := Tmp + '\setup-message.txt';
  DeleteFile(MsgPath);
  ExtractTemporaryFile('update_runtime.pyz');
  Args := '-I -B "' + Tmp + '\update_runtime.pyz" "' + Dir + '"';
  RepairPage.SetText('Checking and downloading the launcher and runtime...', 'This may take several minutes.');
  RepairPage.Show;
  try
    if Bootstrap then
    begin
      DelTree(Tmp + '\bootstrap', True, True, True);
      if not Untar(Tmp + '\' + RuntimeFile, Tmp + '\bootstrap') then
      begin
        Result := 'Cannot unpack the temporary runtime. Check free disk space.';
        Exit;
      end;
      Python := Tmp + '\bootstrap\python\python.exe';
      Args := Args + ' ' + RuntimeSha;
      OK := True;
    end
    else
    begin
      DelTree(Tmp + '\python', True, True, True);
      OK := Exec(Dir + '\runtime\python\python.exe', Args + ' --copy', Tmp, SW_HIDE, ewWaitUntilTerminated, RC) and (RC = 0);
      Python := Tmp + '\python\python.exe';
    end;
    if OK then
      OK := Exec(Python, Args, Tmp, SW_HIDE, ewWaitUntilTerminated, RC) and (RC = 0);
    Detail := '';
    if LoadStringsFromFile(MsgPath, Lines) then
      if GetArrayLength(Lines) > 0 then Detail := Lines[0];
    if not OK then
    begin
      Result := Detail;
      if Result = '' then Result := 'Cannot run the Emberkin repair helper (exit ' + IntToStr(RC) + ').';
    end
    else if Detail <> '' then
      SuppressibleMsgBox(Detail, mbInformation, MB_OK, IDOK);
  finally
    RepairPage.Hide;
  end;
end;

function RecordScript: String;
begin
  Result :=
    'import datetime, json, os, sys' + #10 +
    'path, launcher, runtime = sys.argv[1:4]' + #10 +
    'state = {"version": None, "components": {}}' + #10 +
    'if os.path.exists(path):' + #10 +
    '    with open(path, encoding="utf-8") as f: state = json.load(f)' + #10 +
    'state.setdefault("components", {})' + #10 +
    'state["components"]["launcher"] = launcher   # the rest (and the version) come with "Download and set up"' + #10 +
    'state["components"]["runtime"] = runtime' + #10 +
    'state["updated"] = datetime.datetime.now().isoformat(timespec="seconds")' + #10 +
    'with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(state, f, indent=2)' + #10 +
    'os.replace(path + ".tmp", path)' + #10;
end;

// The downloads are in the setup's temporary folder: the launcher's folders replace those in app\contrib, the
// runtime the folder runtime (if it changed), and run\installed.json says what is installed - as
// emberkin-install.ps1 does.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Dir, Tmp, Pids, Others, Name, Staging, Target: String;
  FindRec: TFindRec;
  RC: Integer;
begin
  Result := '';
  Dir := ExpandConstant('{app}');
  Tmp := ExpandConstant('{tmp}');
  FindProcesses(Dir, Pids, Others);
  if Others <> '' then
  begin
    Result := ServerRunning(Others, 'then run the setup again.');
    Exit;
  end;
  if Pids <> '' then
  begin
    Result := 'Quit Emberkin via Tools > Quit before running Setup.';
    Exit;
  end;
  if Repair then
  begin
    Result := RefreshRuntime(Dir, Tmp);
    Exit;
  end;
  if ExistingInstall(Dir) then
  begin
    Result := 'The installation changed. Run Setup again.';
    Exit;
  end;

  // Unpacked next to its place first (same drive, so it can be renamed in): a failed unpack leaves the
  // installed launcher as it was. Each folder then goes in by renaming, the old one kept until the new one
  // is in place.
  Staging := Dir + '\app\contrib.new';
  ForceDirectories(Dir + '\app\contrib');
  ForceDirectories(Dir + '\run');
  DelTree(Staging, True, True, True);
  if not Untar(Tmp + '\' + LauncherFile, Staging) then
  begin
    DelTree(Staging, True, True, True);
    Result := 'The launcher could not be unpacked to ' + Dir + '\app.';
    Exit;
  end;
  if FindFirst(Staging + '\contrib\*', FindRec) then
  try
    repeat
      Name := FindRec.Name;
      if (Name <> '.') and (Name <> '..') and (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) then
      begin
        Target := Dir + '\app\contrib\' + Name;
        if not DirExists(Target) and DirExists(Target + '.old') then
        begin
          if not RenameFile(Target + '.old', Target) then
          begin
            Result := 'Could not restore ' + Target + '.';
            Exit;
          end;
        end;
        DelTree(Target + '.old', True, True, True);
        if DirExists(Target) and not RenameFile(Target, Target + '.old') then
        begin
          Result := 'The folder ' + Target + ' could not be replaced - is something still running from it?';
          Exit;
        end;
        if not RenameFile(Staging + '\contrib\' + Name, Target) then
        begin
          RenameFile(Target + '.old', Target);
          Result := 'The new launcher could not be moved to ' + Target + '.';
          Exit;
        end;
        DelTree(Target + '.old', True, True, True);
      end;
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
  DelTree(Staging, True, True, True);

  if NewRuntime then
  begin
    DelTree(Dir + '\runtime.new', True, True, True);
    if not Untar(Tmp + '\' + RuntimeFile, Dir + '\runtime.new') then
    begin
      Result := 'The runtime could not be unpacked.';
      Exit;
    end;
    Target := Dir + '\runtime';
    if not DirExists(Target) and DirExists(Target + '.old') then
    begin
      if not RenameFile(Target + '.old', Target) then
      begin
        Result := 'Could not restore the previous runtime.';
        Exit;
      end;
    end;
    if DirExists(Target) then
    begin
      DelTree(Target + '.old', True, True, True);
      if not RenameFile(Target, Target + '.old') then
      begin
        Result := 'Could not move the existing runtime. Close Emberkin and try again.';
        Exit;
      end;
    end;
    if not RenameFile(Target + '.new', Target) then
    begin
      if DirExists(Target + '.old') then
        RenameFile(Target + '.old', Target);
      Result := 'The new runtime could not be moved into place.';
      Exit;
    end;
  end;

  SaveStringToFile(Tmp + '\record.py', RecordScript, False);
  if not Exec(Dir + '\runtime\python\python.exe', '"' + Tmp + '\record.py" "' + Dir + '\run\installed.json" ' +
              LauncherSha + ' ' + RuntimeSha, Dir, SW_HIDE, ewWaitUntilTerminated, RC) or (RC <> 0) then
  begin
    if NewRuntime and DirExists(Dir + '\runtime.old') then
    begin
      if RenameFile(Dir + '\runtime', Dir + '\runtime.new') then
        RenameFile(Dir + '\runtime.old', Dir + '\runtime');
    end;
    Result := 'run\installed.json could not be written (' + IntToStr(RC) + ').';
    Exit;
  end;
  if NewRuntime then
    DelTree(Dir + '\runtime.old', True, True, True);
end;

// Setup stays per-user. Only the optional host rules need UAC. Never run code
// from the writable install folder elevated. Even the path is passed as numbers
// (PowerShell treats several Unicode characters as quotes). Use stable per-folder
// names for upgrades and uninstall. The desktop shortcut runs pythonw, but the
// admin process hosting join uses python.exe. See also emberkin-install.ps1.
procedure LanFirewall(AddRules: Boolean);
var
  Dir, Marker, Chars, Params, Action: String;
  I, RC: Integer;
  Existing, Started: Boolean;
begin
  Dir := ExpandConstant('{app}');
  Marker := AddBackslash(Dir) + 'run\lan-firewall';
  Existing := FileExists(Marker);
  if AddRules then
  begin
    Action := '$true';
    // Allow cleanup even if only some of the rules were created.
    if not SaveStringToFile(Marker, 'LAN', False) then
    begin
      SuppressibleMsgBox('Could not record the firewall choice. No rules were added.', mbError, MB_OK, IDOK);
      Exit;
    end;
  end
  else
  begin
    if not Existing then
      Exit;
    Action := '$false';
  end;
  Chars := '';
  for I := 1 to Length(Dir) do
  begin
    if I > 1 then
      Chars := Chars + ',';
    Chars := Chars + IntToStr(Ord(Dir[I]));
  end;
  Params := '-NoProfile -NonInteractive -Command "$root = -join [char[]](' + Chars + '); $add = ' + Action + '; ' +
    '$ErrorActionPreference = ''Stop''; ' +
    '$bytes = [Text.Encoding]::Unicode.GetBytes($root.TrimEnd(''\'').ToUpperInvariant()); ' +
    '$id = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($bytes)); ' +
    '$prefix = ''Emberkin-LAN-'' + $id + ''-''; ' +
    '$rules = @{3724=''server\bin\realmd.exe''; 8085=''server\bin\mangosd.exe''; 8092=''runtime\python\python.exe''}; ' +
    '$names = $rules.Keys | ForEach-Object { $prefix + $_ }; ' +
    'Get-NetFirewallRule -PolicyStore PersistentStore | Where-Object { $_.Name -in $names } | Remove-NetFirewallRule; ' +
    'if ($add) { ' +
    'foreach ($port in $rules.Keys) { ' +
    'New-NetFirewallRule -Name ($prefix + $port) -DisplayName (''Emberkin LAN TCP '' + $port + '' - '' + $root)' +
    ' -Direction Inbound -Action Allow -Profile Private -RemoteAddress LocalSubnet' +
    ' -Protocol TCP -LocalPort $port -Program (Join-Path $root $rules[$port]) | Out-Null; ' +
    '} ' +
    '} ' +
    '"';
  Started := ShellExec('runas', ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params,
                       ExpandConstant('{sys}'), SW_HIDE, ewWaitUntilTerminated, RC);
  if not Started or (RC <> 0) then
  begin
    if AddRules and not Started and not Existing then
      DeleteFile(Marker);
    Log('Could not update LAN firewall rules: ' + IntToStr(RC));
    if AddRules then
      SuppressibleMsgBox('The LAN rules may be incomplete. Run Setup again with LAN hosting selected to retry.', mbError, MB_OK, IDOK)
    else
      SuppressibleMsgBox('Check Windows Firewall and remove any remaining "Emberkin LAN TCP" rules for ' + Dir + '.', mbError, MB_OK, IDOK);
  end
  else if not AddRules then
    DeleteFile(Marker);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('lanfirewall') then
    LanFirewall(True);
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
    SuppressibleMsgBox(ServerRunning(Others, 'then uninstall Emberkin.'), mbError, MB_OK, IDOK);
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
  DeleteOwnDir(Dir, 'hd-ground');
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

// after Windows' own "Are you sure ...?": everything, or only the launcher and its runtime
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    LanFirewall(False);
    DeleteEverything := SuppressibleMsgBox('Also delete your characters - with the database, server and map data?' + #13#10#13#10 +
      'With "No" they stay in ' + ExpandConstant('{app}') + ', and a later installation picks up where you left off.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  end;
  if (CurUninstallStep = usPostUninstall) and DeleteEverything then
    DeleteOwn(ExpandConstant('{app}'));
end;
