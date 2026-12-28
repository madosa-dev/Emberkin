"""Data files: runs on Linux and macOS, with a made-up game folder."""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import madeup
import common
import storage as st


class Stop(BaseException):
    """like a power cut: nothing after it runs, no cleaning up"""


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())      # (/var is a link on a Mac)
        self.addCleanup(shutil.rmtree, self.tmp)
        self.game = madeup.Game(os.path.join(self.tmp, "game"))
        self.source = self.game.deliver(os.path.join(self.tmp, "files"))
        # (whatever else runs on the computer is no part of these tests)
        patch = mock.patch.object(common, "_uses", return_value=[])
        self.uses = patch.start()
        self.addCleanup(patch.stop)

    def refused(self, code, call, *args, **kw):
        with self.assertRaises(common.ClientError) as e:
            call(*args, **kw)
        self.assertEqual(e.exception.code, code, e.exception)
        return e.exception

    def whole(self):
        """every file is there with its content, the client's tables agree"""
        s = st.Storage(self.game.folder)
        for name, (key, data) in self.game.what.items():
            if name in self.game.gone or name.startswith(("both", "windows", "download")):
                self.assertEqual(s.raw(key), data, name)
        shmem = st.Shmem(common.read(os.path.join(s.folder, "shmem")))
        self.assertEqual(shmem.versions(), [s.index[b][0] for b in range(16)])
        used = sum(size + 30 for size in (len(self.game.what[n][1]) for n in self.game.gone)) + 480
        self.assertEqual([t for t in shmem.free() if t[1] >> 30 == 1], [((1 << 30) - used, (1 << 30) + used)])
        self.assertEqual(shmem.free(), sorted(shmem.free(), key=lambda t: t[0]))
        self.assertEqual(st.check_storage(s), 2)
        self.assertEqual([n for n in os.listdir(s.data) if n.startswith(".emberkin")], [])


class Structures(unittest.TestCase):
    def test_checksum(self):            # (the values in lookup3.c)
        self.assertEqual(st.hashlittle2(b""), (0xDEADBEEF, 0xDEADBEEF))
        self.assertEqual(st.hashlittle2(b"", 0, 0xDEADBEEF), (0xBD5B7DDE, 0xDEADBEEF))
        self.assertEqual(st.hashlittle2(b"Four score and seven years ago"), (0x17770551, 0xCE7226E6))
        self.assertEqual(st.hashlittle2(b"Four score and seven years ago", 1)[0], 0xCD628161)

    def test_index_entry(self):
        e = st.entry(bytes(range(16)), 777, 0x3ABCDEF0, 12345)
        self.assertEqual((len(e), st.place_of(e)), (18, (777, 0x3ABCDEF0, 12345)))

    def test_blte(self):
        for chunks in (0, 2):
            key, data = madeup.blte(b"some text " * 30, chunks)
            self.assertTrue(st.check_blte(data, key, len(data)))
            self.assertEqual(st.unpack_blte(data), b"some text " * 30)
            for i in range(0, len(data), 7):
                self.assertFalse(st.check_blte(data[:i] + bytes([data[i] ^ 1]) + data[i + 1:], key), i)
            self.assertFalse(st.check_blte(data[:-1], key))
            self.assertFalse(st.check_blte(data + b"x", key))
        self.assertFalse(st.check_blte(b"", bytes(16)))


    def test_patch_list(self):
        head = b"PA\2\20\20\20\20\0\2\2" + bytes(40) + b"\3abc" + bytes(72)
        key = madeup.hashlib.md5(head).digest()
        self.assertTrue(st.check_patch_list(head + b"blocks", key))
        self.assertFalse(st.check_patch_list(head[:-1] + b"xblocks", key))


