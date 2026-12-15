**Welche Datei brauche ich?** Keine von Hand. Führ den Befehl oben aus, oder lade nur `emberkin-install.sh`
und starte es mit `bash emberkin-install.sh`. Alle anderen Dateien holen der Installer und der Launcher
selbst, bei Updates nur die geänderten.

<details>
<summary>Was die Dateien unten sind</summary>

| Datei | Inhalt | Wer sie lädt |
|---|---|---|
| `emberkin-install.sh` | die Installation für einen neuen Linux-PC | du, einmal |
| `manifest.json` | Version und Prüfsummen aller Teile | Installer und Launcher |
| `launcher.tar.gz`, `runtime-linux-x64.tar.gz` | der Launcher und seine Laufzeit (Python, MariaDB, umu-launcher) | Installer, bei Updates der Launcher |
| `server-linux-x64.tar.gz`, `proxy-linux-x64.tar.gz`, `addon.tar.gz` | Server, Proxy und das PartyBot-Addon | Launcher |
| `sql.tar.gz`, `worlddb.sql.gz` | Datenbank-Änderungen und die Welt-Datenbank | Launcher |
| `source-….tar.gz` | der Quellcode dieses Stands (GPL) | wer ihn lesen möchte |
| „Source code (zip/tar.gz)“ | hängt GitHub selbst an: nur README und Werkzeuge dieser Seite, nicht das Spiel | niemand |

</details>
