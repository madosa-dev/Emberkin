#!/usr/bin/env python3
"""The native Mac client of WoW Classic 1.14.2.42597 for Emberkin's launcher (README.md).

  nativeclient.py check   --game DIR                    what is there and what is not
  nativeclient.py missing --game DIR                    the data files a Mac needs and the folder lacks
  nativeclient.py add     --game DIR --from DIR         puts those files into the game data
  nativeclient.py recover --game DIR                    takes back an addition that was interrupted (add and start do it too)
  nativeclient.py prepare --game DIR                    builds or renews Emberkin's copy of the client
  nativeclient.py start   --game DIR --data DIR ...     starts it, with --login FILE (or -) into the player's account

Every command prints one JSON object: {"ok": true, ...} with exit code 0, or {"ok": false, "code": N, "message": ...}
with exit code N."""

import argparse
import contextlib
import hashlib
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

import app
import storage
from common import (BUILD, FILES, FLAVOR, IN_USE, NOT_READY, NOT_STARTED, OWN_FILES, WRONG_MAC, ClientError, locked, own_folder, programs_in, read,
                    refuse_if_used, refuse_links, write_atomic)

NOBODY = "127.0.0.1:9"              # the client's version and CDN requests: no program answers there
KEEP = 5                            # folders of the last starts, for their logs
MOST_FILES, LONGEST_PATH = 4096, 259        # own files, as in emberkinpatch.c
ORDERS = 1 << 20                    # what the library reads of its orders
HERE = os.path.dirname(os.path.abspath(__file__))


def need_mac():
    if sys.platform != "darwin" or subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"], capture_output=True,
                                                  text=True, check=False).stdout.strip() != "1":
        raise ClientError(WRONG_MAC, "The native client needs a Mac with Apple silicon.")


def address(text):
    """Only the local proxy and local data server may receive the client's requests."""
    m = re.fullmatch(r"127\.0\.0\.1:([0-9]{1,5})", text)
    if not m or not 0 < int(m[1]) < 65536:
        raise argparse.ArgumentTypeError("an address on 127.0.0.1 with a valid port is needed")
    return text


# ------------------------------------------------------------------ own files (--custom-files)
def _mapped(files, row):
    """(ID, path below `files`) of one line "ID;relative/path". ValueError or OSError when it cannot be used: no link on the way
    and no name that Windows would read as another one, so that a folder means the same on every system."""
    number, _, path = (part.strip() for part in row.partition(";"))
    if not re.fullmatch(r"[1-9][0-9]{0,9}", number) or int(number) > 0x7FFFFFFF:
        raise ValueError("not a file ID")
    parts, full = re.split(r"[/\\]", path), files
    for i, part in enumerate(parts, 1):
        if not part or part[-1] in ". " or re.search(r'[\x00-\x1f\x7f:;*?"<>|\ufffd]', part):
            raise ValueError("not a path below the folder")
        full = os.path.join(full, part)
        mode = os.lstat(full).st_mode
        if not (stat.S_ISREG(mode) if i == len(parts) else stat.S_ISDIR(mode)):
            raise ValueError("a link, or not a file")
    if len(os.fsencode(full)) > LONGEST_PATH:
        raise ValueError("the path is too long")
    return int(number), "/".join(parts)


