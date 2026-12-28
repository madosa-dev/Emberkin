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
import re
import shutil
import stat
import struct
import subprocess

from common import (BUILD, FILES, FLAVOR, IN_USE, SIGNING, UNEXPECTED, WRONG_APP, ClientError, locked, programs_in, read, read_inside,
                    sha256, write_atomic)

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
WORK, MARK = ".emberkin-app", "made-by-emberkin"        # the folder a copy is built in, beside the original, and the file that proves it is ours

MAGIC_64, FAT, ARM64 = 0xFEEDFACF, 0xCAFEBABE, 0x0100000C
LC_SEGMENT_64, LC_UUID, LC_LOAD_DYLIB, LC_CODE_SIGNATURE = 0x19, 0x1B, 0xC, 0x1D
FOR_PLAYERS, FOR_TESTS = b"EMBERKIN-NATIVE-CLIENT-1\0", b"EMBERKIN-NATIVE-CLIENT-TEST-BUILD\0"       # in the library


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


def unsigned(data):
    """A program without its signature and without the four numbers that signing changes: equal for the same program,
    whoever signed it."""
    out, end = bytearray(data), len(data)
    for kind, p, _ in load_commands(data):
        if kind == LC_CODE_SIGNATURE:
            end = struct.unpack_from("<I", data, p + 8)[0]
            out[p + 8:p + 16] = bytes(8)
        elif kind == LC_SEGMENT_64 and data[p + 8:p + 24].rstrip(b"\0") == b"__LINKEDIT":
            out[p + 32:p + 40] = out[p + 48:p + 56] = bytes(8)
    return bytes(out[:end])


def library_problem(data, digest):
    """Why this is not Emberkin's library for players, or None. digest: what the release says it is (build_release.py puts it
    beside the library; our signature on the copy would make any other file look like ours). A build for tests leaves
    parts of the protection out."""
    try:
        whole = arm64_slice(data) == data and FOR_PLAYERS in data and FOR_TESTS not in data
    except (ClientError, struct.error):
        whole = False
    if not whole:
        return "Emberkin's library for the client is damaged or a test build. Install Emberkin again."
    if not re.fullmatch(rb"[0-9a-f]{64}\n?", digest) or digest[:64].decode() != sha256(data):
        return "Emberkin's library for the client is not the one of this release. Install Emberkin again."
    return None


def our_library(path):
    """The library, compared with its digest."""
    try:
        data, digest = read(path), read(path + ".sha256")
    except OSError:
        raise ClientError(UNEXPECTED, "Emberkin's library for the client is missing. Install Emberkin again.", library=True) from None
    if (problem := library_problem(data, digest)):
        raise ClientError(UNEXPECTED, problem, library=True)
    return data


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


def original_problem(app):
    """Why this is not Blizzard's unchanged client of our build, or None."""
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        same = info.get("CFBundleVersion") == BUILD and uuid(arm64_slice(read(os.path.join(app, "Contents", "MacOS", PROGRAM)))) == UUID
    except (OSError, ValueError, ClientError, struct.error, plistlib.InvalidFileException):
        same = False
    if not same:
        return f"This is not the Mac client {BUILD} with a part for Apple silicon."
    if not _codesign("--verify", "--deep", "--strict", "-R=" + BLIZZARD, app)[0]:
        return "The client's signature by Blizzard is missing or broken: a file in it was changed."
    return None


# ------------------------------------------------------------------ the copy
def paths(game, app=None):
    """(the original, the copy): the client finds its data from where its app lies, so the copy goes beside it"""
    folder = os.path.join(game, FLAVOR)
    return app or os.path.join(folder, ORIGINAL), os.path.join(folder, COPY)


def _info(app, made_of):
    """The copy's Info.plist"""
    with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
        info = plistlib.load(f)
    info.update(CFBundleIdentifier=IDENTIFIER, CFBundleName="Emberkin Classic", EmberkinRecipe=made_of)
    return info


def _files(app, without=()):
    """{path inside: "folder", the link's target, or (hash, can run)} of a whole app"""
    out = {}
    for folder, folders, names in os.walk(app):
        inside = os.path.relpath(folder, app)
        for name in folders + names:
            path, key = os.path.join(folder, name), os.path.normpath(os.path.join(inside, name))
            if key in without:
                continue
            out[key] = os.readlink(path) if os.path.islink(path) else "folder" if os.path.isdir(path) \
                else (sha256(read(path)), os.access(path, os.X_OK)) if os.path.isfile(path) else "?"
        folders[:] = [n for n in folders if os.path.normpath(os.path.join(inside, n)) not in without]
    return out


