"""The changed copy, the start and the command line: on Linux and macOS, with a made-up client. The library itself
(test_library.c) needs a Mac with Apple's command line tools."""

import contextlib
import hashlib
import io
import json
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import madeup
import app
import common
import nativeclient

HERE = os.path.dirname(os.path.abspath(__file__))
WORD = "EK1:MADE-UP-WORD:0123456789"


class Stop(BaseException):
    pass


def program(kind=app.ARM64, uuid=app.UUID, room=512):
    """A Mach-O file with one segment, a UUID, one library"""
    library = b"/usr/lib/libSystem.B.dylib\0"
    commands = struct.pack("<2I16s4Q4I", app.LC_SEGMENT_64, 72 + 80, b"__TEXT", 0x100000000, 0x4000, 0, 0x4000, 5, 5, 1, 0)
    first = 32 + 152 + 24 + 56 + room
    commands += struct.pack("<16s16s2Q8I", b"__text", b"__TEXT", 0x100000000 + first, 64, first, 2, 0, 0, 0, 0, 0, 0)
    commands += struct.pack("<2I", app.LC_UUID, 24) + bytes.fromhex(uuid)
    commands += (struct.pack("<6I", app.LC_LOAD_DYLIB, 56, 24, 0, 0, 0) + library).ljust(56, b"\0")
    head = struct.pack("<8I", app.MAGIC_64, kind, 0, 2, 3, len(commands), 0, 0)
    return (head + commands).ljust(first, b"\0") + b"\xAA" * 64


