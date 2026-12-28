# Emberkin for Apple silicon

On a Mac with the Command Line Tools and the macOS 26 SDK or newer, run
`./build.sh`. The output is `build/Emberkin.app` and `build/Emberkin.zip`.
The script signs the finished app ad hoc, then extracts and checks the ZIP.
The ZIP keeps the sealed bundle intact and avoids launching from a mounted
read-only volume. It confers no Gatekeeper approval.

Run `./test.sh` for the offline Swift tests. The script uses Python 3's standard
library to create small tar fixtures. The application uses Apple's frameworks
and the system libarchive. It needs no system Python.

## Release contract

Publish the companion EternityCore change before offering the app. It adds
a challenge response to the Mac service, serializes startup, and keeps the bound
address when configuration changes. The app takes the newest stable GitHub
release of madosa-dev/Emberkin. If its manifest verifies but has no complete
Mac edition, it takes the highest version among all published releases and
pre-releases with a manifest.json, ordered as in updater.py. That manifest's
version must match the tag. A beta installation gets the beta channel in its
launcher.json, so that setup finds the other Mac packages. Every manifest needs
its exact signed bytes and a detached hex Ed25519 signature. Keep the public key in sync with updater.py. The app requires
all three macos-arm64 entries and checks the minimum version in the server's
`macos` field and any higher component requirement. Only runtime and launcher
are bootstrapped. Setup owns the other packages and database.

The default data folder is `~/Library/Application Support/Emberkin`. A chosen
local parent gets an Emberkin subdirectory. Keep its absolute path short
enough for the MySQL socket (103 UTF-8 bytes including `/mysql/run/mysqld.sock`).
The installer requires 3 GB free for bootstrap. Additional space is needed
for maps, databases and saves. A missing custom installation is an error.
The installer's private sibling directory `.emberkin-bootstrap-v1` is temporary.
Activation is a single rename on the same volume. A normal subsequent start
needs no release request from the native app. The page can check for updates.

## Local integration

`./build.sh development` makes a separate app under `build/dev`. Run its
executable with TEST_HOME set to an absolute, disposable path, TEST_SOURCE
to a loopback HTTP directory at 127.0.0.1 (its files are the stable release,
releases.json is the list, `<tag>/` holds the others), and TEST_PUBLIC_KEY to the hex
public half of a temporary key. TEST_CONFIG optionally names a launcher.json
fixture copied into a fresh installation. Set its updates.dir to a local
directory of versioned signed releases. Use the same test public key in the
fixture launcher's updater.py. Give the fixture independent database, server
and proxy ports before starting anything. These options are compiled out
of the distribution build. Never distribute the development app.

Quit normally before replacing the entire app by hand. Keep player data
outside the signed bundle. There is no native self-updater or login item.

## Logout, restart and shutdown

macOS sends the app a quit event that names the reason, and waits for the
answer. The app then has the service stop the world and the database first,
even with somebody in the world, and asks nothing. The logout goes on only
when the service answers that both have ended (`"session": "ended"`), or when
no service, world or database is there. When saving takes longer than the
service waits (40 s, answer `"session": "saving"`), when an update or similar
runs, or when no clear answer comes, the app calls the logout off and says why.
The world goes on saving, then the database closes, and the next logout goes
through. A world that still runs 3 minutes after it was told to end
(`"hung": true`, and `world_hung` in the service's state) may never end: the app
then asks once, and again at the next logout, whether to keep waiting (default)
or to force it. Only that answer kills the world's own process (`"force": true`);
the database then closes as always and the service stays (`"session": "stopped"`).
If the service has died, the app starts it to stop what it left.
A world left running without the window is stopped by the service itself:
it listens to loginwindow's notifications and starts to stop at the point of
no return (EternityCore `mac_session.py`), and it too ends the database only
after the world. How long macOS then waits is not in our hands. A shutdown
that posts none, like `shutdown` in a terminal, ends all programs at once, and
the last changes in the world may be lost.
