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

Der Launcher lädt bei einem Update nur die Teile, die sich geändert haben, sichert vorher deine
Charaktere und spielt Datenbank-Änderungen selbst ein.

## Lizenz

Emberkin baut auf [vMaNGOS](https://github.com/vmangos/core) (GPL-2.0) und
[HermesProxy](https://github.com/WowLegacyCore/HermesProxy) (GPL-3.0) auf; der Quellcode jedes Releases
liegt dem Release bei. World of Warcraft ist eine Marke von Blizzard Entertainment. Emberkin steht in
keiner Verbindung zu Blizzard und enthält keine Spieldateien.