def custom_files(folder, *apart):
    """The own files of a folder with mappings/*.txt and files/, as Emberkin's Arctium takes it on Windows (CustomFileMappings.cs):
    ({"folder": ..., "names": {ID: path}} or None, why not, the number of lines left out). The first line for an ID counts. The
    client may write nothing into files/, so nothing of `apart` may lie in it. Never raises: the game starts without them."""
    names, skipped = {}, 0
    try:
        root = os.path.realpath(folder)
        files, mappings = os.path.join(root, "files"), os.path.join(root, "mappings")
        if not all(stat.S_ISDIR(os.lstat(p).st_mode) for p in (files, mappings)):
            return None, "files or mappings is not a folder", 0
        if re.search(r'[\x00-\x1f\x7f"\\]', files) or any((os.path.realpath(p) + "/").lower().startswith(files.lower() + "/") for p in apart):
            return None, "the folder cannot be used for own files", 0
        for name in sorted(n for n in os.listdir(mappings) if n.endswith(".txt")):
            try:
                with open(os.open(os.path.join(mappings, name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), encoding="utf-8-sig", errors="replace") as f:
                    rows = [row for row in f.read(ORDERS).splitlines() if row.strip()]
            except OSError:
                skipped += 1
                continue
            for row in rows:
                try:
                    number, path = _mapped(files, row)
                    if str(number) in names:
                        raise ValueError("a second line for this ID")
                    names[str(number)] = path
                except (OSError, ValueError):
                    skipped += 1
    except (OSError, ValueError):
        return None, "the folder cannot be read", 0
    if not names or len(names) > MOST_FILES:
        return None, "no own files" if not names else "too many own files", skipped
    return {"folder": files, "names": names}, None, skipped


# ------------------------------------------------------------------ the commands
def check(args):
    need_mac()
    row = storage.game_row(args.game)
    data = storage.Storage(args.game)
    gone, repair, damage = storage.missing(args.game, data), storage.repair_wanted(data), storage.data_problem(data)
    original, copy = app.paths(args.game, args.app)
    problem = app.original_problem(original)
    recovery = storage.recovery_wanted(data)
    try:
        up_to_date = problem is None and app.difference(copy, original, app.our_library(args.library)) is None
    except ClientError:
        up_to_date = False
    state = "ready" if up_to_date else "old" if os.path.lexists(copy) else "none"
    size = sum(f["size"] for f in gone)
    return {"ready": state == "ready" and not gone and not repair and not damage and not recovery, "build": row["Version"], "original": original, "original_problem": problem,
            "copy": copy, "copy_state": state, "missing": len(gone), "missing_bytes": size, "repair_wanted": repair, "data_problem": damage, "recovery_wanted": recovery,
            "free_bytes": shutil.disk_usage(args.game).free, "used_by": programs_in(args.game), **({"files": gone} if args.files else {})}


def missing(args):
    row, gone = storage.game_row(args.game), storage.missing(args.game)
    return {"build": row["Version"], "cdn_path": row.get("CDN Path", ""), "count": len(gone), "bytes": sum(f["size"] for f in gone),
            "files": gone}


def add(args):
    return storage.add(args.game, args.source)


def recover(args):
    storage.game_row(args.game)
    with locked(args.game):
        refuse_if_used(args.game)
        return {"recovered": storage.settle(storage.Storage(args.game))}


def prepare(args):
    need_mac()
    storage.game_row(args.game)
    return app.prepare(args.game, args.library, args.app)


def login_text(source):
    """The login text from a file only its owner can read, or from the standard input: never from the command line."""
    if source == "-":
        text = sys.stdin.read(1025)
    else:
        with open(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), encoding="utf-8") as f:
            if stat.S_IMODE(os.fstat(f.fileno()).st_mode) & 0o077:
                raise ClientError(FILES, "The login file must be readable by its owner only (0600).")
            text = f.read(1025)
    text = text.rstrip("\r\n")
    if not text or len(text.encode()) > 1023 or "\0" in text:
        raise ClientError(FILES, "The login text is empty or too long.")
    return text


def set_portal(game, portal):
    """The server's address in the game's own settings (WTF/Config.wtf), every other line stays."""
    refuse_links(game)
    path = os.path.join(game, FLAVOR, "WTF", "Config.wtf")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = read(path) if os.path.exists(path) else b""
    line = b'SET portal "%s"' % portal.encode()
    lines = [x for x in old.splitlines() if not re.match(rb"\s*SET\s+portal\s", x, re.I)]
    if old.splitlines().count(line) == 1 and len(lines) == len(old.splitlines()) - 1:
        return
    end = b"\r\n" if b"\r\n" in old else b"\n"
    write_atomic(path, end.join([line, *lines]) + end, path + ".emberkin-new")


def _status(path):
    try:
        return json.loads(read(path))
    except (OSError, ValueError):
        return None


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def start(args):
    need_mac()
    storage.game_row(args.game)
    # Keep other commands out until the client is visible to the running-program check.
    with locked(args.game):
        return _start_locked(args)