def difference(copy, app, library):
    """What the copy has that is not from the original and our library as they are now, or None. Nothing the copy says
    about itself counts. (Whether the original is Blizzard's: original_problem.)"""
    program, info = os.path.join("Contents", "MacOS", PROGRAM), os.path.join("Contents", "Info.plist")
    ours = os.path.join("Contents", "Frameworks", LIBRARY)
    if not os.path.lexists(copy):
        return "there is none"
    if os.path.islink(copy):
        return "it is a link"
    try:
        there, want = _files(copy, ("Contents/_CodeSignature",)), _files(app, LEFT_OUT)
        for path in (program, info, ours):
            if not isinstance(there.pop(path, None), tuple):
                return path
        want.pop(program)
        want.pop(info)
        want["Contents/Frameworks"] = "folder"
        if there != want:
            return sorted(k for k in there.keys() | want.keys() if there.get(k) != want.get(k))[0]
        if unsigned(read(os.path.join(copy, program))) != unsigned(add_library(arm64_slice(read(os.path.join(app, program))), LOAD_PATH)):
            return program
        if unsigned(read(os.path.join(copy, ours))) != unsigned(library):
            return ours
        if copy_info(copy) != _info(app, recipe(app, library)):
            return info
    except (OSError, ValueError, KeyError, struct.error, plistlib.InvalidFileException, ClientError):
        return "it cannot be compared"
    if not _codesign("--verify", "--deep", "--strict", f'-R=identifier "{IDENTIFIER}"', copy)[0]:
        return "its seal"
    return None


def recipe(app, library):
    """What the copy is made of, as one hash, for its Info.plist: a new number where only our way of building changed."""
    program = hashlib.sha256(read(os.path.join(app, "Contents", "MacOS", PROGRAM))).hexdigest()
    return sha256("\n".join((RECIPE, COPY, IDENTIFIER, program, sha256(library))).encode())


def copy_info(copy):
    try:
        return plistlib.loads(read_inside(copy, "Contents", "Info.plist"))
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}


def _exchange(new, old):
    """Swaps two folders in one step (renamex_np with RENAME_SWAP; two steps where the disk cannot do that)."""
    with contextlib.suppress(AttributeError, OSError):
        if ctypes.CDLL(None).renamex_np(os.fsencode(new), os.fsencode(old), 2) == 0:
            return
    os.rename(old, new + "-old")
    os.rename(new, old)
    os.rename(new + "-old", new)


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    else:
        os.unlink(path)


def _empty(work):
    """Deletes what lies in our work folder; the mark stays."""
    for name in os.listdir(work):
        if name != MARK:
            _remove(os.path.join(work, name))


def _marked(work):
    with contextlib.suppress(OSError):
        return read_inside(work, MARK) == b"Emberkin\n"
    return False


def _work_folder(folder):
    """Our folder to build in, empty. One that is there is emptied only when it has our mark (or nothing in it: we were
    interrupted before the mark, or after it)."""
    work = os.path.join(folder, WORK)
    mark = os.path.join(work, MARK)
    with contextlib.suppress(FileExistsError):
        os.mkdir(work, 0o700)
    st = os.lstat(work)
    ours = stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and (not set(os.listdir(work)) - {MARK + ".new"} or _marked(work))
    if not ours:
        raise ClientError(FILES, f"Something that is not Emberkin's lies in the place of its work folder: {WORK}.", in_the_way=work)
    if not os.path.exists(mark):
        write_atomic(mark, b"Emberkin\n", mark + ".new")
    _empty(work)
    return work


def _refuse_foreign(copy):
    """What lies in the place of the copy is only ever replaced when it is a link or one of our copies, whole or damaged."""
    if not os.path.lexists(copy) or os.path.islink(copy):
        return
    st, info = os.lstat(copy), copy_info(copy)
    if not (stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and isinstance(info, dict) and info.get("CFBundleIdentifier") == IDENTIFIER):
        raise ClientError(FILES, f"Something that is not Emberkin's lies in the place of its copy: {COPY}.", in_the_way=copy)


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
    copied = os.path.join(contents, "Frameworks", LIBRARY)
    with open(copied, "wb") as f:
        f.write(library)
    info = _info(app, made_of)
    with open(os.path.join(contents, "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    _sign(copied)
    _sign(new, "--identifier", IDENTIFIER)
    if (what := difference(new, app, library)):
        raise ClientError(SIGNING, "The copy of the client does not pass its own check.", differs=what)


def prepare(game, library, app=None):
    """Builds the copy, or leaves it when it is what it should be. Interrupted, the old copy (or none) is there."""
    with locked(game):
        return prepare_locked(game, library, app)


def prepare_locked(game, library, app=None):
    original, copy = paths(game, app)
    ours = our_library(library)
    if (problem := original_problem(original)):
        raise ClientError(WRONG_APP, problem)
    if (what := difference(copy, original, ours)) is None:
        return {"changed": False, "app": copy}
    if programs_in(copy):
        raise ClientError(IN_USE, "The game is running. Close it first.")
    _refuse_foreign(copy)
    work = _work_folder(os.path.dirname(copy))
    new = os.path.join(work, COPY)
    try:
        _build(original, new, ours, recipe(original, ours))
        _refuse_foreign(copy)           # (building took a while)
        if os.path.islink(copy):
            os.unlink(copy)
        if os.path.lexists(copy):
            _exchange(new, copy)
            try:
                _refuse_foreign(new)    # what is deleted below is what was really taken away, not what was looked at before
            except ClientError:
                _exchange(new, copy)
                _refuse_foreign(copy)
                raise
        else:
            os.rename(new, copy)
    finally:
        with contextlib.suppress(OSError):
            _empty(work)
            os.unlink(os.path.join(work, MARK))
            os.rmdir(work)
    return {"changed": True, "app": copy, "why": what}
