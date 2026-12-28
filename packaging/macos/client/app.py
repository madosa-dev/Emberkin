"""Emberkin's changed copy of the player's own Mac client. The original is only read.

The copy has the Apple silicon half of the program with one more library to load (emberkinpatch.dylib), a name and a
bundle identifier of its own - so macOS keeps its settings apart from a real installation's - and no voice chat helper
(an Intel program that would want the microphone and a server of Blizzard's). It gets an ad hoc signature by
/usr/bin/codesign, which every Mac has; nothing from Xcode's command line tools is used.
"""

import contextlib
import ctypes
import hashlib
import os
import plistlib
import shutil
import struct
import subprocess

from common import BUILD, FLAVOR, IN_USE, SIGNING, WRONG_APP, ClientError, locked, programs_in, read, sha256

ORIGINAL = "World of Warcraft Classic.app"
PROGRAM = "World of Warcraft Classic"           # in Contents/MacOS, the name stays
COPY = "Emberkin Classic.app"
IDENTIFIER = "emberkin.client.classic"
LIBRARY = "emberkinpatch.dylib"
LOAD_PATH = "@executable_path/../Frameworks/" + LIBRARY
UUID = "f05690f7bb213b7dbf141b36ad9cd300"       # of the arm64 half of build 42597
BLIZZARD = 'anchor apple generic and certificate leaf[subject.OU] = "G847MC6JZ5"'
RECIPE = "1"                                    # raise it when prepare() builds something else from the same files
LEFT_OUT = ("Contents/Helpers", "Contents/_CodeSignature")

MAGIC_64, FAT, ARM64 = 0xFEEDFACF, 0xCAFEBABE, 0x0100000C
LC_SEGMENT_64, LC_UUID, LC_LOAD_DYLIB = 0x19, 0x1B, 0xC


# ------------------------------------------------------------------ the program file
def arm64_slice(data):
    """The Apple silicon half of a universal program (or the program itself, when it is only that)."""
    bad = ClientError(WRONG_APP, "The client's program has no part for Apple silicon.")
    if len(data) < 32:
        raise bad
    if struct.unpack_from(">I", data)[0] == FAT:
        for i in range(min(struct.unpack_from(">I", data, 4)[0], 16)):
            kind, _, offset, size, _ = struct.unpack_from(">5I", data, 8 + 20 * i)
            if kind == ARM64 and offset + size <= len(data):
                return arm64_slice(data[offset:offset + size])
        raise bad
    if struct.unpack_from("<2I", data) != (MAGIC_64, ARM64):
        raise bad
    return data


def load_commands(data):
    """(kind, offset, size) of every load command"""
    p, out = 32, []
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        kind, size = struct.unpack_from("<2I", data, p)
        out.append((kind, p, size))
        p += size
    return out


def uuid(data):
    return next((data[p + 8:p + 24].hex() for kind, p, _ in load_commands(data) if kind == LC_UUID), None)


def add_library(data, path):
    """One more LC_LOAD_DYLIB, written into the room between the load commands and the first section."""
    name = path.encode()
    size = (24 + len(name) + 1 + 7) // 8 * 8
    command = (struct.pack("<6I", LC_LOAD_DYLIB, size, 24, 0, 0x10000, 0x10000) + name).ljust(size, b"\0")
    commands = load_commands(data)
    end = 32 + sum(s for _, _, s in commands)
    first = len(data)
    for kind, p, _ in commands:
        if kind == LC_LOAD_DYLIB:
            start = p + struct.unpack_from("<I", data, p + 8)[0]
            if data[start:].startswith(name + b"\0"):
                raise ClientError(WRONG_APP, "This client has been changed before.")
        if kind == LC_SEGMENT_64:
            for k in range(struct.unpack_from("<I", data, p + 64)[0]):
                first = min(first, struct.unpack_from("<I", data, p + 72 + 80 * k + 48)[0] or first)
    if end + size > first or any(data[end:end + size]):
        raise ClientError(WRONG_APP, "The client's program has no room for another library.")
    out = bytearray(data)
    out[end:end + size] = command
    struct.pack_into("<2I", out, 16, len(commands) + 1, end - 32 + size)
    return bytes(out)


# ------------------------------------------------------------------ signatures
def _codesign(*args):
    try:
        done = subprocess.run(["/usr/bin/codesign", *args], capture_output=True, text=True, errors="replace", check=False)
    except OSError as e:
        raise ClientError(SIGNING, f"/usr/bin/codesign cannot be started: {e}") from None
    return done.returncode == 0, done.stderr.strip()


