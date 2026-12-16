**Welche Datei brauche ich?** Keine von Hand. Führ den Befehl oben aus, oder lade nur den Installer:
unter Linux `emberkin-install.sh` (starten mit `bash emberkin-install.sh`), unter Windows
`emberkin-install.ps1` (Rechtsklick → „Mit PowerShell ausführen“). Alle anderen Dateien holen der Installer und der Launcher
selbst, bei Updates nur die geänderten.

<details>
<summary>Was die Dateien unten sind</summary>

| Datei | Inhalt | Wer sie lädt |
|---|---|---|
| `emberkin-install.sh`, `emberkin-install.ps1` | die Installation für einen neuen Linux- bzw. Windows-PC | du, einmal |
| `manifest.json` | Version und Prüfsummen aller Teile | Installer und Launcher |
| `launcher.tar.gz`, `runtime-linux-x64.tar.gz` / `runtime-windows-x64.tar.gz` | der Launcher und seine Laufzeit (Python, MariaDB; unter Linux umu-launcher) | Installer, bei Updates der Launcher |
| `server-…-x64.tar.gz`, `proxy-…-x64.tar.gz`, `addon.tar.gz` | Server, Proxy (je für Linux und Windows) und das PartyBot-Addon | Launcher |
| `sql.tar.gz`, `worlddb.sql.gz` | Datenbank-Änderungen und die Welt-Datenbank | Launcher |
| `source-….tar.gz` | der Quellcode dieses Stands (GPL) | wer ihn lesen möchte |
| „Source code (zip/tar.gz)“ | hängt GitHub selbst an: nur README und Werkzeuge dieser Seite, nicht das Spiel | niemand |

</details>
