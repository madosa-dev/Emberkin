# Arctium WoW Launcher – Emberkin's build

The 1.14.2 client needs this launcher to connect to a server of its own: it starts `WowClassic.exe` and replaces
the certificate bundle, the keys and the login portal in the running client, so that it talks to the local server
(developer mode only for local and private addresses, e.g. 127.0.0.1 and 192.168.x.x).

**Source.** Arctium's open source launcher (MIT, Copyright (c) 2021-2023 Arctium, see `LICENSE`). Arctium took the
project closed source on 2023-09-30 and later removed the repository `Arctium/WoW-Launcher`; its README (`README.md`
here) says that the license of the already published sources is not affected. This folder is the last published
state as uploaded to https://github.com/Worlgun/WoW-Launcher (commit d3bf9caed8c31e6b7c0a6b45daf0054f333dffdc,
2024-10-09; archived by Software Heritage), unchanged except:

1. `src/Program.cs`: the notice "THIS LAUNCHER IS DISCONTINUED" that ended the program after five seconds is removed.
2. `src/Arctium.WoW.Launcher.csproj`: `System.CommandLine` pinned to `2.0.0-beta4.22272.1` (the API this source is
   written for; `2.0.0-*` now resolves to a later, incompatible version).
3. `src/Launcher.cs`: for the legacy certificate clients (1.14.2 among them) the static auth seed is taken from the
   signature modulus again, as in the launcher's earlier versions. The last state took it from the crypto modulus,
   which gives another seed than the 179D3DC3235629D07113A9B3867F97A7 its own comment names and servers expect:
   logging in ended with WOW51900319 right after the password.
4. `src/Misc/LauncherLogin.cs`, `src/LaunchOptions.cs`, `src/Program.cs`: the option `--launcher-login <text>` (2026-12-17).
   It writes `WEB_TOKEN` (DPAPI with the client's entropy) and `GAME_ACCOUNT` into the key the launcher already
   patches the client's `-launcherlogin` to (`…\Custom Game Server Dev\Battle.net\Launch Options\WoW`) and starts the
   client with `-launcherlogin`: the Emberkin launcher logs the player in with a one-time token, the client goes
   straight to the character list. Without the option the values are removed. The program carries the text
   `EMBERKIN-LAUNCHER-LOGIN-1`, by which the Emberkin launcher tells this build from older ones.
5. `src/IO/WinMemory.cs` (2026-12-18): the two "Press any key to exit" waits only wait when there is a console.
   The release workflow builds the configuration `ReleaseSilentMode` (already in the project: `OutputType`
   `WinExe`), so no terminal window opens next to the game, under Windows nor under Wine/Proton.
6. `src/Arctium.WoW.Launcher.csproj` (2026-12-24): target .NET 11 for Windows x64, keeping the beta4 command-line
   API. Use the SDK's `StackTraceSupport` and `OptimizationPreference` settings and leave reflection scanning on
   when trimming Native AOT metadata. The Windows API calls use system DLLs. The launcher checks the server
   certificate as a TLS client and stores the login token with Windows DPAPI as before.

The release workflow builds it (Native AOT, win-x64, configuration `ReleaseSilentMode`, job `arctium`) into `arctium-win-x64.tar.gz`: the program
and this license. The Emberkin launcher puts it into the client folder on request (page "Einrichtung"), only
when none is there. This is not Arctium's product and Arctium does not support it; their current launcher is at
https://arctium.io.