def _start_folder(data, game):
    """(HOME for the client, its folder for temporary files, a new folder for this start). Each game folder has its own, so
    that two of them share neither state nor logs; a start's folder is read by nobody else and never used again."""
    os.makedirs(data, exist_ok=True)
    mine = own_folder(os.path.join(os.path.realpath(data), "native-client"))
    mine = own_folder(os.path.join(mine, hashlib.sha256(os.fsencode(os.path.realpath(game))).hexdigest()[:16]))
    old = [os.path.join(mine, n) for n in os.listdir(mine) if n.startswith("start-")]
    old = sorted((p for p in old if not os.path.islink(p) and os.path.isdir(p)), key=lambda p: os.lstat(p).st_mtime)
    for path in old[:len(old) - KEEP + 1] if len(old) >= KEEP else []:
        shutil.rmtree(path, ignore_errors=True)
    for path in old:                # (a start that was killed: nobody will read these orders any more)
        with contextlib.suppress(OSError):
            os.unlink(os.path.join(path, "start.plist"))
    home = own_folder(os.path.join(mine, "home"))
    # Made by us: macOS would put "everyone deny delete" on them, and the player could not delete Emberkin's data folder.
    own_folder(os.path.join(own_folder(os.path.join(home, "Library")), "Application Support"))
    return home, own_folder(os.path.join(mine, "tmp")), tempfile.mkdtemp(prefix="start-", dir=mine)