class Missing(Case):
    def test_only_what_this_installation_needs(self):
        got = st.missing(self.game.folder)
        want = {self.game.what[n][0].hex(): len(self.game.what[n][1]) for n in self.game.gone}
        self.assertEqual({f["key"]: f["size"] for f in got}, want)
        for f in got:
            self.assertEqual(f["offset"], self.game.places.get(f["key"]))
            name = f["archive"] or f["key"]
            self.assertEqual(f["path"], f"data/{name[:2]}/{name[2:4]}/{name}")
        self.assertEqual(sum(f["archive"] == self.game.cdn_archive for f in got), len(got[::2]))

    def test_without_the_archive_lists(self):
        shutil.rmtree(os.path.join(self.game.data, "indices"))
        self.assertEqual({f["archive"] for f in st.missing(self.game.folder)}, {None})

    def test_other_folders(self):
        self.refused(common.WRONG_GAME, st.missing, self.tmp)
        path = os.path.join(self.game.folder, ".build.info")
        text = common.read(path)
        with open(path, "wb") as f:
            f.write(text.replace(common.BUILD.encode(), b"1.15.0.1"))
        self.refused(common.WRONG_GAME, st.missing, self.game.folder)

    def test_damaged_tables(self):
        keep = self.game.state()
        idx = "Data/data/05%08x.idx" % 8
        for name, data in ((idx, None), (idx, keep[idx][:50]), (idx, keep[idx][:45] + b"\xFF" + keep[idx][46:]),
                           (idx, b""), ("Data/data/data.000", b"")):
            with self.subTest(name=name, data=data and len(data)):
                path = os.path.join(self.game.folder, name)
                os.unlink(path) if data is None else self.game.write(name, data)
                self.refused(common.STORAGE, st.missing, self.game.folder)
                self.game.write(name, keep[name])
        config = next(n for n in keep if n.startswith("Data/config"))
        self.game.write(config, b"download = 1 2")
        self.refused(common.STORAGE, st.missing, self.game.folder)


