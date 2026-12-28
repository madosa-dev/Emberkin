# The native Mac client

Lets the Mac client of WoW Classic **1.14.2.42597** (Apple silicon only, no other build) play on Emberkin's own server.
It works on a game folder that was installed on Windows. `World of Warcraft Classic.app` has to lie in `_classic_era_`; it
is only read. Nothing of Blizzard's is in this folder or in a package of Emberkin.

```
python3 nativeclient.py check   --game DIR                what is there and what is not; "ready": true when it can start;
                                                          --files: with the list of missing
python3 nativeclient.py missing --game DIR                the data files a Mac needs and the folder lacks
python3 nativeclient.py add     --game DIR --from DIR     adds them, from a folder with one file each, named by its key
python3 nativeclient.py recover --game DIR                takes back an addition that was interrupted ("recovery_wanted" in check)
python3 nativeclient.py prepare --game DIR                builds or renews "Emberkin Classic.app" beside the original
python3 nativeclient.py start   --game DIR --data DIR --portal 127.0.0.1:PORT [--proxy 127.0.0.1:PORT ...]
                                [--servers 127.0.0.1:PORT] [--login FILE|-] [--custom-files DIR [--all-files]] [--wait]
```

`--game` is the folder with `.build.info`. `check`, `prepare` and `start` take `--app` if the original lies elsewhere. Python
3.9 or newer. Every command can be repeated and interrupted at any time.

**Answer:** one line of JSON and the exit code: `{"ok": true, ...}` with 0, else `{"ok": false, "code": N, "message": ...}`.

| Code | Meaning | Code | Meaning |
| --- | --- | --- | --- |
| 1 | unexpected | 15 | not Blizzard's unchanged client of this build |
| 2 | wrong arguments (no JSON) | 16 | signing failed (`codesign`: its words) |
| 10 | not a folder of this build | 17 | not ready: `prepare` or `add` first |
| 11 | in use, or Battle.net is running (`programs`) | 18 | not a Mac with Apple silicon |
| 12 | not enough free space (`needed`) | 19 | the client did not start (`client_code`: 71 start file, 72 wrong |
| 13 | game data damaged or unknown, the disk has no | | client, 73 a place in its data, 74 in its code could not be |
| | hard links (`no_links`), or a link lies in the way (`link`) | | changed safely, 75 not decrypted, 76 no sandbox) |
| 14 | files absent or damaged (`absent`, `wrong`), or something | | |
| | that is not ours lies in our place (`in_the_way`) | | |

