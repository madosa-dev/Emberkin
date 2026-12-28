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
7. `src/CustomFileMappings.cs`, `src/ModLoader.cs`, launcher options and build configurations (2026-12-25).
   All builds accept `--custom-files <dir>` and carry the marker `EMBERKIN-CUSTOM-FILES-1`. The two special
   custom file builds are retired. Without the option the launcher leaves custom files alone.
   Put UTF-8 lists in `<dir>/mappings/*.txt`, one `fileId;relative/path` per line. For example, `123;hd/123.blp`
   selects `<dir>/files/hd/123.blp`. The first valid entry for each ID wins in filename order. Invalid rows,
   missing files and links are skipped. If the pack is empty or the client lacks any required pattern, the
   game starts without overrides. The required changes are applied together after checking the lookup table
   and code writes. Run `dotnet run --project tests` here to test with temporary files and a simulated client.
8. `src/NameplateDistance.cs`, `src/Patterns/Windows.cs`, `src/Launcher.cs` (2026-12-27): the setting `nameplateMaxDistance`
   may go up to 100 yards. The client allows 41 for expansions but only 20 for classic, in three places. They are
   changed together in the running client, and only if all three look exactly as expected; otherwise the game starts
   with its 20 yards. The default stays 20: the player raises it in the PartyBot addon.
9. `src/ClientWait.cs`, `src/Launcher.cs`, `src/IO/WinMemory.cs`, `src/Misc/NativeWindows.cs` (2026-12-28): under Rosetta 2
   (Wine on an Apple silicon Mac) the launcher pauses 10 ms between two questions for the client's memory while the client
   unpacks itself. Without a pause these questions ended the client; one that still ends there (about 1 in 10) or was
   faster than the launcher is started again, five starts at most. Rosetta is told by the processor's name
   (`VirtualApple`); on Windows and under Proton the launcher asks without a pause as before. On all systems it now stops
   waiting when the client has ended.
10. `src/ModLoader.cs`, `src/Patterns/Windows.cs` (2026-12-28). After a graphics change, `RestartGx` reloads textures
    by reading whole files. In 1.14.2.42597 the short jump at RVA `0x5ADF17` skips the loose file lookup when bit 0
    is clear. A zero displacement lets the client check the same table as on first load. If neither ID nor name
    matches, it still reads from CASC. The launcher includes this fourth change only for a unique match using
    the same table and ID lookup. Otherwise it logs a warning and keeps the original three changes for compatibility.
    The alternate client patterns keep their original behaviour. If any selected site changes before the final
    write, the launcher skips the entire group. Set `CLIENT_DUMP` to a local unpacked 42597 image to test the RVAs.

The release workflow builds it (Native AOT, win-x64, configuration `ReleaseSilentMode`, job `arctium`) into `arctium-win-x64.tar.gz`: the program
and this license. The Emberkin launcher puts it into the client folder on request (page "Einrichtung"), only
when none is there. This is not Arctium's product and Arctium does not support it; their current launcher is at
https://arctium.io.