class Add(Case):
    def test_adds_and_does_it_once(self):
        size = sum(len(self.game.what[n][1]) for n in self.game.gone)
        before = self.game.state()
        self.assertEqual(st.add(self.game.folder, self.source), {"added": len(self.game.gone), "bytes": size})
        self.whole()
        after = self.game.state()
        for name, data in before.items():       # nothing that was there has changed, but the table of free space
            if name != "Data/data/shmem":
                self.assertEqual(after[name], data, name)
        self.assertEqual(st.missing(self.game.folder), [])
        self.assertEqual(st.add(self.game.folder, self.source), {"added": 0, "bytes": 0})
        self.assertEqual(self.game.state(), after)

    def test_later_files_go_into_another_archive(self):
        with mock.patch.object(st, "needed", return_value=[]):
            self.assertEqual(st.add(self.game.folder, self.source)["added"], 0)
        some = {bytes.fromhex(self.game.what[n][0].hex()): len(self.game.what[n][1]) for n in self.game.gone[:3]}
        with mock.patch.object(st, "needed", return_value=list(some.items())):
            self.assertEqual(st.add(self.game.folder, self.source)["added"], 3)
        self.assertEqual(st.add(self.game.folder, self.source)["added"], len(self.game.gone) - 3)
        s = st.Storage(self.game.folder)
        self.assertEqual({s.places[self.game.what[n][0][:9]][0] for n in self.game.gone}, {1, 2})
        self.assertEqual(st.check_storage(s), 3)

    def steps(self):
        out = []
        shutil.copytree(self.game.folder, os.path.join(self.tmp, "try"))
        st.add(os.path.join(self.tmp, "try"), self.source, out.append)
        return out

    def test_interrupted_at_every_step(self):
        steps, start = self.steps(), self.game.state()
        self.assertEqual(len(steps), 5 + 16 + 1)
        st.add(self.game.folder, self.source)
        done = self.game.state()
        for at in steps:
            with self.subTest(step=at):
                shutil.rmtree(self.game.folder)
                for name, data in start.items():
                    os.makedirs(os.path.dirname(os.path.join(self.game.folder, name)), exist_ok=True)
                    self.game.write(name, data)

                def stop(name, at=at):
                    if name == at:
                        raise Stop
                with self.assertRaises(Stop):
                    st.add(self.game.folder, self.source, stop)
                s = st.Storage(self.game.folder)        # the client would find all old files
                for name, (key, data) in self.game.what.items():
                    if name.startswith(("both", "windows")):
                        self.assertEqual(s.raw(key), data)
                now = self.game.state()
                for name, data in start.items():
                    if name != "Data/data/shmem":
                        self.assertEqual(now[name], data)
                with tempfile.TemporaryDirectory() as nothing:      # the next call takes it back, even if it then refuses
                    if at != "shmem written":
                        self.refused(common.FILES, st.add, self.game.folder, nothing)
                        self.assertEqual(self.game.state(), start)
                st.add(self.game.folder, self.source)
                self.assertEqual(self.game.state(), done)
                self.whole()

    def agree(self, s):
        """No open journal, and the table names the indexes that are there."""
        table = st.Shmem(common.read(os.path.join(s.folder, "shmem")))
        self.assertEqual(table.versions(), [s.index[b][0] for b in range(16)])
        self.assertFalse(st.recovery_wanted(s))
        self.assertIsNone(st.data_problem(s))

    def test_recovery_after_every_step(self):
        steps, start = self.steps(), self.game.state()
        shutil.copytree(self.game.folder, os.path.join(self.tmp, "start"))
        for at in steps:
            with self.subTest(step=at):
                shutil.rmtree(self.game.folder)
                shutil.copytree(os.path.join(self.tmp, "start"), self.game.folder)

                def stop(name, at=at):
                    if name == at:
                        raise Stop
                with self.assertRaises(Stop):
                    st.add(self.game.folder, self.source, stop)
                s = st.Storage(self.game.folder)
                begun = at != steps[0]                  # (before that there is only a file of ours, which add() overwrites)
                self.assertEqual((st.recovery_wanted(s), st.settle(s)), (begun, begun))
                s = st.Storage(self.game.folder)
                self.agree(s)
                self.assertFalse(st.settle(s))
                gone = len(st.missing(self.game.folder))
                if at == "shmem written":               # (everything was in place: only the note had to go)
                    self.assertEqual(gone, 0)
                else:
                    self.assertEqual((gone, self.game.state()), (len(self.game.gone), start))

    def test_indexes_and_table_disagree(self):
        """without a journal: the versions are written once every entry has proved to be in use"""
        st.add(self.game.folder, self.source)
        done, path = self.game.state(), os.path.join(self.game.archive_folder, "shmem")
        self.agree(st.Storage(self.game.folder))
        table = st.Shmem(common.read(path))
        now = table.versions()
        table.set_versions([now[0] - 1, *now[1:]])
        self.game.write("Data/data/shmem", table.d)
        s = st.Storage(self.game.folder)
        self.assertTrue(st.recovery_wanted(s))
        self.assertTrue(st.settle(s))
        self.agree(st.Storage(self.game.folder))
        self.assertEqual(self.game.state(), done)
        table.set_versions([now[0] + 1, *now[1:]])      # an index that is not there: nothing of ours, nothing to repair
        self.game.write("Data/data/shmem", table.d)
        changed = self.game.state()
        self.assertIsNotNone(st.data_problem(st.Storage(self.game.folder)))
        self.refused(common.STORAGE, st.add, self.game.folder, self.source)
        self.assertEqual(self.game.state(), changed)

    def test_rollback_requires_the_same_archive_backup_and_previous_indexes(self):
        def stop(name):
            if name == "index 0f":
                raise Stop

        with self.assertRaises(Stop):
            st.add(self.game.folder, self.source, stop)
        for name, value in (("Data/data/data.001", b"another archive"), ("Data/.emberkin-shmem.old", b"truncated"),
                            ("Data/data/0000000003.idx", None)):
            with self.subTest(name=name):
                original = self.game.state()[name]
                if value is None:
                    os.unlink(os.path.join(self.game.folder, name))
                else:
                    self.game.write(name, value)
                changed = self.game.state()
                self.refused(common.STORAGE, st.add, self.game.folder, self.source)
                self.assertEqual(self.game.state(), changed)
                self.game.write(name, original)
        st.add(self.game.folder, self.source)
        self.whole()

    def test_killed(self):
        """the same with a real SIGKILL"""
        code = ("import sys,os,signal;sys.path[:0]=[%r,%r];import madeup,common,storage;common._uses=lambda:[]\n"
                "storage.add(%r,%r,lambda n:n==sys.argv[1] and os.kill(os.getpid(),signal.SIGKILL))"
                % (madeup.HERE, os.path.dirname(madeup.HERE), self.game.folder, self.source))
        for at in ("archive written", "space reserved", "index 09"):
            done = subprocess.run([sys.executable, "-c", code, at], capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, -signal.SIGKILL, done.stderr)
        st.add(self.game.folder, self.source)
        self.whole()

    def test_an_archive_created_during_add_is_never_replaced_or_removed(self):
        def other(name):
            if name == "note written":
                self.game.write("Data/data/data.001", b"another program")

        self.refused(common.STORAGE, st.add, self.game.folder, self.source, other)
        self.assertEqual(self.game.state()["Data/data/data.001"], b"another program")

    def test_errors_take_everything_back(self):
        start = self.game.state()
        for function, times in (("replace", 20), ("link", 18)):
            real = getattr(os, function)
            for n in range(1, times + 1):
                count = [0]

                def fails(a, b, n=n, count=count, real=real):
                    count[0] += 1
                    if count[0] == n:
                        raise OSError(28, "No space left on device")
                    real(a, b)
                with self.subTest(function=function, n=n), mock.patch.object(os, function, fails):
                    with self.assertRaises(common.ClientError if (function, n) == ("link", 1) else OSError):       # (the first one tries it out)
                        st.add(self.game.folder, self.source)
                    self.assertEqual(self.game.state(), start)
        st.add(self.game.folder, self.source)
        self.whole()

    def test_client_ran_after_the_interruption(self):
        """its state counts then: nothing of it is taken back"""
        def stop(name):
            if name == "index 0f":
                raise Stop
        with self.assertRaises(Stop):
            st.add(self.game.folder, self.source, stop)
        path = os.path.join(self.game.archive_folder, "shmem")
        shmem = st.Shmem(common.read(path))
        shmem.set_versions([st.Storage(self.game.folder).index[b][0] for b in range(16)])
        with open(path, "wb") as f:
            f.write(shmem.d)
        self.assertEqual(st.add(self.game.folder, self.source)["added"], 0)
        self.whole()

    def test_client_ran_with_half_of_the_indexes(self):
        """as the real one did: it kept the newest indexes and gave the room of what they do not name back"""
        def stop(name):
            if name == "index 07":
                raise Stop
        with self.assertRaises(Stop):
            st.add(self.game.folder, self.source, stop)
        s = st.Storage(self.game.folder)
        shmem = st.Shmem(common.read(os.path.join(s.folder, "shmem")))
        shmem.set_versions([s.index[b][0] for b in range(16)])
        table = shmem.free()
        used = [(1, i * 30, 30) for i, k in st.segment_entries(1) if k in s.places] + [p for p in s.places.values() if p[0] == 1 and p[2] > 30]
        length = next(place & 0x3FFFFFFF for _, place in table if place >> 30 == 1)
        table = [t for t in table if t[1] >> 30 != 1] + [(st.SEGMENT, 1 << 30)]
        shmem.n = len(table)
        for i, (size, place) in enumerate(table):
            shmem.d[shmem.sizes + 5 * i:shmem.sizes + 5 * i + 5] = size.to_bytes(5, "big")
            shmem.d[shmem.places + 5 * i:shmem.places + 5 * i + 5] = place.to_bytes(5, "big")
        shmem.take(0, 0, 0)
        for segment, offset, size in used:
            shmem.take(segment, offset, size)
        self.assertGreater(length, sum(u[2] for u in used))
        self.game.write("Data/data/shmem", shmem.d)
        s = st.Storage(self.game.folder)
        self.assertEqual([(a, i) for a, i, _ in st.lost_starts(s)], [(1, i) for i in range(8, 16)])
        self.assertTrue(st.repair_wanted(s))
        self.assertLess(st.add(self.game.folder, self.source)["added"], len(self.game.gone))
        s = st.Storage(self.game.folder)
        self.assertFalse(st.repair_wanted(s))
        self.assertEqual((st.missing(self.game.folder), st.damaged(s), st.check_storage(s)), ([], [], 3))
        places = sorted((a << 30 | o, n) for a, o, n in s.places.values())
        free = [(place, size) for size, place in st.Shmem(common.read(os.path.join(s.folder, "shmem"))).free()]
        both = sorted(places + free)
        for (a, n), (b, _) in zip(both, both[1:]):      # nothing is used twice, nothing free is in use
            self.assertLessEqual(a + n, b)

    def test_client_started_too_early(self):
        """it asks for a repair then; that goes only if everything else is whole"""
        mark = os.path.join(self.game.archive_folder, "CASCRepair.mrk")
        for name in ("added", "there already"):
            with self.subTest(files=name):
                self.game.write("Data/data/CASCRepair.mrk", b"0")
                st.add(self.game.folder, self.source)
                self.assertFalse(os.path.exists(mark))
                self.whole()
        self.game.write("Data/data/CASCRepair.mrk", b"0")
        s = st.Storage(self.game.folder)
        segment, offset, _ = s.places[self.game.what["both0"][0][:9]]
        with open(os.path.join(s.folder, f"data.{segment:03d}"), "r+b") as f:
            f.seek(offset + 35)
            f.write(b"????")
        start = self.game.state()
        e = self.refused(common.STORAGE, st.add, self.game.folder, self.source)
        self.assertEqual(e.details, {"damaged": [self.game.what["both0"][0][:9].hex()]})
        self.assertEqual(self.game.state(), start)

    def test_absent_and_damaged_files(self):
        start = self.game.state()
        a, b = (self.game.what[n][0].hex() for n in self.game.gone[:2])
        os.unlink(os.path.join(self.source, a))
        with open(os.path.join(self.source, b), "r+b") as f:
            f.seek(20)
            f.write(b"?")
        e = self.refused(common.FILES, st.add, self.game.folder, self.source)
        self.assertEqual(e.details, {"absent": [a], "wrong": [b]})
        self.assertEqual(self.game.state(), start)

    def test_symlinks_do_not_borrow_another_installations_data(self):
        before = self.game.state()
        for name in ("Data", "Data/data", "Data/data/shmem", "Data/data/data.000", "Data/data/0000000003.idx"):
            with self.subTest(name=name):
                path = os.path.join(self.game.folder, name)
                target = os.path.join(self.tmp, "other")
                os.rename(path, target)
                os.symlink(os.path.abspath(target), path)
                self.refused(common.STORAGE, st.add, self.game.folder, self.source)
                os.unlink(path)
                os.rename(target, path)
                self.assertEqual(self.game.state(), before)

    def test_no_space(self):
        start = self.game.state()
        with mock.patch.object(shutil, "disk_usage", return_value=mock.Mock(free=st.SPACE_LEFT + 100)):
            self.refused(common.NO_SPACE, st.add, self.game.folder, self.source)
        self.assertEqual(self.game.state(), start)

    def test_unknown_storage_is_left_alone(self):
        shmem = common.read(os.path.join(self.game.archive_folder, "shmem"))
        archive = common.read(os.path.join(self.game.archive_folder, "data.000"))
        for name, data in (("shmem", b"\5" + shmem[1:]), ("shmem", shmem[:900]), ("shmem", shmem[:0x110] + b"\x63" + shmem[0x111:]),
                           ("data.000", bytes([archive[0] ^ 1]) + archive[1:]), ("data.002", archive)):
            with self.subTest(name=name):
                old = self.game.state()
                self.game.write("Data/data/" + name, data)
                start = self.game.state()
                self.refused(common.STORAGE, st.add, self.game.folder, self.source)
                self.assertEqual(self.game.state(), start)
                shutil.rmtree(self.game.folder)
                for n, d in old.items():
                    os.makedirs(os.path.dirname(os.path.join(self.game.folder, n)), exist_ok=True)
                    self.game.write(n, d)


