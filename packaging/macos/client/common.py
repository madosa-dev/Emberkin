"""What the parts of Emberkin's native Mac client share: the error with its exit code, safe writing, who uses a folder."""

import contextlib
import errno
import fcntl
import hashlib
import os
import stat
import subprocess
import sys

BUILD = "1.14.2.42597"
FLAVOR = "_classic_era_"

# Exit codes of nativeclient.py (0: done, 1: unexpected, 2: wrong arguments)
UNEXPECTED = 1
WRONG_GAME, IN_USE, NO_SPACE, STORAGE, FILES, WRONG_APP, SIGNING, NOT_READY, WRONG_MAC, NOT_STARTED, OWN_FILES = range(10, 21)


class ClientError(Exception):
    """A refusal with an exit code and a plain English message; `details` goes into the JSON answer."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def read_inside(folder, *names):
    """A file inside a folder, by its names on the way: proof that the folder is ours, before anything in it is deleted. So
    all of it must be the user's own and lie in this very folder. OSError with a link at the folder, on the way or at the file,
    and with a file that has a second name elsewhere (a hard link)."""
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for i, name in enumerate(names, 1):
            kind = os.O_DIRECTORY if i < len(names) else os.O_NONBLOCK      # (a pipe must not hold us up)
            inner = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | kind, dir_fd=fd)
            os.close(fd)
            fd = inner
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
            raise OSError(errno.EPERM, "not a file of the user's own", os.path.join(folder, *names))
        with open(fd, "rb", closefd=False) as f:
            return f.read()
    finally:
        os.close(fd)


def sync_folder(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path, data, temporary, mode=None):
    """`path` holds the old or the new content, never a part. temporary: a name on the same disk, free to overwrite."""
    if mode is None:
        mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
    with contextlib.suppress(FileNotFoundError):
        os.unlink(temporary)
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)
        f.flush()
        os.fchmod(f.fileno(), mode)
        os.fsync(f.fileno())
    os.replace(temporary, path)
    sync_folder(os.path.dirname(path))


def own_folder(path):
    """A folder of the user's own that nobody else can open, made if there is none. Never a link: what is written or
    cleaned up in it must not be somewhere else."""
    with contextlib.suppress(FileExistsError):
        os.mkdir(path, 0o700)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise ClientError(FILES, "In Emberkin's data folder something else lies in the place of a folder.", path=path) from None
    try:
        st = os.fstat(fd)
        if st.st_uid != os.getuid():
            raise ClientError(FILES, "A folder in Emberkin's data folder belongs to somebody else.", path=path)
        if stat.S_IMODE(st.st_mode) != 0o700:
            os.fchmod(fd, 0o700)
    finally:
        os.close(fd)
    return path


# What is written below a game folder: by us, by the launcher (the logo) and by the game itself. (Interface/AddOns is not:
# there a link to an addon's own folder is a player's choice.)
LOGO = os.path.join(FLAVOR, "Interface", "Glues", "Common", "WOW_Classic-LogoHR.blp")
WRITTEN = (".build.info", ".build.info.emberkin-original", ".build.info.emberkin-new", ".emberkin.lock", os.path.join("Data", "data"),
           os.path.join("Data", "config"), os.path.join("Data", "indices"), LOGO)
READ_ONLY = ("World of Warcraft Classic.app", "Emberkin Classic.app")     # (a link in the place of our copy is replaced, not followed)


def _links(folder, deep=False):
    """The links in a folder; deep: below it as well"""
    with contextlib.suppress(FileNotFoundError, NotADirectoryError), os.scandir(folder) as items:
        for item in items:
            if item.is_symlink():
                yield item.path
            elif deep and item.is_dir(follow_symlinks=False):
                yield from _links(item.path, True)


def _linked(game):
    """The first link in the way of something that is written, or None. `game` itself has been resolved by the caller."""
    for path in WRITTEN:
        folders = [game]
        for part in path.split(os.sep):         # (however it is spelled: the disk may not tell upper from lower case)
            found = []
            for folder in folders:
                with contextlib.suppress(FileNotFoundError, NotADirectoryError):
                    found += [os.path.join(folder, n) for n in os.listdir(folder) if n.lower() == part.lower()]
            if (link := next(filter(os.path.islink, found), None)):
                return link
            folders = found
    flavor = os.path.join(game, FLAVOR)
    return next((p for folder, deep in ((os.path.join(game, "Data"), False), (os.path.join(game, "Data", "data"), False), (flavor, False),
                                        (os.path.join(flavor, "WTF"), True))
                 for p in _links(folder, deep) if not (folder == flavor and os.path.basename(p) in READ_ONLY)), None)


def refuse_links(game):
    """The lock, the running-program check and the player's consent belong to this game folder. Behind a link may lie another
    installation: nothing of it may be changed or deleted. (That the game folder itself is reached through a link is fine.)"""
    if (link := _linked(game)):
        name = os.path.relpath(link, game)
        raise ClientError(STORAGE, f"{name} in the game folder is a symbolic link. Use a complete copy of the game folder.", link=name)


@contextlib.contextmanager
def locked(game):
    """One of our commands at a time per game folder, and only in a folder without links in the way."""
    refuse_links(game)
    fd = os.open(os.path.join(game, ".emberkin.lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ClientError(IN_USE, "Another Emberkin command is working in this game folder.") from None
        yield
    finally:
        os.close(fd)


def _uses_mac():
    """(program, "run" or access r/w/u, path) for the files of the user's own processes, as lsof tells them"""
    done = subprocess.run(["/usr/sbin/lsof", "-nP", "-w", "-u", str(os.getuid()), "-Fpcfan"], capture_output=True, check=False)
    pid, command, how, out = None, "", "", []
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        kind, value = line[:1], line[1:]
        if kind == "p":
            pid = value
        elif kind == "c":
            command = value
        elif kind == "f":
            how = "run" if value == "txt" else ""
        elif kind == "a":
            how = how or value
        elif kind == "n" and pid != str(os.getpid()):
            out.append((command, how, value))
    if pid is None:
        raise ClientError(IN_USE, "Cannot tell whether the game folder is in use (lsof gave no answer).")
    return out


