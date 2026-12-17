<p align="center">
  <img src="docs/images/emberkin-banner.svg" alt="Emberkin – Solo durch die alte Welt, mit Begleitern, die mitdenken" width="100%">
</p>

Emberkin ist ein Einzelspieler-Server für World of Warcraft Classic (Server 1.12, Client 1.14.2). Du spielst
allein, aber nicht einsam: Deine Begleiter kämpfen mit dir, übernehmen deine Quests, führen dich durch
Dungeons, reden mit dir und warten am Lagerfeuer, wenn du offline bist. Ein eigener Launcher kümmert sich um
Server, Datenbank, Updates und den Spielstart.

<p align="center">
  <img src="docs/images/launcher-home.png" alt="Der Emberkin-Launcher: Shadowshield, Bloodbane und Gromarash warten am Lagerfeuer" width="100%">
</p>

**Herunterladen:** Windows 10/11 → **[Emberkin-Setup.exe](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-Setup.exe)**, Linux →
**[Emberkin-x86_64.AppImage](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-x86_64.AppImage)**. Eine Datei, starten, den Rest erledigt der
Launcher – Einzelheiten unter [Installation (Windows)](#installation-windows) und
[Installation (Linux)](#installation-linux). Den WoW-Client 1.14.2 bringst du selbst mit.

Dieses Repository enthält die **Releases** und den Launcher. Entwickelt wird in den Code-Repositories;
jedes Release bringt den Quellcode genau seines Stands mit (siehe Lizenz).

## Was Emberkin bietet

### Begleiter mit eigenem Kopf

- Du triffst Abenteurer in der Welt und lädst sie in deine Gruppe ein. Nach einer Weile gemeinsamer
  Reise fragen sie, ob sie dauerhaft bleiben dürfen, und später sogar, ob sie in deine Charakterliste
  wechseln sollen.
- Jeder Begleiter hat seine Art: gesprächig, wortkarg, bequem, häuslich, Bastler oder Sammler. Das hört
  man an jedem Satz, den er sagt.
- Zuneigung wächst mit jedem Kampf und jeder Quest. Sie schaltet Vertrauen frei (Ausrüstung tauschen,
  Taschen ordnen, Beschwören, Portale, Herstellen auf Wunsch) und bringt Eigenschaften wie *Nachteule*,
  *Sammler* oder *Letztes Gefecht*.
- Sie reden mit dir im Gruppenchat und im Flüstern. Sie kennen ihre Ausrüstung, Taschen, ihr Gold und
  ihre Quests samt Fortschritt und antworten mit anklickbaren Gegenstands-Links. Mit einem eigenen Zugang
  zu Claude antworten sie frei statt mit festen Sätzen.
- Kurze Ansagen im Gruppenchat oder Flüstern führen sie sofort aus, auch ohne Claude: „bleib“, „folge“,
  „komm her“, „verlass die Gruppe für 30 Minuten“, „teil mir die Quest …“ oder „handel mich an“.
- Sie melden sich von selbst: wenn ein Kampf eng wird, wenn ihnen deine neue Rüstung gefällt, wenn das
  Geld für den Flug nicht reicht.
- Während du offline bist, üben sie ihren Beruf oder sammeln in der Wildnis. Einmal am Spieltag schicken
  sie dir ein Paket mit der Post.

### Kampf mit Plan

- Rollen verteilen sich von selbst nach Talenten und Ausrüstung: Tank, Heiler, Schaden.
- Die Begleiter lesen die echte Bedrohung des Servers, legen Ziele fest, unterbrechen Zauber und halten
  Gegner mit Schaf, Kopfnuss oder Falle fest, ohne die Kontrolle versehentlich zu brechen.
- Pulls werden geplant: Bereitschaftscheck, Pulls aus der Deckung, Patrouillen im Blick, Flächenschaden,
  wenn er sich lohnt, und Rückzug, bevor alles kippt.
- Heiler wählen Zauber und Rang nach dem Schaden, der wirklich ankommt, und nach dem Mana, das der Kampf
  noch braucht. Nahkämpfer stehen im Rücken, Fernkämpfer verteilen sich.
- Sie achten auf dich: Ein Tier, das du als Jäger zähmen willst, bleibt am Leben; als getarnter Schurke
  bekommst du deinen Eröffnungsschlag; ein Lager, um das du einen Bogen machst, bleibt in Ruhe.
- Begleiter-Tiere von Jägern und Hexenmeistern kämpfen mit, halten sich bei Pulls zurück und reisen mit.

### Dungeons

- Der Tank führt die Gruppe auf vorberechneten Wegen zu den Bossen, öffnet Türen per Schlüssel, Hebel
  oder Gespräch und fragt dich an Abzweigungen.
- Durchgesehen sind Ragefire Chasm, The Deadmines, Wailing Caverns, Shadowfang Keep, Blackfathom Deeps,
  The Stockade, Gnomeregan, Razorfen Kraul, Scarlet Monastery, Razorfen Downs, Zul'Farrak und Maraudon.
- Eigene Taktiken für Bosse mit besonderen Mechaniken, etwa Edwin VanCleef, Mekgineer Thermaplugg,
  Mograine und Whitemane, das Pyramiden-Ereignis in Zul'Farrak und Darkmaster Gandling.

### Quests

- Teilst du eine Quest, nehmen die Begleiter sie an. Ist ihr Questlog voll, machen sie Platz und geben
  dafür Quests ab, die du schon abgeschlossen hast.
- Sie sammeln ihre Questgegenstände mit dir, auch einmalige Beute, stehlen als Schurken aus Taschen,
  was ihre Quest verlangt, und begleiten dich bei Klassenquests.
- Brichst du eine Quest ab, sagen dir die Begleiter, wer sie auch hat, und geben sie auf Wunsch mit ab.

### Leben in der Welt

- Helfer für alles, was allein mühsam ist: Bank, Auktionshaus (mit vollem Angebot), Reparatur, Post,
  Flugpunkte, Lehrer für Klasse und Beruf, ein Handwerker und ein Plünderer.
- Ein Laden gegen Gold, Berufe, die mit den Begleitern wachsen, und Vorräte, die sich selbst auffüllen:
  Munition für Jäger, Essen und Wasser vom Magier.
- Erfahrung, Gold und Erholung stellst du im Launcher ein.

### Im Client: das PartyBot-Addon

Ein eigenes Fenster für jeden Begleiter mit Ausrüstung, Taschen, Bank, Talenten und Quests, ein
Gesprächsfenster mit Antworten zum Anklicken, eine Bedrohungsanzeige und Gruppenporträts.

- **Team-Taschen** neben deinen eigenen: Ab etwas Zuneigung darfst du in die Taschen deiner Begleiter
  schauen, später auch Gegenstände verschieben. Ein Knopf ordnet ihre Taschen und fasst Stapel zusammen.
- **Bessere Ausrüstung auf einen Blick:** Ein grüner Pfeil markiert Gegenstände in deinen Taschen, die für
  deine Klasse und Rolle besser sind als das, was du trägst. Der Tooltip nennt den Gewinn, auch bei
  Questbelohnungen, Beute und Links.

### Der Launcher

<table>
  <tr>
    <td width="50%"><img src="docs/images/launcher-server.png" alt="Launcher, Seite Server: Datenbank, Login-Server, Weltserver, Proxy und Claude-Chat mit Zustand und Speicher"></td>
    <td width="50%"><img src="docs/images/launcher-client.png" alt="Launcher, Seite Client: optimale Einstellungen, Proton-Version, GameMode, MangoHud und die Einstellungen des Spiels"></td>
  </tr>
  <tr>
    <td>Server, Datenbank und Proxy starten mit einem Klick; Zustand und Protokolle auf einen Blick.</td>
    <td>Proton, GameMode und MangoHud wählen; „Optimale Einstellungen“ prüft deinen PC und schlägt passende Grafikwerte vor.</td>
  </tr>
  <tr>
    <td><img src="docs/images/launcher-settings.png" alt="Launcher, Seite Einstellungen: Raten für Erfahrung, Gold und Erholung"></td>
    <td><img src="docs/images/launcher-setup.png" alt="Launcher, Seite Einrichtung: Client-Ordner, Arctium, Server-Adresse, Addon, umu-run, Proton und Wine-Prefix geprüft"></td>
  </tr>
  <tr>
    <td>Raten für Erfahrung, Gold und Erholung und das Tempo der Begleiter.</td>
    <td>Die Einrichtung prüft alles und repariert, was fehlt: Client, Addon, Kartendaten, Datenbank.</td>
  </tr>
</table>

Dazu Konten anlegen, Addons ein- und ausschalten, Kartendaten laden oder aus einem eigenen 1.12.1-Client
erzeugen und Updates, die nur geänderte Teile laden und vorher deine Charaktere sichern.

## Was du brauchst

- einen PC mit **Windows 10/11** oder **Linux**
- den **WoW-Client 1.14.2** – den bringst du selbst mit
- die **Kartendaten** für den Server – der Launcher hilft dir, sie zu bekommen
- wer möchte: einen **Claude-Schlüssel**, damit deine Begleiter frei mit dir reden

Alles andere bringt Emberkin mit.

## Installation (Linux)

**[Emberkin-x86_64.AppImage](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-x86_64.AppImage)** herunterladen, ausführbar machen
(Dateimanager: Eigenschaften → „Als Programm ausführen“, oder `chmod +x Emberkin-x86_64.AppImage`) und
starten. Beim ersten Start richtet es Emberkin in `~/Games/Emberkin` ein – Launcher und Laufzeit (eigenes
Python, eigene MariaDB, umu-launcher) stecken darin – und legt „Emberkin“ ins Startmenü. Danach kannst du
das AppImage löschen oder weiter zum Starten benutzen. Es braucht FUSE, das fast jedes System mitbringt;
fehlt es, startet `./Emberkin-x86_64.AppImage --appimage-extract-and-run` es ohne.

Oder im Terminal:

```bash
curl -fsSL https://github.com/madosa-dev/Emberkin/releases/latest/download/emberkin-install.sh | bash
```

Das Skript lädt Launcher und Laufzeit aus dem neuesten Release, prüft die Prüfsummen und legt den
Startmenü-Eintrag an. Beide Wege kommen ohne Systempakete und ohne sudo aus. Das Fenster nutzt GTK/WebKitGTK
deines Systems, wo es sie gibt, sonst öffnet sich der Launcher im Browser. Anderer Ort als
`~/Games/Emberkin`: `EMBERKIN_HOME=/pfad` davor setzen.

Danach führt dich der Launcher auf der Seite **Einrichtung** durch den Rest:

1. **Herunterladen und einrichten** – Server, Proxy, Addon und eine eigene Datenbank (ein, zwei Minuten)
2. **Kartendaten** – ein Paket laden oder aus deinem 1.12.1-Client erzeugen (etwa eine Stunde)
3. **Client-Ordner** wählen – Server-Adresse, Addon und den Arctium-Launcher richtet der Launcher selbst ein
4. **Konto** anlegen (Seite „Konten“) und als Spielkonto wählen

Dann **Spielen**. Updates holst du später unter Einrichtung → Updates.

## Installation (Windows)

**[Emberkin-Setup.exe](https://github.com/madosa-dev/Emberkin/releases/latest/download/Emberkin-Setup.exe)** herunterladen und starten. Das Setup lädt den Launcher
und seine Laufzeit (eigenes Python, eigene MariaDB) aus dem neuesten Release, prüft die Prüfsummen und legt
„Emberkin“ ins Startmenü und auf Wunsch auf den Desktop – ohne Administratorrechte, nach
`%USERPROFILE%\Games\Emberkin` oder in einen Ordner deiner Wahl. Der Launcher öffnet sich als eigenes Fenster
in Microsoft Edge (gehört zu Windows). Danach geht es wie unter Linux auf der Seite **Einrichtung** weiter.

Das Setup ist nicht signiert, deshalb warnt Windows beim ersten Start („Der Computer wurde durch Windows
geschützt“): **Weitere Informationen → Trotzdem ausführen**. Entfernen geht unter Einstellungen → Apps →
Emberkin; deine Charaktere bleiben dabei erhalten, wenn du es nicht anders wählst.

Oder in einer PowerShell (Startmenü → „PowerShell“):

```powershell
irm https://github.com/madosa-dev/Emberkin/releases/latest/download/emberkin-install.ps1 | iex
```

## Releases

Unter [Releases](../../releases) liegt je Version eine Reihe von Dateien. Von Hand brauchst du nur eine:
`Emberkin-Setup.exe` unter Windows, `Emberkin-x86_64.AppImage` unter Linux (oder den Befehl oben). Alles
andere holen Setup, AppImage und Launcher selbst.

| Datei | Inhalt | Wer sie lädt |
|---|---|---|
| `Emberkin-Setup.exe`, `Emberkin-x86_64.AppImage` | die Installation für einen neuen Windows- bzw. Linux-PC | du, einmal (siehe oben) |
| `emberkin-install.ps1`, `emberkin-install.sh` | dasselbe als Skript, für die Befehle oben | der Befehl |
| `manifest.json` | Version und Prüfsummen aller Dateien | Setup, Skripte und Launcher |
| `launcher.tar.gz` | der Launcher (für beide Systeme derselbe) | Setup und Skripte, bei Updates der Launcher |
| `runtime-linux-x64.tar.gz`, `runtime-windows-x64.tar.gz` | seine Laufzeit: Python mit pymysql und anthropic, MariaDB; unter Linux umu-launcher | Setup und Skripte (im AppImage steckt sie schon), unter Linux bei Updates der Launcher |
| `server-linux-x64.tar.gz`, `server-windows-x64.tar.gz` | Welt- und Login-Server, Extraktoren für die Kartendaten | Launcher |
| `proxy-linux-x64.tar.gz`, `proxy-windows-x64.tar.gz` | übersetzt zwischen dem 1.14.2-Client und dem 1.12-Server | Launcher |
| `addon.tar.gz` | das PartyBot-Addon für den Client | Launcher |
| `arctium-win-x64.tar.gz` | der Arctium WoW Launcher, aus Arctiums MIT-Quellcode gebaut, mit Lizenz | Launcher, wenn er im Client-Ordner fehlt |
| `sql.tar.gz`, `worlddb.sql.gz` | Datenbank-Änderungen und die Welt-Datenbank für eine Neuinstallation | Launcher |
| `source-….tar.gz` | der Quellcode dieses Stands (GPL): Server, Proxy und Addon | wer ihn lesen möchte |

„Source code (zip/tar.gz)“ hängt GitHub an jedes Release selbst an. Es enthält nur diese Seite, nicht das Spiel.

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

**Werkzeuge, die Emberkin benutzt** (nicht enthalten)

- [Arctium WoW Launcher](https://arctium.io) – verbindet den Client mit eigenen Servern. Emberkin baut ihn aus Arctiums
  letztem MIT-Quellcode (`third_party/arctium-wow-launcher`, Herkunft und Änderungen in `EMBERKIN.md`) und legt ihn
  auf Wunsch in den Client-Ordner; Arctium selbst unterstützt diese Fassung nicht
- [Proton](https://github.com/ValveSoftware/Proton) bzw. [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom) –
  startet den Windows-Client unter Linux; umu-launcher lädt es beim ersten Spielstart selbst
- [Claude](https://www.anthropic.com/claude) von Anthropic – lässt die Begleiter auf Wunsch frei antworten
  (eigener Zugang nötig)

**Mitgeliefert** (unverändert, mit ihren Lizenzen)

| Was | Wofür | Lizenz | Quellcode |
|---|---|---|---|
| CPython 3.13 aus [python-build-standalone](https://github.com/astral-sh/python-build-standalone) mit [PyMySQL](https://github.com/PyMySQL/PyMySQL) und dem [Anthropic-SDK](https://github.com/anthropics/anthropic-sdk-python) | Launcher (Laufzeit) | PSF; PyMySQL und SDK MIT | [cpython](https://github.com/python/cpython) |
| [MariaDB Server](https://mariadb.org) 11.8 | die Datenbank (Laufzeit) | GPL-2.0 | [mariadb/server](https://github.com/MariaDB/server) |
| [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) 1.4 | startet den Client mit Proton (Laufzeit) | GPL-3.0 | [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) |
| [MariaDB Connector/C](https://github.com/mariadb-corporation/mariadb-connector-c), [OpenSSL 3](https://www.openssl.org), [zlib](https://zlib.net) und libstdc++ aus Ubuntu 24.04 | Bibliotheken des Servers | LGPL-2.1, Apache-2.0, zlib, GPL mit Laufzeit-Ausnahme | [Ubuntu-Pakete](https://packages.ubuntu.com/noble/) |
| [.NET-Laufzeit](https://github.com/dotnet/runtime) | im Proxy enthalten | MIT | [dotnet/runtime](https://github.com/dotnet/runtime) |
| [URW++ Core 35 Fonts](https://github.com/ArtifexSoftware/urw-base35-fonts): URW Bookman und P052 | Schrift des Launchers | AGPL-3.0 mit Font-Ausnahme | [urw-base35-fonts](https://github.com/ArtifexSoftware/urw-base35-fonts) |

Welche Versionen genau in einem Release stecken, steht in seiner `manifest.json` und in `runtime/NOTICE`.

## Lizenz

Server und Proxy stehen wie ihre Vorlagen unter GPL-2.0 bzw. GPL-3.0; der Quellcode jedes Releases liegt
dem Release bei. World of Warcraft ist eine Marke von Blizzard Entertainment. Emberkin steht in
keiner Verbindung zu Blizzard und enthält keine Spieldateien.