def universal(*parts):
    out, offset = struct.pack(">2I", app.FAT, len(parts)), 4096
    for kind, data in parts:
        out += struct.pack(">5I", kind, 0, offset, len(data), 12)
        offset += (len(data) + 4095) // 4096 * 4096
    for _, data in parts:
        out = out.ljust((len(out) + 4095) // 4096 * 4096, b"\0") + data
    return out


def library(text=b"", kind=app.FOR_PLAYERS):
    return program(uuid="11" * 16) + kind + text


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(common, "_uses", return_value=[]).start()
        mock.patch.object(nativeclient, "need_mac").start()
        self.game = madeup.Game(os.path.join(self.tmp, "game"))
        self.original, self.copy = app.paths(self.game.folder)
        contents = os.path.join(self.original, "Contents")
        for folder in ("MacOS", "Resources", "Helpers/Voice.app", "_CodeSignature"):
            os.makedirs(os.path.join(contents, folder))
        self.put("MacOS/" + app.PROGRAM, universal((0x01000007, b"intel" * 99), (app.ARM64, program())))
        self.put("Info.plist", plistlib.dumps({"CFBundleVersion": common.BUILD, "CFBundleIdentifier": "com.blizzard.worldofwarcraft"}))
        self.put("Resources/icon", b"icon")
        self.put("Helpers/Voice.app/x", b"x")
        self.put("_CodeSignature/x", b"x")
        self.library = os.path.join(self.tmp, "library")
        self.release(library())

    def release(self, data):
        """Emberkin's library, with its digest beside it as in a release"""
        for path, content in ((self.library, data), (self.library + ".sha256", common.sha256(data).encode() + b"\n")):
            with open(path, "wb") as f:
                f.write(content)

    def other_installation(self, name="_classic_era_"):
        """Another one's folder, with things that look like ours in it, linked into this game folder. (the link, its files)"""
        there = os.path.join(self.tmp, "another game", os.path.basename(name))
        for path in (".emberkin-app/old", ".emberkin-app/made-by-emberkin", "WTF/Config.wtf", "Config.wtf", "data/shmem",
                     "Glues/Common/WOW_Classic-LogoHR.blp"):
            os.makedirs(os.path.dirname(os.path.join(there, path)), exist_ok=True)
            with open(os.path.join(there, path), "wb") as f:
                f.write(b"Emberkin\n" if path.endswith("by-emberkin") else b'SET portal "eu"\n')
        link = os.path.join(self.game.folder, name)
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if os.path.lexists(link):
            os.rename(link, link + "-aside")
        os.symlink(there, link)
        return link, self.files(there)

    def files(self, folder):
        return {os.path.relpath(os.path.join(d, n), folder): common.read(os.path.join(d, n)) for d, _, ns in os.walk(folder) for n in ns}

    def put(self, name, data):
        with open(os.path.join(self.original, "Contents", name), "wb") as f:
            f.write(data)

    def refused(self, code, call, *args, **kw):
        with self.assertRaises(common.ClientError) as e:
            call(*args, **kw)
        self.assertEqual(e.exception.code, code, e.exception)
        return e.exception

    def command(self, *args, given=""):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(sys, "stdin", io.StringIO(given)):
            code = nativeclient.main([args[0], "--game", self.game.folder, *args[1:]])
        answer = json.loads(out.getvalue())
        self.assertEqual((answer["ok"], answer.get("code", 0)), (code == 0, code))
        return code, answer


class Program(unittest.TestCase):
    def test_slice(self):
        self.assertEqual(app.arm64_slice(universal((7, b"x" * 50), (app.ARM64, program()))), program())
        self.assertEqual(app.arm64_slice(program()), program())
        for data in (b"", b"MZ" * 40, program(7), universal((7, program(7))), universal((app.ARM64, program()))[:4200]):
            with self.assertRaises(common.ClientError):
                app.arm64_slice(data)

    def test_one_more_library(self):
        old = program()
        new = app.add_library(old, app.LOAD_PATH)
        a, b = app.load_commands(old), app.load_commands(new)
        self.assertEqual((len(new), b[:-1], b[-1][0]), (len(old), a, app.LC_LOAD_DYLIB))
        p, size = b[-1][1:]
        self.assertEqual(new[p + 24:p + size].rstrip(b"\0").decode(), app.LOAD_PATH)
        self.assertEqual((size % 8, app.uuid(new), new[p + size:]), (0, app.UUID, old[p + size:]))
        self.assertEqual(struct.unpack_from("<I", new, 20)[0], sum(s for _, _, s in b))
        for data in (new, program(room=40)):        # changed before; no room
            with self.assertRaises(common.ClientError):
                app.add_library(data, app.LOAD_PATH)


class Prepare(Case):
    def setUp(self):
        super().setUp()
        self.codesign = mock.patch.object(app, "_codesign", return_value=(True, "")).start()

    def test_copy(self):
        before = self.files(self.original)
        with mock.patch.object(app, "original_problem", return_value=None):
            self.assertEqual(app.prepare(self.game.folder, self.library), {"changed": True, "app": self.copy, "why": "there is none"})
            made = self.files(self.copy)
            self.assertEqual(sorted(made), sorted(["Contents/Info.plist", "Contents/MacOS/" + app.PROGRAM, "Contents/Resources/icon",
                                                   "Contents/Frameworks/" + app.LIBRARY]))
            self.assertEqual(made["Contents/MacOS/" + app.PROGRAM], app.add_library(program(), app.LOAD_PATH))
            self.assertEqual(plistlib.loads(made["Contents/Info.plist"])["CFBundleIdentifier"], app.IDENTIFIER)
            self.assertEqual(app.prepare(self.game.folder, self.library), {"changed": False, "app": self.copy})
            self.release(library(b"2"))                 # a new version of Emberkin
            self.assertEqual(app.prepare(self.game.folder, self.library)["changed"], True)
            self.assertEqual(self.files(self.copy)["Contents/Frameworks/" + app.LIBRARY], library(b"2"))
        self.assertEqual(self.files(self.original), before)
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.copy)) if n.startswith(".emb")], [])

    def change(self, name, data=None):
        path = os.path.join(self.copy, "Contents", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "r+b" if data is None else "wb") as f:
            if data is None:
                f.seek(-1, os.SEEK_END)
            f.write(data or b"\xBB")

    def test_any_other_copy_is_built_anew(self):
        """The seal is whole each time (codesign says yes to everything here) and the copy names the right recipe: only
        the comparison with the original and our library tells."""
        with mock.patch.object(app, "original_problem", return_value=None):
            app.prepare(self.game.folder, self.library)
            good = self.files(self.copy)
            info = plistlib.loads(good["Contents/Info.plist"])
            for name, change in {
                    "Contents/MacOS/" + app.PROGRAM: lambda: self.change("MacOS/" + app.PROGRAM),
                    "Contents/Frameworks/" + app.LIBRARY: lambda: self.change("Frameworks/" + app.LIBRARY),
                    "Contents/Frameworks/other.dylib": lambda: self.change("Frameworks/other.dylib", b"x"),
                    "Contents/Helpers": lambda: self.change("Helpers/Voice.app/x", b"x"),
                    "Contents/Resources/icon": lambda: self.change("Resources/icon", b"other"),
                    "Contents/Info.plist": lambda: self.change("Info.plist", plistlib.dumps(
                        dict(info, LSEnvironment={"DYLD_INSERT_LIBRARIES": "/tmp/x"}))),
                    os.path.join("Contents/MacOS", app.PROGRAM): lambda: self.change("MacOS/" + app.PROGRAM, program())}.items():
                with self.subTest(name=name):
                    change()
                    self.assertEqual(app.prepare(self.game.folder, self.library), {"changed": True, "app": self.copy, "why": name})
                    self.assertEqual(self.files(self.copy), good)
            os.unlink(os.path.join(self.copy, "Contents/Frameworks", app.LIBRARY))
            self.assertTrue(app.prepare(self.game.folder, self.library)["changed"])
            elsewhere = os.path.join(self.tmp, "elsewhere.app")
            os.rename(self.copy, elsewhere)
            os.symlink(elsewhere, self.copy)
            self.assertTrue(app.prepare(self.game.folder, self.library)["changed"])
            self.assertFalse(os.path.islink(self.copy))
            self.assertEqual(self.files(elsewhere), good)

    def test_a_signature_does_not_count(self):
        """codesign replaces the signature and changes four numbers; the program stays the same one."""
        def signed(by):
            data = bytearray(program(room=600))
            n, size = struct.unpack_from("<2I", data, 16)
            p, end = 32 + size, len(data)
            data[p:p + 72] = struct.pack("<2I16s4Q4I", app.LC_SEGMENT_64, 72, b"__LINKEDIT", 0x100004000, 0x4000 + len(by), 0, len(by), 1, 1, 0, 0)
            data[p + 72:p + 88] = struct.pack("<4I", app.LC_CODE_SIGNATURE, 16, end, len(by))
            struct.pack_into("<2I", data, 16, n + 2, size + 88)
            return bytes(data) + by
        self.assertNotEqual(signed(b"Blizzard" * 9), signed(b"ad hoc"))
        self.assertEqual(app.unsigned(signed(b"Blizzard" * 9)), app.unsigned(signed(b"ad hoc")))
        other = bytearray(signed(b"ad hoc"))
        other[-10] ^= 1
        self.assertNotEqual(app.unsigned(signed(b"ad hoc")), app.unsigned(bytes(other)))

    def test_only_the_library_for_players(self):
        app.prepare(self.game.folder, self.library)
        before = self.files(self.copy)
        for data in (library(kind=app.FOR_TESTS), library() + app.FOR_TESTS, program(), b"library", b"", library()[:500], None):
            if data is not None:
                self.release(data)
                self.assertIsNotNone(app.library_problem(data, common.sha256(data).encode()))
            else:
                os.unlink(self.library)
            self.assertIs(self.refused(common.UNEXPECTED, app.prepare, self.game.folder, self.library).details["library"], True)
            self.assertEqual(self.files(self.copy), before)

    def test_only_the_library_of_the_release(self):
        """The right kind of file, with the right marks, but not the one the release names: we would sign it as ours."""
        app.prepare(self.game.folder, self.library)
        before = self.files(self.copy)
        good = common.sha256(library()).encode()
        self.assertIsNone(app.library_problem(library(), good + b"\n"))
        for digest in (b"", b"\n", good[:63], good + b"0", good.upper(), common.sha256(library(b"2")).encode(), None):
            with self.subTest(digest=digest):
                if digest is None:
                    os.unlink(self.library + ".sha256")
                else:
                    with open(self.library + ".sha256", "wb") as f:
                        f.write(digest)
                self.refused(common.UNEXPECTED, app.prepare, self.game.folder, self.library)
        self.release(library())
        with open(self.library, "ab") as f:             # one byte more, all marks still there
            f.write(b"x")
        self.assertIn("not the one of this release", str(self.refused(common.UNEXPECTED, app.prepare, self.game.folder, self.library)))
        self.assertEqual(self.files(self.copy), before)

    def test_links_into_another_installation(self):
        for name in ("_classic_era_", "Data", "_classic_era_/WTF", "_classic_era_/Interface"):
            with self.subTest(name=name):
                link, theirs = self.other_installation(name)
                e = self.refused(common.STORAGE, app.prepare, self.game.folder, self.library)
                self.assertEqual(e.details["link"], name)
                self.assertEqual(self.files(os.path.realpath(link)), theirs)
                self.assertNotIn(".emberkin.lock", os.listdir(self.game.folder))
                os.unlink(link)
                if os.path.lexists(link + "-aside"):
                    os.rename(link + "-aside", link)
                shutil.rmtree(os.path.join(self.tmp, "another game"))
        os.makedirs(os.path.join(self.game.folder, "_classic_era_", "Interface", "AddOns"))
        os.symlink(self.tmp, os.path.join(self.game.folder, "_classic_era_", "Interface", "AddOns", "Mine"))
        self.assertTrue(app.prepare(self.game.folder, self.library)["changed"])         # (a player's own addon folder)

    def test_only_our_own_folders_are_deleted(self):
        work = os.path.join(os.path.dirname(self.copy), app.WORK)
        os.makedirs(os.path.join(work, "pictures"))
        with open(os.path.join(work, "pictures", "x"), "wb") as f:
            f.write(b"somebody's")
        self.assertEqual(self.refused(common.FILES, app.prepare, self.game.folder, self.library).details, {"in_the_way": work})
        self.assertEqual(self.files(work), {"pictures/x": b"somebody's"})
        os.rename(work, self.copy)                      # the same in the place of the copy
        self.assertEqual(self.refused(common.FILES, app.prepare, self.game.folder, self.library).details, {"in_the_way": self.copy})
        self.assertEqual(self.files(self.copy), {"pictures/x": b"somebody's"})
        os.makedirs(os.path.join(self.copy, "Contents"))        # another program
        with open(os.path.join(self.copy, "Contents", "Info.plist"), "wb") as f:
            plistlib.dump({"CFBundleIdentifier": "org.example"}, f)
        self.refused(common.FILES, app.prepare, self.game.folder, self.library)
        self.assertIn("pictures/x", self.files(self.copy))
        shutil.rmtree(self.copy)
        self.assertTrue(app.prepare(self.game.folder, self.library)["changed"])
        self.assertFalse(os.path.lexists(work))

    def test_no_proof_through_a_link(self):
        """Somebody's folder in our place, with links to what would prove it ours: a genuine copy, a genuine mark."""
        genuine = os.path.join(self.tmp, "genuine.app")
        app.prepare(self.game.folder, self.library)
        os.rename(self.copy, genuine)
        with open(os.path.join(self.tmp, "mark"), "wb") as f:
            f.write(b"Emberkin\n")
        work = os.path.join(os.path.dirname(self.copy), app.WORK)
        for folder, name, target in ((self.copy, "Contents", os.path.join(genuine, "Contents")),
                                     (self.copy, "Contents/Info.plist", os.path.join(genuine, "Contents", "Info.plist")),
                                     (work, app.MARK, os.path.join(self.tmp, "mark"))):
            with self.subTest(name=name):
                os.makedirs(os.path.dirname(os.path.join(folder, name)))
                os.symlink(target, os.path.join(folder, name))
                with open(os.path.join(folder, "personal.txt"), "wb") as f:
                    f.write(b"somebody's")
                self.assertEqual(self.refused(common.FILES, app.prepare, self.game.folder, self.library).details, {"in_the_way": folder})
                self.assertEqual(common.read(os.path.join(folder, "personal.txt")), b"somebody's")
                self.assertTrue(os.path.islink(os.path.join(folder, name)))
                shutil.rmtree(folder)
        self.assertIn("Contents/Info.plist", self.files(genuine))

    def test_a_folder_that_appears_while_the_copy_is_built(self):
        real = app._build

        def build(*args):
            real(*args)
            os.mkdir(self.copy)
            with open(os.path.join(self.copy, "personal.txt"), "wb") as f:
                f.write(b"somebody's")
        with mock.patch.object(app, "_build", build):
            self.assertEqual(self.refused(common.FILES, app.prepare, self.game.folder, self.library).details, {"in_the_way": self.copy})
        self.assertEqual(self.files(self.copy), {"personal.txt": b"somebody's"})
        self.assertFalse(os.path.lexists(os.path.join(os.path.dirname(self.copy), app.WORK)))

    def test_a_folder_that_takes_the_copys_place_at_the_last_moment(self):
        """After the last look at it: what was swapped out is looked at again, and goes back untouched."""
        app.prepare(self.game.folder, self.library)
        self.change("Resources/icon", b"other")
        real, calls = app._exchange, []

        def exchange(new, old):
            if not calls:
                shutil.rmtree(self.copy)
                os.mkdir(self.copy)
                with open(os.path.join(self.copy, "personal.txt"), "wb") as f:
                    f.write(b"somebody's")
            calls.append(1)
            real(new, old)
        with mock.patch.object(app, "_exchange", exchange):
            self.assertEqual(self.refused(common.FILES, app.prepare, self.game.folder, self.library).details, {"in_the_way": self.copy})
        self.assertEqual(self.files(self.copy), {"personal.txt": b"somebody's"})
        self.assertFalse(os.path.lexists(os.path.join(os.path.dirname(self.copy), app.WORK)))

    def test_no_proof_by_a_second_name(self):
        os.mkdir(os.path.join(self.tmp, "a"))
        with open(os.path.join(self.tmp, "file"), "wb") as f:
            f.write(b"x")
        os.link(os.path.join(self.tmp, "file"), os.path.join(self.tmp, "a", "file"))
        with self.assertRaises(OSError):
            common.read_inside(os.path.join(self.tmp, "a"), "file")

    def test_read_inside(self):
        os.makedirs(os.path.join(self.tmp, "a", "b"))
        for name in ("a/b/file", "file"):
            with open(os.path.join(self.tmp, name), "wb") as f:
                f.write(b"x")
        os.symlink("a", os.path.join(self.tmp, "link"))
        os.symlink("b", os.path.join(self.tmp, "a", "link"))
        os.symlink("file", os.path.join(self.tmp, "a", "b", "link"))
        os.mkfifo(os.path.join(self.tmp, "a", "b", "pipe"))
        a = os.path.join(self.tmp, "a")
        self.assertEqual(common.read_inside(a, "b", "file"), b"x")
        for folder, *names in ((os.path.join(self.tmp, "link"), "b", "file"), (a, "link", "file"), (a, "b", "link"), (a, "b", "pipe"), (a, "b"),
                               (a, "b", "none"), (a, "none", "file")):
            with self.subTest(folder=folder, names=names), self.assertRaises(OSError):
                common.read_inside(folder, *names)

    def test_interrupted(self):
        backup = os.path.join(os.path.dirname(self.copy), ".emberkin-app-backup")
        os.mkdir(backup)
        app.prepare(self.game.folder, self.library)
        before = self.files(self.copy)
        self.release(library(b"2"))
        pid = os.fork()                                 # killed while it builds: nothing is tidied up
        if not pid:
            with mock.patch.object(app, "_sign", side_effect=lambda *a: os._exit(9)):
                app.prepare(self.game.folder, self.library)
            os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 9)
        self.assertEqual(self.files(self.copy), before)
        self.assertIn(".emberkin-app", os.listdir(os.path.dirname(self.copy)))
        self.assertTrue(app.prepare(self.game.folder, self.library)["changed"])
        self.assertNotIn(".emberkin-app", os.listdir(os.path.dirname(self.copy)))
        self.assertTrue(os.path.isdir(backup))

    def test_refusals(self):
        self.codesign.return_value = (False, "no signature")
        self.refused(common.WRONG_APP, app.prepare, self.game.folder, self.library)
        self.codesign.side_effect = lambda *a: (a[0] == "--verify", "cannot sign")
        self.assertEqual(self.refused(common.SIGNING, app.prepare, self.game.folder, self.library).details, {"codesign": "cannot sign"})
        self.codesign.side_effect = None
        self.codesign.return_value = (True, "")
        with mock.patch.object(app, "programs_in", return_value=["World of Warcraft Classic"]):
            self.refused(common.IN_USE, app.prepare, self.game.folder, self.library)
        self.put("MacOS/" + app.PROGRAM, program(uuid="00" * 16))
        self.refused(common.WRONG_APP, app.prepare, self.game.folder, self.library)
        shutil.rmtree(self.original)
        self.refused(common.WRONG_APP, app.prepare, self.game.folder, self.library)
        self.assertFalse(os.path.exists(self.copy))


