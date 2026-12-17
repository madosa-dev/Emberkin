<p align="center">
  <img src="docs/images/emberkin-banner.svg" alt="Emberkin – Solo in the old world, with companions who think for themselves" width="100%">
</p>

Emberkin is a single-player server for World of Warcraft Classic (server 1.12, client 1.14.2). You play alone,
but never lonely: your companions fight at your side, take on your quests, lead you through dungeons, talk with
you and wait at the campfire while you are offline. A launcher of its own takes care of the server, the
database, updates and starting the game.

<p align="center">
  <img src="docs/images/launcher-home.png" alt="The Emberkin launcher: Shadowshield, Bloodbane and Gromarash wait at the campfire" width="100%">
</p>

**Download:** Windows 10/11 → **[Emberkin-Setup.exe](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-Setup.exe)**, Linux →
**[Emberkin-x86_64.AppImage](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-x86_64.AppImage)**. One file, start it, and the launcher does the
rest – details under [Installation (Windows)](#installation-windows) and
[Installation (Linux)](#installation-linux). You bring your own WoW client 1.14.2.

This repository holds the **releases** and the launcher packaging. Development happens in the code
repositories; every release carries the source code of exactly its state (see License).

## What Emberkin offers

### Companions with a mind of their own

- You meet adventurers out in the world and invite them into your group. After travelling together for a
  while they ask whether they may stay for good, and later even whether they should move into your
  character list.
- Every companion has a way of their own: chatty, taciturn, easygoing, homely, tinkerer or collector. You
  hear it in every line they say.
- Affection grows with every fight and every quest. It unlocks trust (swapping gear, sorting bags,
  summoning, portals, crafting on request) and brings traits such as *Night Owl*, *Collector* or
  *Last Stand*.
- They talk with you in group chat and in whispers. They know their gear, bags, gold and quests with
  progress, and answer with clickable item links. With your own access to Claude they answer freely instead
  of with fixed lines.
- Short orders in group chat or whispers are carried out at once, even without Claude: "stay", "follow",
  "come here", "leave the group for 30 minutes", "share the quest …" or "trade me".
- They speak up on their own: when a fight gets tight, when they like your new armor, when the gold for the
  flight runs short.
- While you are offline they practice their profession or gather in the wild. Once per game day they send
  you a parcel by mail.
- One click on **Summon Companions** brings the whole group to you, wherever they are.

### Combat with a plan

- Roles sort themselves out by talents and gear: tank, healer, damage.
- Companions read the server's real threat, mark targets, interrupt spells and hold enemies with Polymorph,
  Sap or traps without breaking the crowd control by accident.
- Pulls are planned: ready check, pulls around a corner, patrols in view, area damage when it pays off, and a
  retreat before everything falls apart.
- Healers pick spell and rank by the damage that really comes in and by the mana the fight still needs.
  Melee stand behind the target, ranged spread out.
- They look out for you: a beast you want to tame as a hunter stays alive; as a stealthed rogue you get your
  opener; a camp you sneak around stays undisturbed.
- Hunter and warlock pets fight along, hold back on pulls and travel with the group.

### Dungeons

- The tank leads the group along precomputed paths to the bosses, opens doors by key, lever or
  conversation, and asks you at forks.
- Checked through: Ragefire Chasm, The Deadmines, Wailing Caverns, Shadowfang Keep, Blackfathom Deeps,
  The Stockade, Gnomeregan, Razorfen Kraul, Scarlet Monastery, Razorfen Downs, Zul'Farrak and Maraudon.
- Tactics of their own for bosses with special mechanics, such as Edwin VanCleef, Mekgineer Thermaplugg,
  Mograine and Whitemane, the pyramid event in Zul'Farrak and Darkmaster Gandling.

### Quests

- Share a quest and your companions accept it. If their quest log is full, they make room by turning in
  quests you have already completed.
- They collect their quest items with you: quest drops fall for everyone in the group who needs them, or
  for nobody. Rogues pick pockets for what their quest asks for, and companions follow you on class quests –
  also at the matching quest giver of another capital.
- The world map shows your companions' objectives with icons for kill, loot and use, and a "?" where a
  companion can turn a quest in.
- Abandon a quest and your companions tell you who else has it, and drop it too if you like.

### Life in the world

- Helpers for everything that is tedious alone: bank, auction house (fully stocked), repairs, mail, flight
  points, class and profession trainers, a crafter and a looter.
- A shop for gold, professions that grow with your companions, and supplies that refill themselves:
  ammunition for hunters, food and water from the mage.
- Experience, gold and rested rates are set in the launcher.

### In the client: the PartyBot addon

A window for each companion with gear, bags, bank, talents and quests, a conversation window with clickable
answers, a threat meter and group portraits.

- **Team bags** next to your own: with some affection you may look into your companions' bags, later move
  items too. One button sorts their bags and merges stacks.
- **Better gear at a glance:** a green arrow marks items in your bags that are better for your class and role
  than what you wear. The tooltip names the gain, also for quest rewards, loot and links.

### The launcher

<table>
  <tr>
    <td width="50%"><img src="docs/images/launcher-server.png" alt="Launcher, Server page: database, login server, world server, proxy and Claude chat with state and memory"></td>
    <td width="50%"><img src="docs/images/launcher-client.png" alt="Launcher, Client page: best settings, Proton version, GameMode, MangoHud and the game's settings"></td>
  </tr>
  <tr>
    <td>Server, database and proxy start with one click; state and logs at a glance.</td>
    <td>Pick Proton, GameMode and MangoHud; "Best settings" looks at your PC and suggests fitting graphics values.</td>
  </tr>
  <tr>
    <td><img src="docs/images/launcher-settings.png" alt="Launcher, Settings page: rates for experience, gold and rest"></td>
    <td><img src="docs/images/launcher-setup.png" alt="Launcher, Setup page: client folder, Arctium, server address, addon, umu-run, Proton and Wine prefix checked"></td>
  </tr>
  <tr>
    <td>Rates for experience, gold and rest, and the pace of your companions.</td>
    <td>Setup checks everything and repairs what is missing: client, addon, map data, database.</td>
  </tr>
</table>

**Play** logs you straight in to your character list – no login screen, no password to type. On top of
that: create accounts, switch addons on and off, load map data or make it from your own 1.12.1 client, and
updates that download only the changed parts and back up your characters first. The launcher speaks English
and German.

## What you need

- a PC with **Windows 10/11** or **Linux**
- the **WoW client 1.14.2** – you bring it yourself
- the **map data** for the server – the launcher helps you get it
- if you like: a **Claude key**, so your companions talk with you freely

Emberkin brings everything else.

## Installation (Linux)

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

## Installation (Windows)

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

## Releases

Under [Releases](../../releases) every version comes with a set of files. By hand you need only one:
`Emberkin-Setup.exe` on Windows, `Emberkin-x86_64.AppImage` on Linux (or the command above). Setup,
AppImage and launcher fetch everything else themselves. Each release page tells what is new.

| File | Content | Who downloads it |
|---|---|---|
| `Emberkin-Setup.exe`, `Emberkin-x86_64.AppImage` | the installation for a new Windows or Linux PC | you, once (see above) |
| `emberkin-install.ps1`, `emberkin-install.sh` | the same as a script, for the commands above | the command |
| `manifest.json` | version and checksums of all files | setup, scripts and launcher |
| `launcher.tar.gz` | the launcher (the same for both systems) | setup and scripts, the launcher on updates |
| `runtime-linux-x64.tar.gz`, `runtime-windows-x64.tar.gz` | its runtime: Python with pymysql and anthropic, MariaDB; on Linux umu-launcher | setup and scripts (the AppImage already has it), the launcher on Linux updates |
| `server-linux-x64.tar.gz`, `server-windows-x64.tar.gz` | world and login server, extractors for the map data | launcher |
| `proxy-linux-x64.tar.gz`, `proxy-windows-x64.tar.gz` | translates between the 1.14.2 client and the 1.12 server | launcher |
| `addon.tar.gz` | the PartyBot addon for the client | launcher |
| `arctium-win-x64.tar.gz` | the Arctium WoW Launcher, built from Arctium's MIT source, with license | launcher, when it is missing in the client folder |
| `sql.tar.gz`, `worlddb.sql.gz` | database changes and the world database for a new installation | launcher |
| `source-….tar.gz` | the source code of this state (GPL): server, proxy and addon | whoever wants to read it |

GitHub attaches "Source code (zip/tar.gz)" to every release by itself. It holds only this page, not the game.

On an update the launcher downloads only the parts that changed, backs up your characters first and applies
database changes itself.

## Credits

Emberkin stands on the shoulders of other projects – thanks to everyone who worked on them.

**The code Emberkin is built from**

| Project | What it contributes | License |
|---|---|---|
| [vMaNGOS](https://github.com/vmangos/core) | the vanilla server (1.12), the foundation of everything | GPL-2.0 |
| EternityCore by papercranedev-steve ([public state](https://github.com/Garebearius/EternityCore)) | the single-player fork of vMaNGOS with the AI companions (PartyBots) that Emberkin builds on | GPL-2.0 |
| PartyBot by papercranedev-steve | the companion addon for the 1.14.2 client | – |
| [HermesProxy](https://github.com/WowLegacyCore/HermesProxy) | translates between the modern client and the old server | GPL-3.0 |
| [HermesProxy by Xian55](https://github.com/Xian55/HermesProxy) and EternalProxy by papercranedev-steve | the further development of the proxy that Emberkin's proxy is based on | GPL-3.0 |

Emberkin's own work on these three parts lives in repositories of its own (server, addon, proxy); every
release contains their complete source code at exactly its state (`source-*.tar.gz`).

**Tools Emberkin uses** (not included)

- [Arctium WoW Launcher](https://arctium.io) – connects the client to custom servers. Emberkin builds it from Arctium's
  last MIT source (`third_party/arctium-wow-launcher`, origin and changes in `EMBERKIN.md`) and puts it into the
  client folder on request; Arctium itself does not support this version
- [Proton](https://github.com/ValveSoftware/Proton) or [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom) –
  runs the Windows client on Linux; umu-launcher downloads it by itself on the first game start
- [Claude](https://www.anthropic.com/claude) by Anthropic – lets companions answer freely if you like
  (your own access needed)

**Shipped** (unchanged, with their licenses)

| What | For | License | Source |
|---|---|---|---|
| CPython 3.13 from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) with [PyMySQL](https://github.com/PyMySQL/PyMySQL) and the [Anthropic SDK](https://github.com/anthropics/anthropic-sdk-python) | launcher (runtime) | PSF; PyMySQL and SDK MIT | [cpython](https://github.com/python/cpython) |
| [MariaDB Server](https://mariadb.org) 11.8 | the database (runtime) | GPL-2.0 | [mariadb/server](https://github.com/MariaDB/server) |
| [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) 1.4 | starts the client with Proton (runtime) | GPL-3.0 | [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) |
| [MariaDB Connector/C](https://github.com/mariadb-corporation/mariadb-connector-c), [OpenSSL 3](https://www.openssl.org), [zlib](https://zlib.net) and libstdc++ from Ubuntu 24.04 | the server's libraries | LGPL-2.1, Apache-2.0, zlib, GPL with runtime exception | [Ubuntu packages](https://packages.ubuntu.com/noble/) |
| [.NET runtime](https://github.com/dotnet/runtime) | included in the proxy | MIT | [dotnet/runtime](https://github.com/dotnet/runtime) |
| [Noto Sans](https://github.com/notofonts/latin-greek-cyrillic) | the launcher's text font (subset to Latin) | OFL-1.1 | [notofonts](https://github.com/notofonts/latin-greek-cyrillic) |
| [URW++ Core 35 Fonts](https://github.com/ArtifexSoftware/urw-base35-fonts): URW Bookman and P052 | the launcher's headings and tagline | AGPL-3.0 with font exception | [urw-base35-fonts](https://github.com/ArtifexSoftware/urw-base35-fonts) |

Which versions exactly a release contains is listed in its `manifest.json` and in `runtime/NOTICE`.

## License

Server and proxy are, like their originals, under GPL-2.0 and GPL-3.0; each release comes with its source
code. World of Warcraft is a trademark of Blizzard Entertainment. Emberkin is not affiliated with Blizzard
and contains no game files.
