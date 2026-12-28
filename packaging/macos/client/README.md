# The native Mac client

Lets the Mac client of WoW Classic **1.14.2.42597** (Apple silicon only, no other build) play on Emberkin's own server.
It works on a game folder that was installed on Windows. `World of Warcraft Classic.app` has to lie in `_classic_era_`; it
is only read. Nothing of Blizzard's is in this folder or in a package of Emberkin.

```
python3 nativeclient.py check   --game DIR                what is there and what is not; "ready": true when it can start
python3 nativeclient.py missing --game DIR                the data files a Mac needs and the folder lacks
python3 nativeclient.py add     --game DIR --from DIR     adds them, from a folder with one file each, named by its key
python3 nativeclient.py prepare --game DIR                builds or renews "Emberkin Classic.app" beside the original
python3 nativeclient.py start   --game DIR --data DIR --portal 127.0.0.1:PORT [--servers 127.0.0.1:PORT] [--login FILE|-] [--wait]
```

`--game` is the folder with `.build.info`. `check`, `prepare` and `start` take `--app` if the original lies elsewhere. Python
3.9 or newer. Adding files requires a volume with hard links (such as APFS). Every command can be repeated and interrupted at any time.

**Answer:** one line of JSON and the exit code: `{"ok": true, ...}` with 0, else `{"ok": false, "code": N, "message": ...}`.

| Code | Meaning | Code | Meaning |
| --- | --- | --- | --- |
| 1 | unexpected | 15 | not Blizzard's unchanged client of this build |
| 2 | wrong arguments (no JSON) | 16 | signing failed (`codesign`: its words) |
| 10 | not a folder of this build | 17 | not ready: `prepare` or `add` first |
| 11 | in use, or Battle.net is running (`programs`) | 18 | not a Mac with Apple silicon |
| 12 | not enough free space (`needed`) | 19 | the client did not start (`client_code`: 71 start file, 72 wrong |
| 13 | game data damaged or unknown | | client, 73 a place in its data, 74 in its code was not found |
| 14 | files absent or damaged (`absent`, `wrong`) | | exactly once, 75 not decrypted) |

**`missing`** lists `key`, `size`, `path` (`data/xx/yy/...` below the build's `cdn_path`), and for files in an archive `archive`
and `offset`: the range is `offset` to `offset + size - 1`. `add` checks every file against its key before it changes anything.
If the client was started too early it asks for a repair (`repair_wanted`); `add` then checks all data (about 20 s) and settles it.

**`start`** writes the portal into `Config.wtf` and the servers into `.build.info` (the original stays as
`.build.info.emberkin-original`), then answers as soon as the client is changed in memory and may connect, with its `pid`.
Its files are in `DATA/native-client`: `client.log` says what the library did.

**The login text** comes from a file only its owner can read (0600; the caller deletes it) or from the standard input, never
from the command line or the environment. `start` hands it to the library in a 0600 file that is deleted as soon as it is read.
The library gives it to the client once, in memory, in the form Battle.net would; it is never in any settings.

## How it works

- `storage.py` reads the build's own download list and writes one new archive and new index files.
- `app.py` takes the arm64 half of the program, adds one library to load, gives the copy its own bundle identifier
  `emberkin.client.classic` (so its settings are apart from a real installation's) and signs it ad hoc with `/usr/bin/codesign`.
  The voice chat helper is left out.
- `emberkinpatch.c` is that library; its first comment says what it changes and in which order. If one place is not found exactly
  once, the client ends before it can connect. Battle.net's settings (`net.battle`) and folders do not exist for the client,
  and it reaches no address but those of `--portal` and `--servers`.
- `build.sh` builds `emberkinpatch.dylib` (needs Apple's command line tools; for releases only, players get the file).
- `python3 -m unittest discover -s tests` runs the tests, on Linux too.

Derived from Classic-Launcher (`LICENSE-Classic-Launcher.txt`) and the Arctium Launcher (`LICENSE-Arctium.txt`), both MIT.