CLIENT = """#!%s
import json, os, plistlib, stat, sys
path = os.environ.pop("EMBERKIN_CLIENT_START")
status = os.path.join(os.path.dirname(path), "status.json")
mode = stat.S_IMODE(os.stat(path).st_mode)
orders = plistlib.load(open(path, "rb"))
os.unlink(path)
seen = {"mode": mode, "orders": orders, "arguments": sys.argv[1:], "environment": dict(os.environ), "folder": os.getcwd()}
json.dump(seen, open(os.path.join(os.environ["HOME"], "seen"), "w"))
if os.path.exists(os.path.join(os.environ["HOME"], "fail")):
    json.dump({"state": "failed", "pid": os.getpid(), "code": 74, "message": "seed: found 0 times"}, open(status, "w"))
    sys.exit(74)
state = {"state": "ready", "pid": os.getpid(), "code": 0, "message": "", "files": len(orders.get("files", {}).get("names", ())), "files_problem": ""}
if os.path.exists(os.path.join(os.environ["HOME"], "no files")):
    state.update(files=0, files_problem="own files by ID: found 0 times instead of once")
json.dump(state, open(status, "w"))
"""


class Start(Case):
    def setUp(self):
        super().setUp()
        self.prepared = mock.patch.object(app, "prepare_locked", return_value={"changed": False, "app": self.copy}).start()
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(os.path.join(self.copy, "Contents", "MacOS"))
        path = os.path.join(self.copy, "Contents", "MacOS", app.PROGRAM)
        with open(path, "w", encoding="utf-8") as f:
            f.write(CLIENT % sys.executable)
        os.chmod(path, 0o755)
        nativeclient.storage.add(self.game.folder, self.game.deliver(os.path.join(self.tmp, "files")))

    def start(self, *args, given=""):
        code, answer = self.command("start", "--library", self.library, "--data", self.data, "--portal", "127.0.0.1:1119", "--direct",
                                    "--wait", *args, given=given)
        self.assertNotIn(WORD, json.dumps(answer))
        for folder, _, names in os.walk(os.path.join(self.data, "native-client")):
            self.assertNotIn("start.plist", names)
            self.assertEqual(os.stat(folder).st_mode & 0o077, 0, folder)
        self.assertTrue(os.path.isdir(os.path.join(self.mine(), "home", "Library", "Application Support")))    # (not left to macOS)
        with open(os.path.join(self.mine(), "home", "seen"), encoding="utf-8") as f:
            return code, answer, json.load(f)

    def mine(self, game=None):
        name = hashlib.sha256(os.fsencode(game or self.game.folder)).hexdigest()[:16]
        return os.path.join(self.data, "native-client", name)

    def test_login_text_only_in_the_file(self):
        path = os.path.join(self.tmp, "login")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf-8") as f:
            f.write(WORD + "\n")
        for args, given in ((("--login", path), ""), (("--login", "-"), WORD + "\n")):
            code, answer, seen = self.start(*args, given=given)
            self.assertEqual((code, answer["client_code"]), (0, 0))
            self.assertEqual((seen["mode"], seen["orders"]["options"]["WEB_TOKEN"]), (0o600, WORD))
            self.assertEqual(seen["arguments"], ["-launcherlogin"])
            self.assertNotIn(WORD, json.dumps([seen["arguments"], seen["environment"]]))
            self.assertEqual(seen["orders"]["ports"], [1119])
            self.assertNotIn("hosts", seen["orders"])
            self.assertEqual((seen["folder"], seen["orders"]["emberkin"]), (self.game.folder, "start-1"))
        for folder, _, names in os.walk(self.data):     # and nowhere afterwards (this test's own client wrote "seen")
            for name in names:
                if name != "seen":
                    self.assertNotIn(WORD.encode(), common.read(os.path.join(folder, name)))

    def test_start_keeps_the_lock_until_the_client_answers(self):
        def status(path):
            with self.assertRaises(common.ClientError) as e:
                with common.locked(self.game.folder):
                    self.fail("the game folder was unlocked during launch")
            self.assertEqual(e.exception.code, common.IN_USE)
            return real_status(path)

        real_status = nativeclient._status
        with mock.patch.object(nativeclient, "_status", status):
            self.assertEqual(self.start()[0], 0)

    def test_without_login(self):
        _, _, seen = self.start()
        self.assertEqual((seen["arguments"], seen["orders"]["options"], seen["orders"]["servers"]), ([], {}, nativeclient.NOBODY))
        self.assertIn(b'SET portal "127.0.0.1:1119"', common.read(os.path.join(self.game.folder, "_classic_era_", "WTF", "Config.wtf")))
        self.assertEqual(nativeclient.storage.game_row(self.game.folder)["CDN Hosts"], nativeclient.NOBODY)

    def test_the_proxys_ports_only(self):
        _, _, seen = self.start("--proxy", "127.0.0.1:8086", "--proxy", "127.0.0.1:8081", "--proxy", "127.0.0.1:8086")
        self.assertEqual(seen["orders"]["ports"], [1119, 8081, 8086])
        _, _, seen = self.start("--servers", "127.0.0.1:81")
        self.assertEqual(seen["orders"]["ports"], [81, 1119])

    def own(self, rows, *files):
        folder = os.path.join(self.tmp, "own")
        for name in ("mappings", *(os.path.dirname("files/" + f) for f in files)):
            os.makedirs(os.path.join(folder, name), exist_ok=True)
        for name in files:
            with open(os.path.join(folder, "files", name), "wb") as f:
                f.write(b"x")
        with open(os.path.join(folder, "mappings", "own.txt"), "w", encoding="utf-8") as f:
            f.write(rows)
        return folder

    def test_own_files(self):
        folder = self.own("5;a/x.blp\nnonsense\n6;y.blp\n", "a/x.blp", "y.blp")
        code, answer, seen = self.start("--custom-files", folder)
        self.assertEqual((code, answer["files"], answer["files_problem"], answer["files_skipped"]), (0, 2, None, 1))
        self.assertEqual(seen["orders"]["files"], {"folder": os.path.join(folder, "files"), "names": {"5": "a/x.blp", "6": "y.blp"}})
        self.assertEqual((seen["mode"], seen["arguments"]), (0o600, []))
        with open(os.path.join(self.mine(), "home", "no files"), "w", encoding="utf-8"):
            pass                                        # the client could not take them, and plays
        code, answer, _ = self.start("--custom-files", folder)
        self.assertEqual((code, answer["files"], answer["files_problem"]), (0, 0, "own files by ID: found 0 times instead of once"))

    def test_all_own_files_or_no_start(self):
        """The launcher asks this way first: it has to tell the proxy before the game runs."""
        code, answer, _ = self.start("--custom-files", self.own("5;a.blp\n", "a.blp"), "--all-files")
        self.assertEqual((code, answer["files"]), (0, 1))
        with mock.patch.object(nativeclient.subprocess, "Popen", side_effect=AssertionError("started")):
            for rows in ("5;a.blp\nnonsense\n", "nonsense\n"):
                code, answer, _ = self.start("--custom-files", self.own(rows, "a.blp"), "--all-files")
                self.assertEqual((code, answer["code"], answer["files_skipped"]), (20, 20, 1))

    def test_the_start_goes_on_without_own_files(self):
        code, answer, seen = self.start()
        self.assertEqual((code, "files" in answer, "files" in seen["orders"]), (0, False, False))
        folder = self.own("5;../../secret\n")
        os.mkdir(os.path.join(folder, "files"))
        for path, skipped in ((folder, 1), (os.path.join(self.tmp, "none"), 0), (self.tmp, 0)):
            code, answer, seen = self.start("--custom-files", path)
            self.assertEqual((code, answer["files"], answer["files_skipped"], "files" in seen["orders"]), (0, 0, skipped, False))
            self.assertTrue(answer["files_problem"])
        with mock.patch.object(nativeclient, "ORDERS", 500):       # more than the library reads
            code, answer, seen = self.start("--custom-files", self.own("5;" + "x" * 90 + "\n", "x" * 90))
        self.assertEqual((code, answer["files_problem"], "files" in seen["orders"]), (0, "too many own files", False))
        with mock.patch.object(nativeclient, "custom_files", wraps=nativeclient.custom_files) as asked:
            self.start("--custom-files", folder)               # what the client writes to may not lie in the folder
        self.assertEqual(asked.call_args.args[1:4], (self.game.folder, os.path.join(self.mine(), "home"), os.path.join(self.mine(), "tmp")))
        self.assertEqual(os.path.dirname(asked.call_args.args[4]), self.mine())

    def test_links_into_another_installation(self):
        """Nothing is prepared, deleted or written, neither there nor here."""
        for name in ("_classic_era_", "Data", "_classic_era_/WTF"):
            with self.subTest(name=name):
                link, theirs = self.other_installation(name)
                code, answer = self.command("start", "--library", self.library, "--data", self.data, "--portal", "127.0.0.1:1", "--direct")
                self.assertEqual((code, answer["link"]), (common.STORAGE, name))
                self.assertEqual(self.files(os.path.realpath(link)), theirs)
                self.prepared.assert_not_called()
                self.assertFalse(os.path.exists(self.data))
                os.unlink(link)
                if os.path.lexists(link + "-aside"):
                    os.rename(link + "-aside", link)
                shutil.rmtree(os.path.join(self.tmp, "another game"))

    def test_the_game_folder_through_a_link(self):
        real, link = self.game.folder, os.path.join(self.tmp, "my game")
        os.symlink(real, link)
        self.game.folder = link
        try:
            with mock.patch.object(self, "mine", lambda: Start.mine(self, real)):
                self.assertEqual(self.start()[2]["folder"], real)
        finally:
            self.game.folder = real

    def test_an_interrupted_addition(self):
        """Stopped after an index got its name: taken back under the lock before the start, and then the files are missing."""
        game = madeup.Game(os.path.join(self.tmp, "interrupted"))
        before = game.state()

        def stop(name):
            if name == "index 0f":
                raise Stop
        with self.assertRaises(Stop):
            nativeclient.storage.add(game.folder, game.deliver(os.path.join(self.tmp, "files 2")), stop)
        copy = app.paths(game.folder)[1]
        shutil.copytree(self.copy, copy, dirs_exist_ok=True)
        self.prepared.return_value = {"changed": False, "app": copy}
        self.game = game
        with mock.patch.object(app, "difference", return_value=None), mock.patch.object(app, "original_problem", return_value=None):
            answer = self.command("check", "--library", self.library)[1]
        self.assertEqual((answer["ready"], answer["recovery_wanted"], answer["copy_state"]), (False, True, "ready"))
        args = ("start", "--library", self.library, "--data", self.data, "--portal", "127.0.0.1:1", "--direct")
        with mock.patch.object(nativeclient, "refuse_if_used", side_effect=common.ClientError(common.IN_USE, "in use")):
            self.assertEqual(self.command(*args)[0], common.IN_USE)             # (not while somebody works with the data)
        code, answer = self.command(*args)
        self.assertEqual((code, answer["missing"]), (common.NOT_READY, len(game.gone)))
        self.assertFalse(os.path.exists(os.path.join(self.data, "native-client")))
        self.assertEqual({k: v for k, v in game.state().items() if k.startswith("Data/data/")},
                         {k: v for k, v in before.items() if k.startswith("Data/data/")})
        self.assertEqual(self.command("recover")[1]["recovered"], False)

    def test_client_refuses(self):
        os.makedirs(os.path.join(self.mine(), "home"), 0o700)
        os.chmod(self.data, 0o700)
        with open(os.path.join(self.mine(), "home", "fail"), "w", encoding="utf-8"):
            pass
        code, answer, _ = self.start()
        self.assertEqual((code, answer["client_code"]), (common.NOT_STARTED, 74))
        self.assertIn("seed", answer["message"])

    def test_not_ready(self):
        args = ("start", "--library", self.library, "--data", self.data, "--portal", "127.0.0.1:1", "--direct")
        path = os.path.join(self.tmp, "login")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o644), "w", encoding="utf-8") as f:
            f.write(WORD)
        os.chmod(path, 0o644)
        self.assertEqual(self.command(*args, "--login", path)[0], common.FILES)
        self.assertEqual(self.command(*args, "--login", "-", given="")[0], common.FILES)
        with mock.patch.object(nativeclient, "programs_in", return_value=["x"]):
            self.assertEqual(self.command(*args)[0], common.IN_USE)
        with mock.patch.object(nativeclient.storage, "missing", return_value=[{}]):
            self.assertEqual(self.command(*args)[1]["missing"], 1)
        self.game.write("Data/data/CASCRepair.mrk", b"0")
        self.assertEqual(self.command(*args)[1]["code"], common.NOT_READY)
        self.command("add", "--from", self.tmp)
        with mock.patch.object(nativeclient.storage, "data_problem", return_value="cut off"):
            self.assertEqual(self.command(*args)[1]["message"], "cut off")
        self.prepared.side_effect = common.ClientError(common.WRONG_APP, "no original")
        self.assertEqual(self.command(*args)[0], common.WRONG_APP)

    def test_the_copy_is_checked_at_every_start(self):
        """The real check: a copy that is not what we built never runs. Without the original there is nothing to compare
        with; with it a new copy is built in its place, and that one runs."""
        mock.patch.stopall()
        ran = os.path.join(self.tmp, "ran")
        path = os.path.join(self.copy, "Contents", "MacOS", app.PROGRAM)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!/bin/sh\ntouch '{ran}'\n")
        with open(os.path.join(self.copy, "Contents", "Info.plist"), "wb") as f:
            plistlib.dump({"CFBundleIdentifier": app.IDENTIFIER, "EmberkinRecipe": app.recipe(self.original, common.read(self.library))}, f)
        args = ("start", "--library", self.library, "--data", self.data, "--portal", "127.0.0.1:1", "--direct", "--login", "-")
        foreign, aside, started = common.read(path), os.path.join(self.tmp, "aside.app"), []

        def popen(command, **kw):
            started.append(common.read(command[0]))
            raise OSError("this test starts nothing")
        for original in (False, True):
            if not original:
                os.rename(self.original, aside)
            else:
                os.rename(aside, self.original)
            with self.subTest(original=original), mock.patch.object(common, "_uses", return_value=[]), \
                    mock.patch.object(nativeclient, "need_mac"), mock.patch.object(app, "_codesign", return_value=(True, "")), \
                    mock.patch.object(nativeclient.subprocess, "Popen", popen):
                self.assertEqual(common.read(path), foreign)
                self.assertEqual(self.command(*args, given=WORD)[0], common.UNEXPECTED if original else common.WRONG_APP)
                self.assertEqual(started, [app.add_library(program(), app.LOAD_PATH)] if original else [])
                self.assertEqual(common.read(path) == foreign, not original)
                self.assertFalse(os.path.exists(ran))

    def test_two_game_folders(self):
        """Nothing in common: neither the state nor the logs of the last start."""
        other = madeup.Game(os.path.join(self.tmp, "other")).folder
        folders = [nativeclient._start_folder(self.data, game) for game in (self.game.folder, other, self.game.folder)]
        self.assertEqual(folders[0][:2], folders[2][:2])
        self.assertEqual(len({f for start in folders for f in start}), 7)

    def test_nothing_through_links(self):
        """Something else in the place of our folder is neither followed nor changed, and old starts are cleaned up in it only."""
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "start-old"))
        os.chmod(elsewhere, 0o755)
        with open(os.path.join(elsewhere, "start-old", "start.plist"), "w", encoding="utf-8") as f:
            f.write("not ours")
        os.makedirs(self.data)
        os.symlink(elsewhere, os.path.join(self.data, "native-client"))
        args = ("start", "--library", self.library, "--data", self.data, "--portal", "127.0.0.1:1", "--direct")
        self.assertEqual(self.command(*args)[0], common.FILES)
        os.unlink(os.path.join(self.data, "native-client"))
        for i in range(nativeclient.KEEP + 3):
            nativeclient._start_folder(self.data, self.game.folder)
        os.symlink(os.path.join(elsewhere, "start-old"), os.path.join(self.mine(), "start-0"))
        nativeclient._start_folder(self.data, self.game.folder)
        kept = [n for n in os.listdir(self.mine()) if n.startswith("start-") and n != "start-0"]
        self.assertEqual(len(kept), nativeclient.KEEP)
        self.assertEqual(common.read(os.path.join(elsewhere, "start-old", "start.plist")), b"not ours")
        self.assertEqual(os.stat(elsewhere).st_mode & 0o777, 0o755)

    def test_orders_of_a_killed_start_are_removed(self):
        _, _, folder = nativeclient._start_folder(self.data, self.game.folder)
        with open(os.path.join(folder, "start.plist"), "w", encoding="utf-8") as f:
            f.write(WORD)
        nativeclient._start_folder(self.data, self.game.folder)
        self.assertEqual(os.listdir(folder), [])