def _uses_linux():
    out = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        if pid == str(os.getpid()):
            continue
        with contextlib.suppress(OSError):
            with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as f:
                name = f.read().strip()
            out.append((name, "run", os.readlink(f"/proc/{pid}/exe")))
            for n in os.listdir(f"/proc/{pid}/fd"):
                with contextlib.suppress(OSError):
                    path = os.readlink(f"/proc/{pid}/fd/{n}")
                    with open(f"/proc/{pid}/fdinfo/{n}", encoding="ascii") as f:
                        writes = any(int(line.split()[1], 8) & os.O_ACCMODE for line in f if line.startswith("flags:"))
                    out.append((name, "w" if writes else "r", path))
    return out


def _uses():
    return (_uses_mac if sys.platform == "darwin" else _uses_linux)()


def programs_in(folder, uses=None):
    """The programs that write to a file below `folder` or run from it. Reading alone does not count: Spotlight and
    virus scanners look into every new file."""
    folder = os.path.realpath(folder) + "/"
    return sorted({name for name, how, path in (_uses() if uses is None else uses) if how in ("run", "w", "u") and path.startswith(folder)})


def refuse_if_used(game):
    """A game or Battle.net must not work on the folder while it is changed."""
    uses = _uses()
    if (names := programs_in(game, uses)):
        raise ClientError(IN_USE, "The game folder is in use. Close the game first.", programs=names)
    # (Battle.net and its update program change game folders at any time, without keeping a file open)
    if any(how == "run" and ("/Battle.net.app/" in path or "/Battle.net/Agent/" in path) or name.lower() in ("battle.net", "battle.net.exe")
           for name, how, path in uses):
        raise ClientError(IN_USE, "Battle.net is running. Quit it first, it could change the game folder.", programs=["Battle.net"])