def _sign(path, *args):
    ok, said = _codesign("--force", "--sign", "-", "--timestamp=none", *args, path)
    if not ok:
        raise ClientError(SIGNING, "The copy of the client could not be signed.", codesign=said[-500:])


def original_problem(app, codesign=_codesign):
    """Why this is not Blizzard's unchanged client of our build, or None."""
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        same = info.get("CFBundleVersion") == BUILD and uuid(arm64_slice(read(os.path.join(app, "Contents", "MacOS", PROGRAM)))) == UUID
    except (OSError, ValueError, ClientError, struct.error, plistlib.InvalidFileException):
        same = False
    if not same:
        return f"This is not the Mac client {BUILD} with a part for Apple silicon."
    if not codesign("--verify", "--deep", "--strict", "-R=" + BLIZZARD, app)[0]:
        return "The client's signature by Blizzard is missing or broken: a file in it was changed."
    return None


# ------------------------------------------------------------------ the copy
def paths(game, app=None):
    """(the original, the copy): the client finds its data from where its app lies, so the copy goes beside it"""
    folder = os.path.join(game, FLAVOR)
    return app or os.path.join(folder, ORIGINAL), os.path.join(folder, COPY)


def recipe(app, library):
    """What the copy is made of, as one hash: the same again needs no new copy."""
    program = hashlib.sha256(read(os.path.join(app, "Contents", "MacOS", PROGRAM))).hexdigest()
    return sha256("\n".join((RECIPE, COPY, IDENTIFIER, program, sha256(read(library)))).encode())


def copy_info(copy):
    try:
        with open(os.path.join(copy, "Contents", "Info.plist"), "rb") as f:
            return plistlib.load(f)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}


def ready(copy, want=None):
    """Whether the copy is whole (and, with `want`, made of just that)."""
    made = copy_info(copy).get("EmberkinRecipe")
    return bool(made) and (want is None or made == want) and _codesign("--verify", "--deep", "--strict", copy)[0]


def _exchange(new, old):
    """Swaps two folders in one step (renamex_np with RENAME_SWAP; two steps where the disk cannot do that)."""
    with contextlib.suppress(AttributeError, OSError):
        if ctypes.CDLL(None).renamex_np(os.fsencode(new), os.fsencode(old), 2) == 0:
            return
    os.rename(old, new + "-old")
    os.rename(new, old)
    os.rename(new + "-old", new)


def _build(app, new, library, made_of):
    def leave_out(folder, names):
        inside = os.path.relpath(folder, app)
        return [n for n in names if os.path.normpath(os.path.join(inside, n)) in LEFT_OUT]
    shutil.copytree(app, new, symlinks=True, ignore=leave_out)
    contents = os.path.join(new, "Contents")
    program = os.path.join(contents, "MacOS", PROGRAM)
    data = add_library(arm64_slice(read(program)), LOAD_PATH)
    with open(program, "wb") as f:
        f.write(data)
    os.chmod(program, 0o755)
    os.mkdir(os.path.join(contents, "Frameworks"))
    copied = shutil.copyfile(library, os.path.join(contents, "Frameworks", LIBRARY))
    with open(os.path.join(contents, "Info.plist"), "rb") as f:
        info = plistlib.load(f)
    info.update(CFBundleIdentifier=IDENTIFIER, CFBundleName="Emberkin Classic", EmberkinRecipe=made_of)
    with open(os.path.join(contents, "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    _sign(copied)
    _sign(new, "--identifier", IDENTIFIER)
    if not _codesign("--verify", "--deep", "--strict", new)[0]:
        raise ClientError(SIGNING, "The signed copy of the client does not pass the check.")


def prepare(game, library, app=None):
    """Builds the copy, or leaves it when it is what it should be. Interrupted, the old copy (or none) is there."""
    original, copy = paths(game, app)
    with locked(game):
        folder = os.path.dirname(copy)
        for name in os.listdir(folder):         # left by an interrupted run
            if name.startswith(".emberkin-app"):
                shutil.rmtree(os.path.join(folder, name))
        if (problem := original_problem(original)):
            raise ClientError(WRONG_APP, problem)
        made_of = recipe(original, library)
        if ready(copy, made_of):
            return {"changed": False, "app": copy}
        if programs_in(copy):
            raise ClientError(IN_USE, "The game is running. Close it first.")
        new = os.path.join(folder, ".emberkin-app")
        try:
            _build(original, new, library, made_of)
            if os.path.lexists(copy):
                _exchange(new, copy)
            else:
                os.rename(new, copy)
        finally:
            shutil.rmtree(new, ignore_errors=True)
        return {"changed": True, "app": copy}