**`missing`** lists `key`, `size`, `path` (`data/xx/yy/...` below the build's `cdn_path`), and for files in an archive `archive`
and `offset`: the range is `offset` to `offset + size - 1`. `add` checks every file against its key before it changes anything.
If the client was started too early it asks for a repair (`repair_wanted`); `add` then checks all data (about 20 s) and settles it.
`check` and `start` also name a cut off archive or a file that lies in the free space of its archive (`data_problem`).
An addition that was interrupted, or indexes and a table of free space that disagree, are `recovery_wanted`: the folder is not
ready, whatever else it says. `recover`, `add` and `start` settle that first, under the lock and only while nobody uses the
folder. A table that names newer indexes than there are is refused, not repaired.
`add` needs a disk with hard links: APFS has them, exFAT and most network drives do not.

**Links:** the game folder may be reached through a symbolic link, but in it none may lie where something is written: `Data`,
`_classic_era_`, `WTF`, the folder of the logo and so on. Behind it could be another installation, which our lock does not
cover. Every command that writes refuses that before anything else (code 13, `link`). A link in `Interface/AddOns` is fine.

**The copy** is compared at every start with the player's original and Emberkin's own library, file by file, and with its
signature; whatever differs, it is built anew. What the copy says about itself does not count. A library built for tests
(`CFLAGS` for `build.sh`) says so in the file and is refused, and so is one that does not have the digest beside it
(`emberkinpatch.dylib.sha256`): our signature on the copy would make any file look like ours. The copy is built in
`_classic_era_/.emberkin-app`, which has a mark; a folder of that name without it, or something in the place of the copy that
is not one of ours, is never deleted. The proof is read inside that very folder; a link on the way to it proves nothing.

**`start`** writes the portal into `Config.wtf` and the servers into `.build.info`, there in the row of our product and build only:
the rows of other games stay as they are, byte for byte. The original stays as `.build.info.emberkin-original`, written once, whether it names its servers in `CDN Hosts`, in
`CDN Servers` or in both. It then answers as soon as the client is changed in memory and may connect, with its `pid`.
Its files are in `DATA/native-client/<one folder per game folder>`: `home` and `tmp` for the client, and one folder `start-...`
for each start (the last five stay), where `client.log` says what the library did.

**The login text** comes from a file only its owner can read (0600; the caller deletes it) or from the standard input, never
from the command line or the environment. `start` hands it to the library in a 0600 file that is deleted as soon as it is read.
The library gives it to the client once, in memory, in the form Battle.net would; it is never in any settings.

**Own files:** (with `--all-files` a start that could not use all of them is refused with 20 before anything runs)
`--custom-files DIR` names the folder that Emberkin's Arctium takes on Windows: `mappings/*.txt` with lines
`fileId;relative/path`, and `files/`. The client then opens these files in place of its own for those IDs. The rules are the ones
of `CustomFileMappings.cs`: the first line for an ID counts, a line that leads out of `files/`, through a link or to no file is
left out. Nothing here ends a start: if they cannot be used, the client plays without them. The answer says so:
`files` (how many the client has), `files_problem` (why there are none, else null), `files_skipped` (lines left out).

## How it works

- `storage.py` reads the build's own download list and writes one new archive and new index files.
- `app.py` takes the arm64 half of the program, adds one library to load, gives the copy its own bundle identifier
  `emberkin.client.classic` (so its settings are apart from a real installation's) and signs it ad hoc with `/usr/bin/codesign`.
  The voice chat helper is left out.
- `emberkinpatch.c` is that library; its first comment says what it changes and in which order. If one place is not found exactly
  once, or anything about the change fails, the client ends before it can connect. Battle.net's settings (`net.battle`) and folders do not exist for the client,
  and it reaches no address but those of `--portal`, `--proxy` and `--servers`: another program on this computer is as closed
  to it as the internet.
- With own files it changes four more places in the code. Three are the counterparts of what `ModLoader.cs` changes on Windows: opening
  a file by its ID and by its name looks for a file on the disk always, and the function that finds the path for an ID asks our
  table first. The fourth is ours: reading a whole file by its ID looks for one as well, because the client reads its textures anew
  that way after a change of the graphics settings. All four or none: if one is missing, there twice, in use or cannot be written, none stays changed and the client goes
  on without own files. The table cannot be written to once it is made. The paths in it were checked twice (here and in the library)
  and can be opened from inside the sandbox, which lets the client read that folder but neither write to it nor run anything in it.
- The library also closes macOS's sandbox around the client, before its first line of code: network only to these ports on this computer, no
  settings and settings files but its own and macOS's, no folder of Battle.net's, no microphone, camera or browser. macOS
  calls the function (`sandbox_init`) out of date since 10.8 but browsers rely on it. Should a new macOS refuse the profile, the
  client ends with code 76 rather than run without it. What is refused is in macOS's log:
  `log show --last 5m --predicate 'sender == "Sandbox" AND eventMessage CONTAINS "World of Warcraf"'`.
- `build.sh` builds `emberkinpatch.dylib` and its `.sha256` (needs Apple's command line tools; for releases only, players get the file).
- `python3 -m unittest discover -s tests` runs the tests, on Linux too.

Derived from Classic-Launcher (`LICENSE-Classic-Launcher.txt`) and the Arctium Launcher (`LICENSE-Arctium.txt`), both MIT.