class CustomFiles(unittest.TestCase):
    """The same rules as in CustomFileMappings.cs, for the same folder."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = os.path.join(self.tmp, "set")
        self.files = os.path.join(self.root, "files")
        for name in ("a.blp", "sub/b.blp", "Sub 2/ü.m2"):
            self.put("files/" + name)

    def put(self, name, data=b"x"):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def names(self, *rows, skipped=0, apart=()):
        self.put("mappings/m.txt", "\n".join(rows).encode())
        got, why, left = nativeclient.custom_files(self.root, *apart)
        self.assertEqual((left, got is None), (skipped, why is not None), why)
        if got:
            self.assertEqual(got["folder"], self.files)
        return got["names"] if got else None

    def test_rows(self):
        self.assertEqual(self.names("7;a.blp", "", "  8 ; sub\\b.blp ", "2147483647;Sub 2/ü.m2"),
                         {"7": "a.blp", "8": "sub/b.blp", "2147483647": "Sub 2/ü.m2"})
        self.put("mappings/m.txt", b"\xef\xbb\xbf7;a.blp\r\n8;sub/b.blp\r\n")                 # (as Windows writes it)
        self.assertEqual(nativeclient.custom_files(self.root)[0]["names"], {"7": "a.blp", "8": "sub/b.blp"})

    def test_a_bad_row_leaves_its_neighbours(self):
        os.symlink("a.blp", os.path.join(self.files, "link.blp"))
        os.symlink("sub", os.path.join(self.files, "way"))
        os.symlink("/etc", os.path.join(self.files, "out"))
        os.mkfifo(os.path.join(self.files, "pipe"))
        with open(os.path.join(self.tmp, "secret"), "wb"):
            pass
        for row in ("0;a.blp", "-7;a.blp", "+7;a.blp", "07;a.blp", "2147483648;a.blp", "99999999999;a.blp", "x;a.blp", ";a.blp", "7", "7;", "7;a.blp;b",
                    "٧;a.blp", "7;../secret", "7;../../secret", "7;sub/../../../secret", "7;/etc/hosts", "7;" + os.path.join(self.files, "a.blp"),
                    "7;./a.blp", "7;sub//b.blp", "7;sub", "7;sub/", "7;gone.blp", "7;link.blp", "7;way/b.blp", "7;out/hosts", "7;pipe", "7;C:\\a.blp",
                    "7;a.blp:x", "7;a.blp.", "7;a\0.blp", '7;"a.blp"', "7;a*.blp", "7;" + "x" * 300):
            with self.subTest(row=row):
                self.assertEqual(self.names("5;a.blp", row, "6;sub/b.blp", skipped=1), {"5": "a.blp", "6": "sub/b.blp"})
        self.put("mappings/m.txt", b"5;a.blp\n7;a\xff.blp\n")
        self.assertEqual(nativeclient.custom_files(self.root)[::2], ({"folder": self.files, "names": {"5": "a.blp"}}, 1))

    def test_the_first_row_for_an_id_counts(self):
        self.put("mappings/z.txt", b"7;a.blp\n9;a.blp\n")
        self.put("mappings/ignored.md", b"10;a.blp\n")
        self.assertEqual(self.names("7;sub/b.blp", "7;a.blp", skipped=2), {"7": "sub/b.blp", "9": "a.blp"})

    def test_a_path_is_259_bytes_at_most(self):
        room = nativeclient.LONGEST_PATH - len(os.fsencode(self.files)) - 1
        for extra in (0, 1):
            name = "ü" + "x" * (room - 2 + extra)
            self.put("files/" + name)
            self.assertEqual(self.names("7;" + name, skipped=extra), None if extra else {"7": name})

    def test_mapping_files(self):
        self.names("7;a.blp")
        os.symlink("m.txt", os.path.join(self.root, "mappings", "a.txt"))
        os.mkfifo(os.path.join(self.root, "mappings", "b.txt"))         # (empty, and does not wait)
        os.mkdir(os.path.join(self.root, "mappings", "c.txt"))
        self.assertEqual(self.names("7;a.blp", skipped=2), {"7": "a.blp"})

    def test_too_many(self):
        most = nativeclient.MOST_FILES
        self.assertEqual(len(self.names(*(f"{i};a.blp" for i in range(1, most + 1)))), most)
        self.assertIsNone(self.names(*(f"{i};a.blp" for i in range(1, most + 2))))

    def test_folders(self):
        self.names("7;a.blp")
        for name in ("files", "mappings"):              # a link in its place, a file, nothing
            path, aside = os.path.join(self.root, name), os.path.join(self.tmp, "aside")
            os.rename(path, aside)
            self.assertIsNone(nativeclient.custom_files(self.root)[0])
            os.symlink(aside, path)
            self.assertIsNone(nativeclient.custom_files(self.root)[0])
            os.unlink(path)
            self.put(name)
            self.assertIsNone(nativeclient.custom_files(self.root)[0])
            os.unlink(path)
            os.rename(aside, path)
        os.symlink(self.root, os.path.join(self.tmp, "link"))           # to the whole folder: read as what it is
        self.assertEqual(nativeclient.custom_files(os.path.join(self.tmp, "link"))[0]["folder"], self.files)
        odd = os.path.join(self.tmp, 'a"b')                             # it would end the name in the sandbox's rule
        shutil.copytree(self.root, odd)
        self.assertIsNone(nativeclient.custom_files(odd)[0])

    def test_nothing_the_client_writes_to_lies_in_it(self):
        inside, beside = os.path.join(self.files, "game"), os.path.join(self.tmp, "game")
        self.assertIsNone(self.names("7;a.blp", apart=(beside, inside)))
        self.assertIsNone(self.names("7;a.blp", apart=(self.files.upper(),)))
        self.assertEqual(self.names("7;a.blp", apart=(beside, self.root, self.files + "2")), {"7": "a.blp"})


class Commands(Case):
    def test_check_and_missing(self):
        with mock.patch.object(app, "_codesign", return_value=(True, "")):
            code, answer = self.command("check", "--library", self.library)
            self.assertEqual((code, answer["ready"], answer["copy_state"], answer["missing"]), (0, False, "none", len(self.game.gone)))
            self.assertIs(answer["recovery_wanted"], False)
            source = self.game.deliver(os.path.join(self.tmp, "files"))
            self.assertEqual(self.command("missing")[1]["count"], len(self.game.gone))
            self.assertEqual(self.command("add", "--from", source)[1]["added"], len(self.game.gone))
            self.assertEqual(self.command("prepare", "--library", self.library)[1]["changed"], True)
            self.assertEqual(self.command("check", "--library", self.library)[1]["ready"], True)
            self.assertEqual(self.command("check", "--library", self.library, "--files")[1]["files"], [])
            with mock.patch.object(nativeclient.storage, "data_problem", return_value="cut off"):
                answer = self.command("check", "--library", self.library)[1]
                self.assertEqual((answer["ready"], answer["data_problem"]), (False, "cut off"))
        self.assertEqual(self.command("missing")[1]["files"], [])

    def test_unexpected_error_is_json_too(self):
        with mock.patch.object(nativeclient.storage, "game_row", side_effect=ValueError("secret " + WORD)):
            code, answer = self.command("missing")
        self.assertEqual(code, 1)
        self.assertNotIn(WORD, answer["message"])

    def test_addresses(self):
        self.assertEqual(nativeclient.address("127.0.0.1:1119"), "127.0.0.1:1119")
        for text in ("192.0.2.1:1119", "127.0.0.2:1119", "example.com:80", "127.0.0.1", "127.0.0.1:0", "127.0.0.1:70000", "256.0.0.1:1", '1.1.1.1:1"', "1.1.1.1:1\n"):
            with self.assertRaises(nativeclient.argparse.ArgumentTypeError):
                nativeclient.address(text)

    def test_portal(self):
        path = os.path.join(self.game.folder, "_classic_era_", "WTF", "Config.wtf")
        nativeclient.set_portal(self.game.folder, "127.0.0.1:5")
        self.assertEqual(common.read(path), b'SET portal "127.0.0.1:5"\n')
        with open(path, "wb") as f:
            f.write(b'SET gxApi "metal"\r\nset PORTAL "eu"\r\nSET portalX "1"\r\n')
        nativeclient.set_portal(self.game.folder, "127.0.0.1:6")
        self.assertEqual(common.read(path), b'SET portal "127.0.0.1:6"\r\nSET gxApi "metal"\r\nSET portalX "1"\r\n')
        time = os.stat(path).st_mtime_ns
        nativeclient.set_portal(self.game.folder, "127.0.0.1:6")
        self.assertEqual(os.stat(path).st_mtime_ns, time)


def tools():
    return sys.platform == "darwin" and os.uname().machine == "arm64" and \
        subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True, check=False).returncode == 0


@unittest.skipUnless(tools(), "needs a Mac with Apple silicon and Apple's command line tools")
class Library(unittest.TestCase):
    def test_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "test")
            subprocess.run(["xcrun", "clang", "-arch", "arm64", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-fblocks",
                            "-framework", "CoreFoundation", "-framework", "Foundation", "-framework", "SystemConfiguration", "-lobjc",
                            "-DEMBERKINPATCH_TEST", "-o", out, os.path.join(HERE, "test_library.c")], check=True)
            done = subprocess.run([out, os.path.realpath(tmp)], capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("all good", done.stdout)


if __name__ == "__main__":
    unittest.main()
