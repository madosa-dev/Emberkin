<p align="center">
  <img src="docs/images/emberkin-banner.png" alt="Emberkin – Solo in the old world, with companions who think for themselves" width="100%">
</p>

<p align="center">
  <a href="https://github.com/madosa-dev/Emberkin/releases/latest"><img src="https://img.shields.io/github/v/release/madosa-dev/Emberkin?label=release&color=e8742a" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20%7C%20Linux-3b4256" alt="Windows 10/11 and Linux">
  <img src="https://img.shields.io/badge/WoW%20Classic-1.12%20server%20%C2%B7%201.14.2%20client-3b4256" alt="Server 1.12, client 1.14.2">
  <a href="#built-with-ai"><img src="https://img.shields.io/badge/built%20with-AI-e8742a" alt="Built with AI"></a>
  <a href="https://discord.gg/sqDpCDNNpD"><img src="https://img.shields.io/badge/Discord-join%20us-5865F2?logo=discord&logoColor=white" alt="Join us on Discord"></a>
</p>

**Emberkin is World of Warcraft Classic for one – with companions who feel like real players.** Invite the
adventurers you meet into your group: they fight at your side, do your quests with you, lead you through
dungeons, talk with you and wait at the campfire while you are offline. One launcher runs the whole server
for you, on your own PC.

<p align="center">
  <img src="docs/images/launcher-home.png" alt="The Emberkin launcher: four companions wait at the campfire below the castle, in the gear you gave them" width="100%">
</p>

## Get started

1. **Download** – Windows 10/11: **[Emberkin-Setup.exe](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-Setup.exe)** ·
   Linux: **[Emberkin-x86_64.AppImage](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-x86_64.AppImage)**
2. **Set up** – the launcher's **Setup** page installs server and database, gets the map data and finds your
   client. You bring your own WoW client 1.14.2.
3. **Play** – one click takes you straight to your character list.

Questions, ideas or a good story about your companions? **[Join us on Discord](https://discord.gg/sqDpCDNNpD)**.

No administrator rights, no system packages. Details, terminal commands and the unsigned-setup warning on
Windows: **[Installation](docs/installation.md)**.

## What to expect

- **Companions with a mind of their own** – each with a personality you hear in every line. Affection grows
  with every fight and unlocks trust: gear swaps, bag sorting, portals, crafting. Give orders in plain chat
  ("stay", "follow", "trade me"), or connect an AI – Claude, OpenAI, or a free model on your own PC (Ollama,
  LM Studio) – and they understand anything you say and act on it, take tactics mid-fight, keep standing
  orders, remember what you went through and offer help on their own.
- **Combat with a plan** – roles by talents and gear, real threat, interrupts, crowd control that holds, planned
  pulls and a retreat before it all goes wrong.
- **Dungeons, led for you** – the tank walks the way to every boss, opens the doors and knows the special
  fights, from Deadmines to Stratholme and Dire Maul. At the end you get a report of the run.
- **Any race, any class** – undead paladin, orc mage, human hunter: keep the original pairs, add six new ones or
  open them all.
- **Raids and friends** – turn your party into a raid and fill it with mercenaries, or invite up to four friends into
  your world over your home network.
- **Loot that finds you** – a wish list that tells you when your item drops, Ember Marks to spend, and one look at who
  in your team an item would help most.
- **Quests together** – share a quest and they take it; quest drops for everyone who needs them; the map shows
  what your companions still need and where they can turn in.
- **“Spread out!”** – send your companions out to clear the area while you quest: first what your quests need, then the
  rest. They come back when you are in danger.
- **Your pace** – pick a play style (Original, Relaxed, Fast) or set experience, loot, gold, professions, reputation and
  affinity yourself.
- **Your world in one file** – save characters, companions and memories, and load them on another PC, Linux or Windows.
- **A world that does not feel empty** – helpers for bank, auction house, mail and trainers, supplies that
  refill themselves.
- **The PartyBot addon** – a guide that explains everything, a window for each companion with gear, bags, talents and quests, team bags next to
  your own and a green arrow on every upgrade.
- **A launcher that does the work** – server, updates and backups with one click, best graphics settings for
  your PC, direct login, English and German.

All of it in detail: **[Features](docs/features.md)** · What changed lately: **[Releases](https://github.com/madosa-dev/Emberkin/releases)**

<details>
<summary><b>More screenshots</b></summary>
<br>
<p align="center">
  <img src="docs/images/launcher-armory.png" alt="The armory: an undead paladin, all equipped gear and the tooltip of an axe" width="100%">
</p>
<table>
  <tr>
    <td width="50%"><img src="docs/images/launcher-server.png" alt="Launcher, Server page: database, login server, world server, proxy and AI chat with state and memory"></td>
    <td width="50%"><img src="docs/images/launcher-client.png" alt="Launcher, Client page: best settings, Proton version, GameMode, MangoHud and the game's settings"></td>
  </tr>
  <tr>
    <td><img src="docs/images/launcher-settings.png" alt="Launcher, Settings page: play styles and sliders for experience, loot, gold, professions, reputation and affinity"></td>
    <td><img src="docs/images/launcher-setup.png" alt="Launcher, Setup page: client folder, Arctium, server address, addon, umu-run, Proton and Wine prefix checked"></td>
  </tr>
</table>
</details>

## Built with AI

Emberkin is developed **AI-driven**, and we say so openly. Most of the code, texts and pictures are written by
[Claude](https://www.anthropic.com/claude), Anthropic's AI, working as a coding agent. A human maintainer
decides what gets built, reviews the changes and plays the game.

AI-written does not mean untested:

- **Played before it ships** – changes are tried out in the game before they go into a release; bugs found
  while playing are fixed and checked again.
- **Automated checks** – tests for the launcher, a UI test harness that renders the addon's windows in all
  three languages, and a check that every text is translated.
- **Clean builds** – server, proxy and installers are built from source on GitHub Actions for Linux and
  Windows; the setup is tried on a Windows test machine, and every release file is checked against its
  checksum after upload.

The companions' in-game conversations are a separate thing: they use an AI only if you set one up in the
launcher – your own Claude or OpenAI key, or a free local model. Without one they speak with fixed lines.

Found something odd? **[Report a bug](https://github.com/madosa-dev/Emberkin/issues/new?template=bug.yml)** (in the
launcher: Tools → Report a bug, which packs the logs for you) or
**[suggest a feature](https://github.com/madosa-dev/Emberkin/issues/new?template=feature.yml)**.

## Credits and license

Emberkin builds on [vMaNGOS](https://github.com/vmangos/core), EternityCore and PartyBot by papercranedev-steve,
[HermesProxy](https://github.com/WowLegacyCore/HermesProxy) and its further development by
[Xian55](https://github.com/Xian55/HermesProxy) – thank you. The full list, with everything Emberkin ships and
uses: **[Credits](docs/credits.md)**.

Server and proxy are under GPL-2.0 and GPL-3.0 like their originals; every release carries its complete source
code. World of Warcraft is a trademark of Blizzard Entertainment. Emberkin is not affiliated with Blizzard and
contains no game files.
