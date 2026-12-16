**Welche Datei brauche ich?** Nur eine: `Emberkin-Setup.exe` unter Windows, `Emberkin-x86_64.AppImage`
unter Linux – oder einen der Befehle oben. Alle anderen Dateien holen Setup, AppImage und Launcher selbst,
bei Updates nur die geänderten.

<details>
<summary>Was die Dateien unten sind</summary>

| Datei | Inhalt | Wer sie lädt |
|---|---|---|
| `Emberkin-Setup.exe`, `Emberkin-x86_64.AppImage` | die Installation für einen neuen Windows- bzw. Linux-PC | du, einmal |
| `emberkin-install.ps1`, `emberkin-install.sh` | dasselbe als Skript (die Befehle oben; die `.ps1` auch per Rechtsklick → „Mit PowerShell ausführen“) | der Befehl |
| `manifest.json` | Version und Prüfsummen aller Teile | Installer und Launcher |
| `launcher.tar.gz`, `runtime-linux-x64.tar.gz` / `runtime-windows-x64.tar.gz` | der Launcher und seine Laufzeit (Python, MariaDB; unter Linux umu-launcher) | Installer, bei Updates der Launcher |
| `server-…-x64.tar.gz`, `proxy-…-x64.tar.gz`, `addon.tar.gz` | Server, Proxy (je für Linux und Windows) und das PartyBot-Addon | Launcher |
| `sql.tar.gz`, `worlddb.sql.gz` | Datenbank-Änderungen und die Welt-Datenbank | Launcher |
| `source-….tar.gz` | der Quellcode dieses Stands (GPL) | wer ihn lesen möchte |
| „Source code (zip/tar.gz)“ | hängt GitHub selbst an: nur README und Werkzeuge dieser Seite, nicht das Spiel | niemand |

</details>
