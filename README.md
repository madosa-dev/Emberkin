# Emberkin

**Solo durch die alte Welt – mit Begleitern, die mitdenken.**

Emberkin ist ein Einzelspieler-Server für World of Warcraft Classic (Server 1.12, Client 1.14.2) mit
KI-Begleitern: Sie kämpfen mit dir, übernehmen deine Quests, sammeln, handeln, reden mit dir (auf Wunsch
über Claude) und warten am Lagerfeuer, wenn du offline bist. Dazu gehört ein Launcher, der Server,
Datenbank, Updates und den Spielstart übernimmt.

Dieses Repository enthält die **Releases** und den Launcher. Entwickelt wird in den Code-Repositories;
jedes Release bringt den Quellcode genau seines Stands mit (siehe Lizenz).

## Was du brauchst

- einen eigenen **World-of-Warcraft-Client 1.14.2.42597** (nicht enthalten)
- den **Arctium WoW Launcher** im Client-Ordner (verbindet den Client mit eigenen Servern)
- **Linux** (Windows folgt): MariaDB oder MySQL, `umu-launcher` mit Proton
- **Kartendaten** für den Server (nicht enthalten): entweder ein Paket von einer Adresse, die du
  bekommen hast, oder selbst erzeugt aus einem eigenen 1.12.1-Client – beides macht der Launcher
  auf der Seite „Einrichtung“

## Installation (Linux)

```bash
curl -fsSL https://github.com/madosa-dev/Emberkin/releases/latest/download/emberkin-install.sh | bash
```

Das Skript prüft dein System, bietet fehlende Pakete an (MariaDB, umu-launcher, GTK/WebKitGTK –
installiert wird nur nach Rückfrage), lädt den Launcher aus dem neuesten Release, legt eine eigene
Python-Umgebung an und einen Eintrag „Emberkin“ im Startmenü. Installiert wird nach `~/Games/Emberkin`
(anderer Ort: `EMBERKIN_HOME=/pfad` davor setzen).

Danach führt dich der Launcher auf der Seite **Einrichtung** durch den Rest:

1. **Herunterladen und einrichten** – Server, Proxy, Addon und eine eigene Datenbank (ein, zwei Minuten)
2. **Kartendaten** – ein Paket laden oder aus deinem 1.12.1-Client erzeugen (etwa eine Stunde)
3. **Client-Ordner** wählen – Server-Adresse und Addon trägt der Launcher selbst ein
4. **Konto** anlegen (Seite „Konten“) und als Spielkonto wählen

Dann **Spielen**. Updates holst du später unter Einrichtung → Updates.

## Releases

Unter [Releases](../../releases) liegt je Version:

| Datei | Inhalt |
|---|---|
| `manifest.json` | Version, Prüfsummen, was jeder Teil braucht – das liest der Launcher |
| `server-linux-x64.tar.gz` | Welt- und Login-Server, Extraktoren für die Kartendaten |
| `proxy-linux-x64.tar.gz` | übersetzt zwischen dem 1.14.2-Client und dem 1.12-Server |
| `addon.tar.gz` | das PartyBot-Addon für den Client |
| `launcher.tar.gz` | der Launcher |
| `sql.tar.gz`, `worlddb.sql.gz` | Datenbank-Änderungen und die Welt-Datenbank für eine Neuinstallation |
| `source-*.tar.gz` | der Quellcode dieses Stands (GPL) |
| `emberkin-install.sh` | die Installation für einen neuen Linux-PC (siehe oben) |

Der Launcher lädt bei einem Update nur die Teile, die sich geändert haben, sichert vorher deine
Charaktere und spielt Datenbank-Änderungen selbst ein.

## Herkunft und Dank

Emberkin steht auf den Schultern anderer Projekte – danke an alle, die daran gearbeitet haben.

**Der Code, aus dem Emberkin gebaut ist**

| Projekt | Was es beiträgt | Lizenz |
|---|---|---|
| [vMaNGOS](https://github.com/vmangos/core) | der Vanilla-Server (1.12), die Grundlage von allem | GPL-2.0 |
| EternityCore von papercranedev-steve ([öffentlicher Stand](https://github.com/Garebearius/EternityCore)) | der Einzelspieler-Fork von vMaNGOS mit den KI-Begleitern (PartyBots), auf dem Emberkin aufbaut | GPL-2.0 |
| PartyBot von papercranedev-steve | das Begleiter-Addon für den 1.14.2-Client | – |
| [HermesProxy](https://github.com/WowLegacyCore/HermesProxy) | übersetzt zwischen dem modernen Client und dem alten Server | GPL-3.0 |
| [HermesProxy von Xian55](https://github.com/Xian55/HermesProxy) und EternalProxy von papercranedev-steve | die Weiterentwicklung des Proxys, auf der Emberkins Proxy beruht | GPL-3.0 |

Emberkins eigene Arbeit an diesen drei Teilen liegt in eigenen Repositories (Server, Addon, Proxy);
jedes Release enthält ihren vollständigen Quellcode auf genau seinem Stand (`source-*.tar.gz`).

**Werkzeuge, die Emberkin benutzt** (nicht enthalten, du installierst sie selbst)

- [Arctium WoW Launcher](https://arctium.io) – verbindet den Client mit eigenen Servern
- [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) mit
  [Proton](https://github.com/ValveSoftware/Proton) bzw. [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom) –
  starten den Windows-Client unter Linux
- [MariaDB](https://mariadb.org) oder [MySQL](https://www.mysql.com) – die Datenbank
- [Claude](https://www.anthropic.com/claude) von Anthropic – lässt die Begleiter auf Wunsch frei antworten
  (eigener Zugang nötig)

**Im Launcher enthalten**

- [URW++ Core 35 Fonts](https://github.com/ArtifexSoftware/urw-base35-fonts): URW Bookman und P052
  (AGPL-3.0 mit Font-Ausnahme)

## Lizenz

Server und Proxy stehen wie ihre Vorlagen unter GPL-2.0 bzw. GPL-3.0; der Quellcode jedes Releases liegt
dem Release bei. World of Warcraft ist eine Marke von Blizzard Entertainment. Emberkin steht in
keiner Verbindung zu Blizzard und enthält keine Spieldateien.