def _start_locked(args):
    game, copy = args.game, app.paths(args.game, args.app)
    # The copy itself, against the player's original and our own library, at every start. Whatever differs: a new copy.
    made = app.prepare_locked(game, args.library, args.app)
    if programs_in(copy[1]):
        raise ClientError(IN_USE, "The game is running already.")
    data = storage.Storage(game)
    if storage.recovery_wanted(data):       # (first of all: until then the tables may look complete and are not)
        refuse_if_used(game)
        storage.settle(data)
    if (problem := storage.data_problem(data)):
        raise ClientError(NOT_READY, problem, data_problem=problem)
    if (gone := storage.missing(game, data)):
        raise ClientError(NOT_READY, f"{len(gone)} data files for the Mac are missing (commands: missing, add).", missing=len(gone))
    if storage.repair_wanted(data):
        raise ClientError(NOT_READY, "The client asks for a repair of its data (command add checks it).", missing=0)
    home, temporary, folder = _start_folder(args.data, game)
    refuse_if_used(game)
    storage.localize_build_info(game, args.servers)
    set_portal(game, args.portal)

    status, log, handover = (os.path.join(folder, n) for n in ("status.json", "client.log", "start.plist"))
    orders = {"emberkin": "start-1", "servers": args.servers,
              "ports": sorted({int(a.split(":")[1]) for a in (args.portal, *args.proxy, args.servers) if a != NOBODY}), "options": {}}
    arguments = []
    if args.login:
        orders["options"] = {"WEB_TOKEN": login_text(args.login), "GAME_ACCOUNT": "WoW1"}
        arguments = ["-launcherlogin"]
    problem, skipped = None, 0
    if args.custom_files:
        orders["files"], problem, skipped = custom_files(args.custom_files, game, home, temporary, folder)
        if not orders["files"] or len(plistlib.dumps(orders)) >= ORDERS:
            del orders["files"]
            problem = problem or "too many own files"
        if args.all_files and (problem or skipped):         # (nothing runs yet: who asked can tell the proxy first)
            raise ClientError(OWN_FILES, "Not all own files can be used.", files_problem=problem, files_skipped=skipped)
    fd = os.open(handover, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)      # (the library deletes it at once)
    process = None
    try:
        with open(fd, "wb") as f:
            plistlib.dump(orders, f)
        orders = None
        env = {"HOME": home, "CFFIXED_USER_HOME": home, "TMPDIR": temporary + "/", "EMBERKIN_CLIENT_START": handover}
        out = os.path.join(folder, "output.log")
        base = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", **{k: os.environ[k] for k in ("USER", "LOGNAME") if k in os.environ}}
        if args.direct:
            with open(out, "wb") as f:
                process = subprocess.Popen([os.path.join(copy[1], "Contents", "MacOS", app.PROGRAM), *arguments], cwd=game,
                                           env={**base, **env}, stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        else:                       # (as from the Finder: the game comes to the front and answers for itself towards macOS)
            command = ["/usr/bin/open", "-n", "-a", copy[1], "--stdout", out, "--stderr", out]
            for name, value in env.items():
                command += ["--env", f"{name}={value}"]
            done = subprocess.run(command + (["--args", *arguments] if arguments else []), capture_output=True, text=True, errors="replace",
                                  env={**base, "HOME": os.path.expanduser("~")}, check=False)
            if done.returncode:
                raise ClientError(NOT_STARTED, "macOS did not start the client.", macos=done.stderr.strip()[-500:])
        end, state = time.monotonic() + args.timeout, None
        while time.monotonic() < end and not state:
            state = _status(status)
            if not state and process and process.poll() is not None:
                state = _status(status) or {"state": "ended", "code": process.returncode, "message": "it ended before it was ready"}
            time.sleep(0.05)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(handover)
    if not state or state["state"] != "ready":
        if process and process.poll() is None:
            process.kill()
        state = state or {"code": None, "message": "no sign of life"}
        raise ClientError(NOT_STARTED, "The client did not start: " + state["message"], client_code=state["code"], log=log)
    if args.wait:
        while process.poll() is None if process else _alive(state["pid"]):
            time.sleep(0.5)
    own = {"files": state.get("files", 0), "files_problem": problem or state.get("files_problem") or None, "files_skipped": skipped}
    return {"pid": state["pid"], "log": log, "app_changed": made["changed"], **(own if args.custom_files else {}), **({"client_code": process.returncode} if process and args.wait else {})}


def main(argv=None):
    parser = argparse.ArgumentParser(description=f"Emberkin's native Mac client ({BUILD})")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(function, text, client=True):
        p = commands.add_parser(function.__name__, help=text)
        p.set_defaults(run=function)
        p.add_argument("--game", required=True, type=os.path.realpath, help="the folder with .build.info, Data and " + FLAVOR)
        if client:
            p.add_argument("--app", help=f"Blizzard's client (default: {app.ORIGINAL} in {FLAVOR})")
            p.add_argument("--library", default=os.path.join(HERE, app.LIBRARY), help=argparse.SUPPRESS)
        return p
    command(check, "what is there and what is not").add_argument("--files", action="store_true", help="with the list that missing gives")
    command(missing, "list of the missing data files", client=False)
    command(add, "adds the missing data files", client=False).add_argument("--from", dest="source", required=True,
                                                                           help="folder with one file for each, named by its key")
    command(recover, "takes back an interrupted addition", client=False)
    command(prepare, "builds Emberkin's copy of the client")
    p = command(start, "starts the client")
    p.add_argument("--data", required=True, help="Emberkin's data folder")
    p.add_argument("--portal", type=address, required=True, help="the proxy, e.g. 127.0.0.1:1119")
    p.add_argument("--proxy", metavar="ADDRESS", type=address, action="append", default=[],
                   help="another address of the proxy (login page, realm, world), once for each: the client reaches no other")
    p.add_argument("--servers", type=address, default=NOBODY, help="for the client's version and CDN requests (default: nobody)")
    p.add_argument("--login", metavar="FILE", help="file with the login text (0600), - for the standard input")
    p.add_argument("--custom-files", metavar="DIR", help="own files for file IDs: mappings/*.txt (ID;relative/path) and files/. If they cannot be "
                                                          "used, the client starts without them (files, files_problem in the answer)")
    p.add_argument("--all-files", action="store_true", help=f"refuse (code {OWN_FILES}) before the start when not all own files can be used")
    p.add_argument("--timeout", type=float, default=90, help="seconds until the client must be ready")
    p.add_argument("--wait", action="store_true", help="return when the game ends")
    p.add_argument("--direct", action="store_true", help="as a child of this program, not through macOS (for tests)")
    args = parser.parse_args(argv)
    try:
        answer, code = {"ok": True, **args.run(args)}, 0
    except ClientError as e:
        answer, code = {"ok": False, "code": e.code, "message": str(e), **e.details}, e.code
    except Exception as e:          # (whatever it is: the launcher gets its JSON; no value of the login in it)
        answer, code = {"ok": False, "code": 1, "message": f"{type(e).__name__}: {getattr(e, 'strerror', None) or 'unexpected'}"}, 1
        if os.environ.get("EMBERKIN_DEBUG"):
            raise
    print(json.dumps(answer, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
