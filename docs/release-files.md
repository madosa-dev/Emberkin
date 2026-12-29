**Which file do I need?** Just one: `Emberkin-Setup.exe` on Windows, `Emberkin-x86_64.AppImage` on
Linux – or one of the commands above. Setup, AppImage and launcher fetch all other files themselves, and on
updates only the changed ones.

<details>
<summary>What the files below are</summary>

| File | Content | Who downloads it |
|---|---|---|
| `Emberkin-Setup.exe`, `Emberkin-x86_64.AppImage` | the installation for a new Windows or Linux PC | you, once |
| `emberkin-install.ps1`, `emberkin-install.sh` | the same as a script (the commands above; the `.ps1` also via right-click → "Run with PowerShell") | the command |
| `manifest.json` | version and checksums of all parts | installers and launcher |
| `launcher.tar.gz`, `runtime-linux-x64.tar.gz` / `runtime-windows-x64.tar.gz` | the launcher and its runtime (Python, MariaDB; on Linux umu-launcher) | installers, the launcher on updates |
| `server-…-x64.tar.gz`, `proxy-…-x64.tar.gz`, `addon.tar.gz` | server, proxy (each for Linux and Windows) and the PartyBot addon | launcher |
| `arctium-win-x64.tar.gz` | the Arctium WoW Launcher, built from Arctium's MIT source | launcher |
| `sql.tar.gz`, `worlddb.sql.gz` | database changes and the world database | launcher |
| `source-….tar.gz` | the source code of this state (GPL) | whoever wants to read it |
| "Source code (zip/tar.gz)" | attached by GitHub itself: only the README and tools of this page, not the game | nobody |

</details>

<!-- macos -->
**On a Mac**, download only `Emberkin-macOS.zip`. Unzip it and move Emberkin to Applications.
Bring your own Classic Era 1.14.2.42597 Mac client and map data. The Mac client helper is part of
`launcher.tar.gz`. The app downloads that archive and the runtime on first launch.
