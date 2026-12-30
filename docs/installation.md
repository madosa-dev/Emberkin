# Installation

The short version is in the [README](../README.md#get-started).

## What you need

- a PC with **Windows 10/11** or **Linux**, or a [compatible Mac](#macos) (beta)
- the **WoW client 1.14.2** – you bring it yourself
- the **map data** for the server – the launcher helps you get it
- if you like: an **AI** for your companions to talk with you freely – a Claude or OpenAI key, or a free
  local model through [Ollama](https://ollama.com) or LM Studio

Emberkin brings everything else.

## Linux

Download **[Emberkin-x86_64.AppImage](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-x86_64.AppImage)**, make it executable
(file manager: Properties → "Allow executing file as program", or `chmod +x Emberkin-x86_64.AppImage`) and
start it. On first start it sets up Emberkin in `~/Games/Emberkin` – launcher and runtime (its own Python,
its own MariaDB, umu-launcher) are inside – and adds "Emberkin" to the start menu. Afterwards you can delete
the AppImage or keep using it to start. It needs FUSE, which almost every system has; without it,
`./Emberkin-x86_64.AppImage --appimage-extract-and-run` starts it anyway.

Or in a terminal:

```bash
curl -fsSL https://github.com/madosa-dev/Emberkin/releases/latest/download/emberkin-install.sh | bash
```

The script downloads launcher and runtime from the newest release, verifies the checksums and adds the
start menu entry. Neither way needs system packages or sudo. The window uses your system's GTK/WebKitGTK
where available; otherwise the launcher opens in your browser. For another place than `~/Games/Emberkin`,
put `EMBERKIN_HOME=/path` in front.

Then the launcher guides you through the rest on its **Setup** page:

1. **Download and set up** – server, proxy, addon and a database of its own (a minute or two)
2. **Map data** – download a package or make it from your 1.12.1 client (about an hour)
3. Choose your **client folder** – the launcher sets up the server address, the addon and the Arctium launcher itself
4. Create an **account** ("Accounts" page) and choose it as your game account

Then hit **Play**. Later updates come under Setup → Updates.

## Windows

Download and start **[Emberkin-Setup.exe](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-Setup.exe)**. The setup downloads the launcher
and its runtime (its own Python, its own MariaDB) from the newest release, verifies the checksums and adds
"Emberkin" to the start menu and, if you like, to the desktop – without administrator rights, into
`%USERPROFILE%\Games\Emberkin` or a folder of your choice. The launcher opens as a window of its own in
Microsoft Edge (part of Windows). From there it continues as on Linux, on the **Setup** page.

The setup is not signed, so Windows warns on first start ("Windows protected your PC"):
**More info → Run anyway**. To remove it, go to Settings → Apps → Emberkin; your characters stay unless you
choose otherwise.

Or in PowerShell (start menu → "PowerShell"):

```powershell
irm https://github.com/madosa-dev/Emberkin/releases/latest/download/emberkin-install.ps1 | iex
```

### Hosting a friend on your home network

Only the host needs the optional **Allow hosting** checkbox in Windows Setup. You can run Setup again
to select it. Approve the Windows prompt to allow TCP ports 3724, 8085 and 8092 for Emberkin on your
local subnet on private networks. Approve the prompt again when uninstalling to remove the rules.
Leave the box unchecked if you play solo or join a friend. Never forward these ports on your router.
The rules only apply while Windows treats your network as **Private**: a new Wi-Fi is often set to
*Public*. Check it under Settings → Network & internet → your connection → Network profile type.

For the PowerShell installer, set `$env:EMBERKIN_LAN_FIREWALL = 'add'` before running the command above.
To remove the rules, set it to `'remove'` and rerun the command for the same folder before deleting it.
This only removes the rules.

## macOS

The Mac edition is still a **beta**: Apple has not notarized it, and macOS warns you when you open it for the first time.

You need a Mac with **Apple silicon** and **macOS 26 or later**, an internet connection and a local
drive (APFS recommended). Bring your own **WoW Classic Era 1.14.2.42597** game folder with its
`Data` folder, `.build.info` and `_classic_era_/World of Warcraft Classic.app`, plus the server's
map data. A Windows executable alone won't work. Use a separate copy of the game and quit Battle.net first.

1. Download **[Emberkin-macOS.zip](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-macOS.zip)**.
   Unzip it, move **Emberkin.app** to **Applications** and open it.
2. Apple hasn’t notarized this beta. The usual first-launch dialog says “Apple could not verify
   ‘Emberkin’ is free of malware that may harm your Mac or compromise your privacy.” Of the two
   buttons, **Move to Trash** and **Done**, choose **Done**. If you trust this download, go to
   **System Settings → Privacy & Security**, scroll down to **Open Anyway** beside Emberkin and
   confirm. This option is available for about an hour after you try to open the app.
   **Stop** if macOS says the app “will damage your computer” or “is damaged”, or reports that
   malware was detected. See [Apple’s instructions](https://support.apple.com/en-us/102445).
3. Emberkin downloads the launcher and its own Python and MySQL into
   `~/Library/Application Support/Emberkin`.
4. In **Setup**, install the server, supply your map data and choose the game folder. Follow
   **Mac game files** if anything is missing. Emberkin prepares its own copy of the game app.
   Create a game account under **Accounts** and click **Play**.

Keep the Application Support folder when replacing the app. It contains your world and characters.

## Release files

Under [Releases](https://github.com/madosa-dev/Emberkin/releases) every version comes with a set of files. By hand you need only one:
`Emberkin-Setup.exe` on Windows, `Emberkin-x86_64.AppImage` on Linux (or the command above),
or `Emberkin-macOS.zip` on a supported Mac. Setup,
AppImage and launcher fetch everything else themselves. Each release page tells what is new.

| File | Content | Who downloads it |
|---|---|---|
| `Emberkin-Setup.exe`, `Emberkin-x86_64.AppImage` | the installation for a new Windows or Linux PC | you, once (see above) |
| `emberkin-install.ps1`, `emberkin-install.sh` | the same as a script, for the commands above | the command |
| `manifest.json` | version and checksums of all files | setup, scripts and launcher |
| `launcher.tar.gz` | the launcher shared by all systems | setup and scripts, the launcher on updates |
| `runtime-linux-x64.tar.gz`, `runtime-windows-x64.tar.gz` | its runtime: Python with pymysql and anthropic, MariaDB; on Linux umu-launcher | setup and scripts (the AppImage already has it), the launcher on Linux updates |
| `server-linux-x64.tar.gz`, `server-windows-x64.tar.gz` | world and login server, extractors for the map data | launcher |
| `proxy-linux-x64.tar.gz`, `proxy-windows-x64.tar.gz` | translates between the 1.14.2 client and the 1.12 server | launcher |
| `addon.tar.gz` | the Emberkin Companions addon for the client | launcher |
| `Emberkin-macOS.zip` | the Mac app (beta) | you, once |
| `runtime-macos-arm64.tar.gz`, `server-macos-arm64.tar.gz`, `proxy-macos-arm64.tar.gz` | Python, MySQL, server and proxy for Apple silicon | Mac app and launcher |
| `mysql-….tar.gz` | matching MySQL source for Mac releases | anyone interested |
| `arctium-win-x64.tar.gz` | the Arctium WoW Launcher, built from Arctium's MIT source, with license | launcher, when it is missing in the client folder |
| `sql.tar.gz`, `worlddb.sql.gz` | database changes and the world database for a new installation | launcher |
| `source-….tar.gz` | the source code of this state: server (GPL-2.0), proxy and addon (GPL-3.0) | whoever wants to read it |

GitHub attaches "Source code (zip/tar.gz)" to every release by itself. It holds only this page, not the game.

On an update the launcher downloads only the parts that changed, backs up your characters first and applies
database changes itself.

## Stable or beta

The launcher normally follows the **stable** releases. If you installed Emberkin on a Mac before 0.14.0, it follows the beta
channel until you switch it. Under **Settings → Updates** you can switch to the **beta** channel:
then it also takes the betas (pre-releases named like `0.12.0-beta.1`), which bring new features earlier and can
have bugs. Report what you find with **Tools → Report a bug** in the launcher.

Switching back to stable is possible at any time, but nothing older is installed – database changes only go
forward. You keep your beta until a stable release overtakes it, and from then on you follow the stable releases
again.