class InUse(Case):
    def shmem(self, change):
        path = os.path.join(self.game.archive_folder, "shmem")
        data = bytearray(common.read(path))
        change(data)
        self.game.write("Data/data/shmem", data)

    def test_a_live_file_in_free_space(self):
        """The first free part starts at 480: there lies the first file. Accepted, the client would write over it."""
        def change(data):
            data[0x170 + 1090 * 5:0x175 + 1090 * 5] = (480).to_bytes(5, "big")

        for before in (True, False):            # an addition refuses, and what was added before is not called healthy
            with self.subTest(before=before):
                if not before:
                    st.add(self.game.folder, self.source)
                good = common.read(os.path.join(self.game.archive_folder, "shmem"))
                self.shmem(change)
                self.assertIn("free space", st.data_problem(st.Storage(self.game.folder)))
                state = self.game.state()
                self.refused(common.STORAGE, st.add, self.game.folder, self.source)
                self.assertEqual(self.game.state(), state)
                self.game.write("Data/data/shmem", good)
                self.assertIsNone(st.data_problem(st.Storage(self.game.folder)))

    def test_new_entries_against_the_new_table(self):
        """The table that is about to be written is checked too, not only the one that was there."""
        with mock.patch.object(st.Shmem, "take"):
            before = self.game.state()
            self.refused(common.STORAGE, st.add, self.game.folder, self.source)
        self.assertEqual({k: v for k, v in self.game.state().items() if ".emberkin-" not in k}, before)

    def test_a_cut_off_archive(self):
        st.add(self.game.folder, self.source)
        path = os.path.join(self.game.archive_folder, "data.001")
        os.truncate(path, 480)
        s = st.Storage(self.game.folder)
        self.assertEqual((st.missing(self.game.folder, s), st.repair_wanted(s)), ([], False))      # (these two do not see it)
        self.assertIn("cut off", st.data_problem(s))
        self.assertEqual(self.refused(common.STORAGE, st.add, self.game.folder, self.source).details, {"archives": ["data.001"]})
        os.unlink(path)
        self.assertIn("cut off", st.data_problem(st.Storage(self.game.folder)))
        os.unlink(os.path.join(self.game.archive_folder, "shmem"))
        self.assertIn("shmem", st.data_problem(st.Storage(self.game.folder)))

    def test_a_disk_without_hard_links(self):
        before = self.game.state()
        with mock.patch.object(os, "link", side_effect=OSError(45, "Operation not supported")):
            e = self.refused(common.STORAGE, st.add, self.game.folder, self.source)
        self.assertTrue(e.details["no_links"])
        self.assertIn("own disk", str(e))
        self.assertEqual(self.game.state(), before)

    def test_names(self):
        inside = os.path.join(os.path.realpath(self.game.folder), "Data", "data", "shmem")
        for uses, programs in (([("Wow", "u", inside)], ["Wow"]), ([("Wow", "run", inside)], ["Wow"]), ([("mdworker", "r", inside)], None),
                               ([("Wow", "u", inside.replace("/game/", "/game2/"))], None),
                               ([("Battle.net", "run", "/Applications/Battle.net.app/Contents/MacOS/Battle.net")], ["Battle.net"]),
                               ([("Agent", "run", "/Users/Shared/Battle.net/Agent/Agent.8000/Agent.app/Contents/MacOS/Agent")], ["Battle.net"]),
                               ([("Battle.net.exe", "run", "/usr/bin/wine")], ["Battle.net"])):
            with self.subTest(uses=uses):
                self.uses.return_value = uses
                if programs is None:
                    common.refuse_if_used(self.game.folder)
                else:
                    self.assertEqual(self.refused(common.IN_USE, st.add, self.game.folder, self.source).details, {"programs": programs})

    def test_client_opens_during_staging(self):
        def other(name):
            if name == "archive written":
                self.uses.return_value = [("Wow", "u", os.path.join(self.game.archive_folder, "shmem"))]

        before = self.game.state()
        self.refused(common.IN_USE, st.add, self.game.folder, self.source, other)
        self.assertEqual({k: v for k, v in self.game.state().items() if ".emberkin-" not in k}, before)
        self.uses.return_value = []
        st.add(self.game.folder, self.source)
        self.whole()

    def test_external_change_during_staging(self):
        def other(name):
            if name == "archive written":
                self.game.write("Data/data/shmem", b"changed by another program")

        self.refused(common.STORAGE, st.add, self.game.folder, self.source, other)
        self.assertEqual(self.game.state()["Data/data/shmem"], b"changed by another program")

    def test_a_real_program(self):
        mock.patch.stopall()
        path = os.path.join(self.game.archive_folder, "shmem")
        for mode, seen in (("r+b", True), ("rb", False)):
            code = "import sys;f=open(sys.argv[1],sys.argv[2]);print('open',flush=True);sys.stdin.read()"
            with subprocess.Popen([sys.executable, "-c", code, path, mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as other:
                other.stdout.readline()
                self.assertEqual(bool(common.programs_in(self.game.folder)), seen)
                other.stdin.close()
        self.assertEqual(common.programs_in(self.game.folder), [])

    def test_one_command_at_a_time(self):
        with common.locked(self.game.folder):
            self.refused(common.IN_USE, st.add, self.game.folder, self.source)


class BuildInfo(Case):
    def path(self, name=".build.info"):
        return os.path.join(self.game.folder, name)

    def test_servers(self):
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                game = madeup.Game(os.path.join(self.tmp, "game" + str(len(newline))), newline=newline)
                path, original = os.path.join(game.folder, ".build.info"), common.read(os.path.join(game.folder, ".build.info"))
                self.assertTrue(st.localize_build_info(game.folder, "127.0.0.1:9"))
                new = common.read(path)
                ours = [i for i, line in enumerate(original.splitlines()) if line.endswith(b"|wow_classic_era")]
                self.assertEqual(len(ours), 1)          # every other line stays, byte for byte
                self.assertEqual([i for i, (a, b) in enumerate(zip(original.splitlines(True), new.splitlines(True), strict=True)) if a != b], ours)
                self.assertNotIn(b"cdn.invalid", new.splitlines()[ours[0]])
                self.assertEqual(new.count(newline.encode()), original.count(newline.encode()))
                row = st.game_row(game.folder)
                self.assertEqual((row["CDN Hosts"], row["CDN Servers"]), ("127.0.0.1:9", "http://127.0.0.1:9/?maxhosts=4"))
                self.assertEqual(common.read(path + ".emberkin-original"), original)
                self.assertFalse(st.localize_build_info(game.folder, "127.0.0.1:9"))
                self.assertTrue(st.localize_build_info(game.folder, "127.0.0.1:81"))
                self.assertEqual(common.read(path + ".emberkin-original"), original)
                self.assertEqual({k: v for k, v in st.game_row(game.folder).items() if "CDN" not in k},
                                 {k: v for k, v in row.items() if "CDN" not in k})

    def test_interrupted(self):
        """At the first name given the original is not saved yet, at the second it is and the file is still the old one."""
        original, real = common.read(self.path()), os.replace
        for n in (1, 2):
            done = []

            def replace(a, b, n=n, done=done):
                if len(done) == n - 1:
                    raise Stop
                real(a, b)
                done.append(os.path.basename(b))
            with self.subTest(n=n), mock.patch.object(os, "replace", replace), self.assertRaises(Stop):
                st.localize_build_info(self.game.folder, "127.0.0.1:9")
            self.assertEqual(done, [".build.info.emberkin-original"][:n - 1])
            self.assertEqual(common.read(self.path()), original)
            self.assertEqual(os.path.exists(self.path(".build.info.emberkin-original")), n == 2)
        self.assertEqual(common.read(self.path(".build.info.emberkin-original")), original)
        self.assertTrue(st.localize_build_info(self.game.folder, "127.0.0.1:9"))
        self.assertEqual(common.read(self.path(".build.info.emberkin-original")), original)
        self.assertEqual(sorted(n for n in os.listdir(self.game.folder) if n.startswith(".build")), [".build.info", ".build.info.emberkin-original"])

    def test_another_games_update(self):
        """Battle.net changes another game's row later: it stays, and the saved original is not written again."""
        original = common.read(self.path())
        st.localize_build_info(self.game.folder, "127.0.0.1:9")
        updated = common.read(self.path()).replace(b"2.5.1.1", b"2.5.1.2")
        self.assertNotEqual(updated, common.read(self.path()))
        self.game.write(".build.info", updated)
        self.assertFalse(st.localize_build_info(self.game.folder, "127.0.0.1:9"))
        self.assertEqual(common.read(self.path()), updated)
        self.assertTrue(st.localize_build_info(self.game.folder, "127.0.0.1:81"))
        self.assertEqual(common.read(self.path()), updated.replace(b"127.0.0.1:9", b"127.0.0.1:81"))
        self.assertEqual(common.read(self.path(".build.info.emberkin-original")), original)

    def test_a_useless_original_is_replaced(self):
        self.game.write(".build.info.emberkin-original", b"cut off")
        original = common.read(self.path())
        st.localize_build_info(self.game.folder, "127.0.0.1:9")
        self.assertEqual(common.read(self.path(".build.info.emberkin-original")), original)

    def servers(self, hosts, servers):
        """.build.info with other servers in our row"""
        lines = common.read(self.path()).split(b"\n")
        names = [c.split(b"!")[0] for c in lines[0].split(b"|")]
        i = next(i for i, line in enumerate(lines) if line.endswith(b"|wow_classic_era"))
        cells = lines[i].split(b"|")
        cells[names.index(b"CDN Hosts")], cells[names.index(b"CDN Servers")] = hosts, servers
        lines[i] = b"|".join(cells)
        return b"\n".join(lines)

    def test_servers_named_in_one_column_only(self):
        ours, real = b"http://127.0.0.1:9/?maxhosts=4", b"http://cdn.invalid/?maxhosts=4 https://other.invalid/?fallback=1"
        original, saved = self.path(".build.info.emberkin-original"), None
        for hosts, servers, kept in ((b"", real, True), (b"cdn.invalid", b"", True), (b"127.0.0.1:9", real, True), (b"cdn.invalid", ours, True),
                                     (b"", b"", True), (b"127.0.0.1:81", ours, False), (b"", ours, False), (b"127.0.0.1", b"", False)):
            with self.subTest(hosts=hosts, servers=servers):
                if os.path.exists(original):
                    os.unlink(original)
                data = self.servers(hosts, servers)
                self.game.write(".build.info", data)
                self.assertTrue(st.localize_build_info(self.game.folder, "127.0.0.1:9"))
                self.assertEqual(st.game_row(self.game.folder)["CDN Servers"].encode(), ours)
                self.assertEqual(os.path.exists(original), kept)
                if kept:
                    self.assertEqual(common.read(original), data)
        for before, now, wins in ((real, b"", False), (b"", real, True), (real, real + b" more.invalid", False)):
            with self.subTest(before=before, now=now):
                saved, data = self.servers(b"", before), self.servers(b"", now)
                self.game.write(".build.info.emberkin-original", saved)
                self.game.write(".build.info", data)
                st.localize_build_info(self.game.folder, "127.0.0.1:9")
                self.assertEqual(common.read(original), data if wins else saved)

    def test_an_original_with_another_first_line_is_kept(self):
        """Other line ends or one more column: its servers count all the same."""
        original = self.path(".build.info.emberkin-original")
        real, now = self.servers(b"cdn.invalid", b""), self.servers(b"", b"")
        lines = real.split(b"\n")
        wider = b"\n".join([lines[0] + b"|New!STRING:0", *(line + b"|" if line else line for line in lines[1:])])
        for name, saved in (("line ends", real.replace(b"\n", b"\r\n")), ("column", wider), ("unknown", b"something else")):
            with self.subTest(name=name):
                self.game.write(".build.info.emberkin-original", saved)
                self.game.write(".build.info", now)
                self.assertTrue(st.localize_build_info(self.game.folder, "127.0.0.1:9"))
                self.assertEqual(common.read(original), saved)

    def test_our_row_twice(self):
        data = common.read(self.path())
        self.game.write(".build.info", data + data.splitlines(True)[-1])
        self.refused(common.WRONG_GAME, st.localize_build_info, self.game.folder, "127.0.0.1:9")

    def test_unknown_form(self):
        self.game.write(".build.info", b"something else")
        self.refused(common.WRONG_GAME, st.localize_build_info, self.game.folder, "127.0.0.1:9")

    def test_json(self):
        json.dumps(st.missing(self.game.folder))


if __name__ == "__main__":
    unittest.main()
