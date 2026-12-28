"""The Mac's data files in a game folder that was installed on Windows.

The folder's own tables say which files a Mac with Apple silicon needs and which of them are not there: missing(). Any
source may deliver them, each as one file named by its key (BLTE, as Blizzard packs them). add() checks every one
against the hash that is its key and puts them into the local storage: one new archive, a new version of every index
and the table of free space, as the client itself keeps them (proven with the client, MAC-11 and MAC-12).

Interrupted anywhere, the old state stays usable: the archive and the indexes are new files, and the old ones stay.
The note .emberkin-add.json says what was begun; the next call takes it back before it does anything else.
"""

import contextlib
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import zlib

from common import (BUILD, FILES, FLAVOR, NO_SPACE, STORAGE, WRONG_GAME, ClientError, locked, read, refuse_if_used, refuse_links,
                    sha256, sync_folder, write_atomic)

PRODUCT = "wow_classic_era"
BUCKETS = 16
SEGMENT = 1 << 30                   # an archive's largest size; an index entry has 30 bits for the place in it
HEADER = 30                         # before each file in an archive
SPACE_LEFT = 256 << 20              # what stays free on the disk
DELETED = 3
M32 = 0xFFFFFFFF


# ------------------------------------------------------------------ checksums and small structures
def hashlittle2(data, pc=0, pb=0):
    """Bob Jenkins' lookup3 (public domain)."""
    def rot(x, k):
        return ((x << k) | (x >> (32 - k))) & M32
    n, p = len(data), 0
    a = b = c = (0xDEADBEEF + n + pc) & M32
    c = (c + pb) & M32
    if n == 0:
        return c, b
    while n > 12:
        x, y, z = struct.unpack_from("<3I", data, p)
        a, b, c = (a + x) & M32, (b + y) & M32, (c + z) & M32
        a = ((a - c) & M32) ^ rot(c, 4); c = (c + b) & M32
        b = ((b - a) & M32) ^ rot(a, 6); a = (a + c) & M32
        c = ((c - b) & M32) ^ rot(b, 8); b = (b + a) & M32
        a = ((a - c) & M32) ^ rot(c, 16); c = (c + b) & M32
        b = ((b - a) & M32) ^ rot(a, 19); a = (a + c) & M32
        c = ((c - b) & M32) ^ rot(b, 4); b = (b + a) & M32
        n, p = n - 12, p + 12
    x, y, z = struct.unpack("<3I", (data[p:] + bytes(12))[:12])
    a, b, c = (a + x) & M32, (b + y) & M32, (c + z) & M32
    c = ((c ^ b) - rot(b, 14)) & M32
    a = ((a ^ c) - rot(c, 11)) & M32
    b = ((b ^ a) - rot(a, 25)) & M32
    c = ((c ^ b) - rot(b, 16)) & M32
    a = ((a ^ c) - rot(c, 4)) & M32
    b = ((b ^ a) - rot(a, 14)) & M32
    c = ((c ^ b) - rot(b, 24)) & M32
    return c, b


OFFSET_KEYS = [0x049396B8, 0x72A82A9B, 0xEE626CCA, 0x9917754F, 0x15DE40B1, 0xF5A8A9B6, 0x421EAC7E, 0xA9D55C9A,
               0x317FD40C, 0x04FAF80D, 0x3D6BE971, 0x52933CFD, 0x27F64B7D, 0xC6F5C11B, 0xD5757E3A, 0x6C388745]


def file_header(key, size, segment, offset, flags=b"\0\0"):
    """The 30 bytes before a file in an archive: the key backwards, size with header, flags, two checksums (the second
    one depends on the place)."""
    head = key[::-1] + struct.pack("<I", size) + flags
    head += struct.pack("<I", hashlittle2(head, 0x3D6BE971)[0])
    place = ((((segment & 0x3FF) << 30 | offset) & M32) + HEADER) & M32
    mask = struct.pack("<I", place ^ OFFSET_KEYS[(offset + HEADER) & 15])
    check = bytearray(4)
    for i in range(26):
        check[(i + offset) & 3] ^= head[i]
    return head + bytes(check[(i + 26 + offset) & 3] ^ mask[(i + 26 + offset) & 3] for i in range(4))


def bucket(key):
    x = 0
    for b in key[:9]:
        x ^= b
    return (x & 15) ^ (x >> 4)


def entry(key, segment, offset, size):
    return key[:9] + bytes([segment >> 2]) + ((segment & 3) << 30 | offset).to_bytes(4, "big") + struct.pack("<I", size)


def place_of(e):
    """(segment, offset, size) of an 18 byte index entry"""
    low = int.from_bytes(e[10:14], "big")
    return e[9] << 2 | low >> 30, low & 0x3FFFFFFF, int.from_bytes(e[14:18], "little")


def entries_hash(entries):
    pc = pb = 0
    for i in range(0, len(entries), 18):
        pc, pb = hashlittle2(entries[i:i + 18], pc, pb)
    return pc


def index_size(n):
    """Room for later additions, as the client leaves it."""
    return ((n + 0xFFF & ~0xFFF) + 0x7800 + 0xFFFF) & ~0xFFFF


def make_index(head, entries):
    """head: the 16 bytes that name version, bucket and field sizes; entries: sorted by key"""
    body = b"".join(entries)
    data = struct.pack("<2I", 16, hashlittle2(head)[0]) + head + bytes(8) + struct.pack("<2I", len(body), entries_hash(body)) + body
    return data + bytes(index_size(len(data)) - len(data))


def check_blte(data, key, size=None):
    """Whether these are exactly the bytes the key stands for: the key is the MD5 of the header, and that holds the
    MD5 of every block."""
    if len(data) < 8 or data[:4] != b"BLTE" or (size is not None and len(data) != size):
        return False
    head = int.from_bytes(data[4:8], "big")
    if hashlib.md5(data[:head] if head else data).digest() != key:
        return False
    if head:
        if len(data) < 12 or head != 12 + 24 * int.from_bytes(data[9:12], "big"):
            return False
        p = head
        for i in range(12, head, 24):
            n = int.from_bytes(data[i:i + 4], "big")
            if p + n > len(data) or hashlib.md5(data[p:p + n]).digest() != data[i + 8:i + 24]:
                return False
            p += n
        return p == len(data)
    return True


def check_patch_list(data, key):
    """The one file that is not packed (the build's patch list, "PA"; the game never reads it): its key is the MD5 of
    the part before the blocks."""
    if data[:2] != b"PA" or len(data) < 51:
        return False
    head = 10 + (41 + data[50] if data[9] & 2 else 0) + 36 * int.from_bytes(data[7:9], "big")
    return hashlib.md5(data[:head]).digest() == key


def unpack_blte(data):
    def block(c):
        if c[:1] == b"N":
            return c[1:]
        if c[:1] == b"Z":
            return zlib.decompress(c[1:])
        raise ClientError(STORAGE, "A table in the game data has an unknown packing.")
    head = int.from_bytes(data[4:8], "big")
    if not head:
        return block(data[8:])
    out, p = [], head
    for i in range(12, head, 24):
        n = int.from_bytes(data[i:i + 4], "big")
        out.append(block(data[p:p + n]))
        p += n
    return b"".join(out)


# ------------------------------------------------------------------ the game folder's tables
def build_info(game):
    """The rows of .build.info as dicts, the columns by their names without type."""
    try:
        lines = read(os.path.join(game, ".build.info")).decode("utf-8").splitlines()
    except FileNotFoundError:
        raise ClientError(WRONG_GAME, "This is not a game folder: .build.info is missing.") from None
    names = [c.split("!")[0] for c in lines[0].split("|")] if lines else []
    return [dict(zip(names, line.split("|"))) for line in lines[1:] if line.strip()]


def game_row(game):
    rows = [r for r in build_info(game) if r.get("Version") == BUILD and r.get("Product") == PRODUCT]
    if len(rows) != 1 or not os.path.isdir(os.path.join(game, FLAVOR)):
        raise ClientError(WRONG_GAME, f"This game folder does not hold WoW Classic {BUILD}.")
    return rows[0]


def localize_build_info(game, server):
    """The client asks the download servers named in .build.info at every start: this makes them `server`, in the row of
    our product and build only. Every other byte stays: a folder can hold other games of Blizzard's, and theirs need the
    real ones. The file with the row as Battle.net wrote it stays beside it as .build.info.emberkin-original; it is
    written once and not again as long as that row, with its servers, is in it. False when nothing had to change."""
    path = os.path.join(game, ".build.info")
    data = read(path)
    lines = data.split(b"\n")

    def columns(lines):
        """The names in the first line, None when it has an unknown form."""
        names = [c.split(b"!")[0] for c in lines[0].rstrip(b"\r").split(b"|")]
        known = {b"CDN Hosts", b"CDN Servers", b"Version", b"Product"} <= set(names) and len(set(names)) == len(names)
        return names if known else None

    names = columns(lines)
    if not names:
        raise ClientError(WRONG_GAME, "The game folder's .build.info has an unknown form.")

    def our_row(lines, names):
        """(its number, its cells, its line end), None unless there is exactly one"""
        found = []
        for i, line in enumerate(lines[1:], 1):
            end = b"\r" if line.endswith(b"\r") else b""
            cells = line[:len(line) - len(end)].split(b"|")
            if len(cells) == len(names) and cells[names.index(b"Version")] == BUILD.encode() and cells[names.index(b"Product")] == PRODUCT.encode():
                found.append((i, cells, end))
        return found[0] if len(found) == 1 else None

    def worth(lines):
        """Of our row, for the player: 2 it names Battle.net's servers (in one column or both), 1 none at all (or the
        file has an unknown form), 0 it is only ours or missing. Each file is read by its own first line."""
        names = columns(lines)
        if not names:
            return 1
        row = our_row(lines, names)
        if not row:
            return 0
        servers = [s for column in (b"CDN Hosts", b"CDN Servers") for s in row[1][names.index(column)].split()]
        if any(not re.fullmatch(rb"(http://)?127\.0\.0\.1(:\d+)?(/.*)?", s) for s in servers):
            return 2
        return 0 if servers else 1

    row = our_row(lines, names)
    if not row:
        raise ClientError(WRONG_GAME, f"The game folder's .build.info does not name WoW Classic {BUILD} once.")
    i, cells, end = row
    cells = list(cells)
    cells[names.index(b"CDN Hosts")] = server.encode()
    cells[names.index(b"CDN Servers")] = b"http://%s/?maxhosts=4" % server.encode()
    new = b"\n".join([*lines[:i], b"|".join(cells) + end, *lines[i + 1:]])
    if new == data:
        return False
    original = path + ".emberkin-original"
    if worth(lines) > (worth(read(original).split(b"\n")) if os.path.exists(original) else 0):
        write_atomic(original, data, path + ".emberkin-new", os.stat(path).st_mode & 0o777)
    write_atomic(path, new, path + ".emberkin-new")
    return True


class Storage:
    """Data/data of a game folder: archives data.NNN, 16 indexes BBVVVVVVVV.idx (the highest version counts), shmem."""

    def __init__(self, game):
        self.game, self.data = game, os.path.join(game, "Data")
        self.folder = os.path.join(self.data, "data")
        if not os.path.isdir(self.folder):
            raise ClientError(WRONG_GAME, "This is not a game folder: Data/data is missing.")
        self.load()

    def load(self):
        self.index = {}             # bucket -> (version, path)
        for path in glob.glob(os.path.join(glob.escape(self.folder), "*.idx")):
            m = re.fullmatch(r"([0-9a-f]{2})([0-9a-f]{8})\.idx", os.path.basename(path))
            if m and int(m[2], 16) > self.index.get(int(m[1], 16), (-1,))[0]:
                self.index[int(m[1], 16)] = (int(m[2], 16), path)
        if sorted(self.index) != list(range(BUCKETS)):
            raise ClientError(STORAGE, "The game data's index is incomplete.")
        self.heads, self.entries, self.hashes = {}, {}, {}
        for b, (_, path) in self.index.items():
            data = read(path)
            self.hashes[os.path.basename(path)] = sha256(data)
            self.heads[b], self.entries[b] = self._read_index(b, data)
        self.places = {k: place_of(e) for es in self.entries.values() for k, e in es.items()}

    @staticmethod
    def _read_index(b, d):
        """The index's head and its entries by key; also those added since it was last sorted, which stand behind
        the table in pages of 512 bytes from the next 4 KB border on: checksum, entry, state."""
        bad = ClientError(STORAGE, "The game data's index is damaged or of an unknown kind.")
        if len(d) < 40 or struct.unpack_from("<I", d)[0] != 16:
            raise bad
        head, (n, check) = d[8:24], struct.unpack_from("<2I", d, 32)
        body = d[40:40 + n]
        if head[:3] != struct.pack("<HB", 7, b) or head[4:8] != bytes([4, 5, 9, 30]) or n % 18 or len(body) != n \
                or hashlittle2(head)[0] != struct.unpack_from("<I", d, 4)[0] or entries_hash(body) != check:
            raise bad
        entries = {body[i:i + 9]: body[i:i + 18] for i in range(0, n, 18)}
        for page in range(40 + n + 0xFFF & ~0xFFF, len(d) - 511, 512):
            for p in range(page, page + 21 * 24, 24):
                check, e, state = struct.unpack_from("<I18sB", d, p)
                if not check:
                    break
                if hashlittle2(d[p + 4:p + 23])[0] | 0x80000000 != check:
                    raise bad
                if state == DELETED:
                    entries.pop(e[:9], None)
                else:
                    entries[e[:9]] = e
        return head, entries

    def __contains__(self, key):
        return key[:9] in self.places

    def raw(self, key):
        """A file as packed, None when it is not there or not whole."""
        if key not in self:
            return None
        segment, offset, size = self.places[key[:9]]
        with contextlib.suppress(OSError):
            with open(os.path.join(self.folder, f"data.{segment:03d}"), "rb") as f:
                f.seek(offset + HEADER)
                data = f.read(size - HEADER)
            if check_blte(data, key):
                return data
        return None

    def config(self, key):
        """A file of Data/config by its MD5."""
        try:
            data = read(os.path.join(self.data, "config", key[:2], key[2:4], key))
        except (OSError, ValueError):
            data = b""
        if hashlib.md5(data).hexdigest() != key:
            raise ClientError(STORAGE, "A configuration file of the game data is missing or damaged.")
        return dict(line.split(" = ", 1) for line in data.decode("utf-8").splitlines() if " = " in line)


def _downloads(storage, row):
    """The build's download list: [(key, size)] and the tags as {name: (group, bits as a number)}, highest bit first."""
    key = bytes.fromhex(storage.config(row["Build Key"])["download"].split()[1])
    packed = storage.raw(key)
    if packed is None:
        raise ClientError(STORAGE, "The game data's download list is missing or damaged.")
    d = unpack_blte(packed)
    version, key_size, checksum = d[2], d[3], d[4]
    count, tag_count = struct.unpack_from(">IH", d, 5)
    flags = d[11] if version >= 2 else 0
    p, step = {1: 11, 2: 12}.get(version, 16), key_size + 6 + (4 if checksum else 0) + flags
    if d[:2] != b"DL" or key_size != 16:
        raise ClientError(STORAGE, "The game data's download list has an unknown form.")
    files = [(d[q:q + 16], int.from_bytes(d[q + 16:q + 21], "big")) for q in range(p, p + step * count, step)]
    p, width, tags = p + step * count, (count + 7) // 8, {}
    for _ in range(tag_count):
        end = d.index(b"\0", p)
        tags[d[p:end].decode()] = (int.from_bytes(d[end + 1:end + 3], "big"), int.from_bytes(d[end + 3:end + 3 + width], "big"))
        p = end + 3 + width
    return files, tags


def needed(storage, row):
    """What the installation's own choice (region, languages; .build.info "Tags") means on a Mac with Apple silicon."""
    files, tags = _downloads(storage, row)
    platform, processor = tags["OSX"], tags["arm64"]
    chosen = 0
    alternate = tags.get("Alternate", (0, 0))[1]        # replacements nobody gets without asking, on Windows neither
    for one in row.get("Tags", "").split(":"):
        names = [t.rstrip("?") for t in one.split()]
        bits = platform[1] & processor[1]
        for name in names:
            if name in tags and tags[name][0] not in (platform[0], processor[0]):
                bits &= tags[name][1]
        if names:
            chosen |= bits if "Alternate" in names else bits & ~alternate
    if not chosen:
        raise ClientError(STORAGE, "The game folder does not say which languages are installed.")
    top = (len(files) + 7) // 8 * 8 - 1
    return [f for i, f in enumerate(files) if chosen >> (top - i) & 1]


def _archives(storage, row, keys):
    """{key: (archive, offset, size)} for those of `keys` that lie in one of the build's archives (Data/indices)."""
    found = {}
    for name in storage.config(row["CDN Key"])["archives"].split():
        try:
            d = read(os.path.join(storage.data, "indices", name + ".index"))
        except OSError:
            continue
        if hashlib.md5(d[-28:]).hexdigest() != name:
            continue
        for block in range(0, len(d) - 28 - 4095, 4096):
            for p in range(block, block + 170 * 24, 24):
                if d[p:p + 16] in keys:
                    size, offset = struct.unpack_from(">2I", d, p + 16)
                    found[d[p:p + 16]] = (name, offset, size)
    return found


def missing(game, storage=None):
    """The files a Mac needs and the folder lacks: key, size, and where they lie in Blizzard's packing (archive and
    range, or a file of their own)."""
    row, storage = game_row(game), storage or Storage(game)
    gone = {key: size for key, size in needed(storage, row) if key not in storage}
    where = _archives(storage, row, gone)
    out = []
    for key, size in gone.items():
        archive, offset, packed = where.get(key, (None, None, size))
        if packed != size:
            raise ClientError(STORAGE, "The game data's tables disagree about the size of a file.")
        name = archive or key.hex()
        out.append({"key": key.hex(), "size": size, "archive": archive, "offset": offset, "path": f"data/{name[:2]}/{name[2:4]}/{name}"})
    return sorted(out, key=lambda f: f["key"])


# ------------------------------------------------------------------ shmem: index versions and free space
SHMEM_VERSIONS, SHMEM_FREE, SHMEM_ROOM = 0x110, 0x150, 1090


class Shmem:
    def __init__(self, data):
        self.d = bytearray(data)
        kind, self.n = struct.unpack_from("<2I", self.d, SHMEM_FREE) if len(self.d) >= SHMEM_FREE + 32 + SHMEM_ROOM * 10 else (0, 0)
        if kind != 1 or self.n > SHMEM_ROOM or struct.unpack_from("<2I", self.d) != (4, SHMEM_FREE):
            raise ClientError(STORAGE, "The game data's shmem file is of an unknown kind.")
        self.sizes, self.places = SHMEM_FREE + 32, SHMEM_FREE + 32 + SHMEM_ROOM * 5

    def versions(self):
        return list(struct.unpack_from("<16I", self.d, SHMEM_VERSIONS))

    def set_versions(self, versions):
        struct.pack_into("<16I", self.d, SHMEM_VERSIONS, *versions)

    def _five(self, p):
        return int.from_bytes(self.d[p:p + 5], "big")

    def free(self):
        return [(self._five(self.sizes + 5 * i), self._five(self.places + 5 * i)) for i in range(self.n)]

    def take(self, segment, offset, size):
        """This part of an archive is in use from now on (where it was free)."""
        start = segment << 30 | offset
        table = []
        for length, place in self.free():
            before, after = min(length, max(0, start - place)), min(length, max(0, place + length - start - size))
            table += [(n, p) for n, p in ((before, place), (after, place + length - after)) if n] if before + after < length else [(length, place)]
        if len(table) > SHMEM_ROOM:
            raise ClientError(STORAGE, "The game data's table of free space is full.")
        self.n = len(table)
        struct.pack_into("<I", self.d, SHMEM_FREE + 4, self.n)
        self.d[self.sizes:self.sizes + SHMEM_ROOM * 10] = bytes(SHMEM_ROOM * 10)
        for i, (length, place) in enumerate(sorted(table, key=lambda t: t[0])):
            self.d[self.sizes + 5 * i:self.sizes + 5 * i + 5] = length.to_bytes(5, "big")
            self.d[self.places + 5 * i:self.places + 5 * i + 5] = place.to_bytes(5, "big")


def archives_in(storage):
    """{number: size} of the archives data.NNN"""
    return {int(n[5:]): os.path.getsize(os.path.join(storage.folder, n)) for n in os.listdir(storage.folder) if re.fullmatch(r"data\.\d{3}", n)}


def check_space(storage, table=None):
    """Every entry of the indexes lies inside its archive, no two share a byte, and none lies in a part the table (the
    folder's own, or one that is about to be written) calls free: the game writes there without asking. Real folders
    keep to this exactly, before and after the game has worked with them."""
    if table is None:
        try:
            table = Shmem(read(os.path.join(storage.folder, "shmem")))
        except FileNotFoundError:
            raise ClientError(STORAGE, "The game data's shmem file is missing.") from None
    sizes = archives_in(storage)
    short = sorted({s for s, offset, size in storage.places.values() if offset + size > sizes.get(s, 0)})
    if short:
        raise ClientError(STORAGE, "An archive of the game data is missing or cut off. Use a fresh copy of the game folder.",
                          archives=[f"data.{s:03d}" for s in short])
    parts = sorted([(s << 30 | offset, size) for s, offset, size in storage.places.values()] + [(place, size) for size, place in table.free()])
    if any(a + n > b for (a, n), (b, _) in zip(parts, parts[1:])):
        raise ClientError(STORAGE, "The game data's table of free space does not match its files. Use a fresh copy of the game folder.")
    if any(named > storage.index[b][0] for b, named in enumerate(table.versions())):
        raise ClientError(STORAGE, "An index of the game data is older than its table says: a newer one is lost. Use a fresh copy of the game folder.")


def data_problem(storage):
    """What check_space finds, as a message; None when all is well."""
    try:
        check_space(storage)
    except ClientError as e:
        return str(e)
    return None


# ------------------------------------------------------------------ adding files
SEGMENT_KEY = bytes.fromhex("65ea22cfd6dfec")       # with archive number and a first byte that fits the bucket


def segment_entries(segment):
    """Every archive starts with 16 empty entries, one for each index."""
    out = []
    for i in range(BUCKETS):
        key = next(k for k in (bytes([x, segment]) + SEGMENT_KEY for x in range(16)) if bucket(k) == (i - 1) & 15)
        out.append((i, key))
    return out


def lost_starts(storage):
    """Those of these entries that an archive has and the indexes lack: the client starts with none missing only."""
    archives = [int(n[5:]) for n in os.listdir(storage.folder) if re.fullmatch(r"data\.\d{3}", n)]
    return [(s, i, key) for s in sorted(archives) for i, key in segment_entries(s) if key not in storage.places]


def _note(storage):
    return os.path.join(storage.data, ".emberkin-add.json")


def _spare(storage, name):
    return os.path.join(storage.data, ".emberkin-" + name)


def _drop(*paths):
    for path in paths:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)


def _check_rollback(storage, note):
    """Check all rollback inputs before removing even the first index. A partial restore of a game folder
    can leave an intact journal beside a different archive, damaged backup or missing previous indexes."""
    bad = ClientError(STORAGE, "The interrupted addition no longer matches the game data. No rollback was attempted.")
    before = read(_spare(storage, "shmem.old"))
    if sha256(before) != note["before"]:
        raise bad
    old = Shmem(before)
    segment = note["segment"]
    if not 1 <= segment <= 255 or (SEGMENT, segment << 30) not in old.free():
        raise bad
    for b, version in enumerate(old.versions()):
        name = f"{b:02x}{version:08x}.idx"
        path = os.path.join(storage.folder, name)
        if not os.path.isfile(path) or sha256(read(path)) != note.get("previous", {}).get(name):
            raise bad
        if f"{b:02x}{version + 1:08x}.idx" not in note["indexes"] or storage.index[b][0] not in (version, version + 1):
            raise bad
    archive = os.path.join(storage.folder, f"data.{segment:03d}")
    if not os.path.lexists(archive):
        return before, None
    if not os.path.samefile(archive, _spare(storage, "archive.new")):
        raise bad
    digest = hashlib.sha256()
    with open(archive, "rb") as f:
        while chunk := f.read(1024 * 1024):
            digest.update(chunk)
    if digest.hexdigest() != note.get("archive"):
        raise bad
    return before, archive


def _drop_staging(storage):
    _drop(*(_spare(storage, n) for n in ("link.a", "link.b", "shmem.old", "shmem.new", "archive.new", "index.new", "note.new",
                                         *(f"index.{b:02x}" for b in range(BUCKETS)))))


def recover(storage):
    """Takes back what an interrupted add() began. If a client has worked with the storage since, its state counts:
    everything stays (all of it is whole), at most some room is lost."""
    try:
        note = json.loads(read(_note(storage)))
    except FileNotFoundError:
        note = None
    if note:
        storage.load()              # (what is there now)
        shmem = os.path.join(storage.folder, "shmem")
        now = sha256(read(shmem)) if os.path.exists(shmem) else None
        if "previous" not in note or "archive" not in note or len(note["indexes"]) != BUCKETS or any(
                not re.fullmatch(r"0[0-9a-f]{9}\.idx", n) for n in note["indexes"]):
            raise ClientError(STORAGE, "The interrupted addition has an unknown or incomplete journal.")
        ours = {name: os.path.join(storage.folder, name) for name in note["indexes"]}
        there = {name for name, path in ours.items() if os.path.exists(path)}
        newest = {os.path.basename(path) for _, path in storage.index.values()}
        untouched = now in (note["before"], note["reserved"]) and there <= newest and all(
            os.path.samefile(ours[n], _spare(storage, "index." + n[:2])) and sha256(read(ours[n])) == note["indexes"][n]
            for n in there)
        if untouched:               # (indexes first: none may name an archive that is gone)
            before, archive = _check_rollback(storage, note)
            _drop(*(ours[n] for n in there))
            sync_folder(storage.folder)
            if now != note["before"]:
                write_atomic(shmem, before, _spare(storage, "shmem.new"))
            if archive:
                _drop(archive)
                sync_folder(storage.folder)
        _drop(_note(storage))
        sync_folder(storage.data)
    _drop_staging(storage)
    if note:
        storage.load()
    return bool(note)


def _behind(storage, table):
    """The table names older indexes than there are: something ended between writing the one and the other."""
    return any(named < storage.index[b][0] for b, named in enumerate(table.versions()))


def recovery_wanted(storage):
    """Whether settle() has work: an addition was interrupted, or indexes and table disagree. No start before that."""
    if os.path.lexists(_note(storage)):
        return True
    try:
        return _behind(storage, Shmem(read(os.path.join(storage.folder, "shmem"))))
    except (OSError, ClientError):
        return False                # (data_problem says what is wrong)


def settle(storage):
    """Brings the storage into one consistent state before anything works with it: takes back what an interrupted add() began,
    and writes the versions of the newest indexes into the table, as the client itself does, once every entry of theirs
    has proved to lie in an archive and in no free part. The caller holds the lock, and nobody uses the folder.
    Whether there was something to do."""
    done = recover(storage)
    path = os.path.join(storage.folder, "shmem")
    try:
        table = Shmem(read(path))
    except FileNotFoundError:
        return done                 # (as above)
    if _behind(storage, table):
        check_space(storage, table)
        table.set_versions([storage.index[b][0] for b in range(BUCKETS)])
        write_atomic(path, bytes(table.d), _spare(storage, "shmem.new"))
        done = True
    return done


def check_storage(storage):
    """Our way of writing must give exactly what is there: the starts of all archives and a sample of the files."""
    known = ClientError(STORAGE, "The game data is of an unknown kind or damaged; nothing was changed.")
    segments = sorted(int(n[5:]) for n in os.listdir(storage.folder) if re.fullmatch(r"data\.\d{3}", n))
    if not segments or segments != list(range(len(segments))):
        raise known
    for s in segments:
        with open(os.path.join(storage.folder, f"data.{s:03d}"), "rb") as f:
            start = f.read(HEADER * BUCKETS)
        if start != b"".join(file_header(k + bytes(7), HEADER, s, HEADER * i, b"\1\0") for i, k in segment_entries(s)):
            raise known
    for b in range(BUCKETS):
        entries = list(storage.entries[b].values())
        for e in entries[::max(1, len(entries) // 40)]:
            segment, offset, size = place_of(e)
            with open(os.path.join(storage.folder, f"data.{segment:03d}"), "rb") as f:
                f.seek(offset)
                head = f.read(HEADER)
            if len(head) != HEADER or head[7:16][::-1] != e[:9] or head != file_header(head[:16][::-1], size, segment, offset, head[20:22]):
                raise known
    return len(segments)


def _mark(storage):
    return os.path.join(storage.folder, "CASCRepair.mrk")


def repair_wanted(storage):
    """Whether the client would refuse to start (ERROR #108) until add() has checked the data. It sets a mark for a repair
    by Battle.net when it misses a file, so also when it was started before the Mac's files were there; and after an
    add() that was interrupted while the indexes got their names, a client in between leaves them incomplete."""
    return os.path.exists(_mark(storage)) or bool(lost_starts(storage))


def damaged(storage):
    """The files of the storage that are not whole, by the first 9 bytes of their keys. Reads everything."""
    out, archives = [], {}
    for key, (segment, offset, size) in storage.places.items():
        archives.setdefault(segment, []).append((offset, size, key))
    for segment, places in archives.items():
        try:
            with open(os.path.join(storage.folder, f"data.{segment:03d}"), "rb") as f:
                for offset, size, key in sorted(places):
                    f.seek(offset)
                    data = f.read(size)
                    full = data[:16][::-1]
                    if len(data) != size or full[:9] != key or not (
                            size == HEADER or check_blte(data[HEADER:], full) or check_patch_list(data[HEADER:], full)):
                        out.append(key.hex())
        except FileNotFoundError:
            out += [key.hex() for _, _, key in places]
    return out


def _check_snapshot(storage, expected):
    # Scanning and staging can take seconds. An external updater does not take our lock and may
    # already have quit again. Never publish an old snapshot over its changed allocation table.
    refuse_if_used(storage.game)
    refuse_links(storage.game)
    if read(os.path.join(storage.folder, "shmem")) != expected or any(
            sha256(read(os.path.join(storage.folder, name))) != digest for name, digest in storage.hashes.items()):
        raise ClientError(STORAGE, "The game data changed during the import. Close the game and retry.")


def _need_links(storage):
    """The archive and the indexes get their names by hard links (write_files); exFAT and most network drives have none."""
    a, b = _spare(storage, "link.a"), _spare(storage, "link.b")
    _drop(a, b)
    with open(a, "xb"):
        pass
    try:
        os.link(a, b)
    except OSError:
        raise ClientError(STORAGE, "The disk with the game folder cannot take the files safely: it has no hard links (exFAT, FAT and most network "
                          "drives have none). Move the game folder to the Mac's own disk.", no_links=True) from None
    finally:
        _drop(a, b)


def write_files(storage, files, step=lambda name: None):
    """Puts packed files into the storage. files: [(key, size, path)], checked, none of them there yet.
    step(name) is called between the steps (the tests stop there)."""
    segment = check_storage(storage)
    shmem_path = os.path.join(storage.folder, "shmem")
    before = read(shmem_path)
    after = Shmem(before)
    if after.versions() != [storage.index[b][0] for b in range(BUCKETS)]:
        raise ClientError(STORAGE, "The game data's index and shmem do not match.")
    total = HEADER * BUCKETS + sum(size + HEADER for _, size, _ in files)
    if total > SEGMENT:
        raise ClientError(STORAGE, "Too many files for one archive.")

    # the archive, beside the storage; it gets its name when it is whole
    new, offset = {b: [] for b in range(BUCKETS)}, 0
    digest = hashlib.sha256()
    with open(os.open(_spare(storage, "archive.new"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644), "wb") as f:
        def append(data):
            f.write(data)
            digest.update(data)

        for b, key in segment_entries(segment):
            append(file_header(key + bytes(7), HEADER, segment, offset, b"\1\0"))
            new[b].append(entry(key, segment, offset, HEADER))
            offset += HEADER
        for key, size, path in files:
            data = read(path)
            if not check_blte(data, key, size):
                raise ClientError(FILES, "A file changed while it was being added.", wrong=[key.hex()])
            append(file_header(key, size + HEADER, segment, offset) + data)
            new[bucket(key)].append(entry(key, segment, offset, size + HEADER))
            offset += size + HEADER
        for s, i, key in lost_starts(storage):
            new[i].append(entry(key, s, HEADER * i, HEADER))
            after.take(s, HEADER * i, HEADER)
        f.flush()
        os.fsync(f.fileno())
    step("archive written")
    versions, indexes = [], {}
    for b in range(BUCKETS):
        versions.append(storage.index[b][0] + 1)
        entries = sorted([*storage.entries[b].values(), *new[b]])
        indexes[f"{b:02x}{versions[b]:08x}.idx"] = make_index(storage.heads[b], entries)
    if (SEGMENT, segment << 30) not in after.free():
        raise ClientError(STORAGE, "The game data has no room for another archive.")
    after.take(segment, 0, offset)
    reserved = bytes(after.d)       # old versions, but nobody writes over the new archive
    after.set_versions(versions)
    # what is about to be published: old and new entries against the new table
    parts = sorted([(s << 30 | o, n) for s, o, n in (place_of(e) for b in range(BUCKETS) for e in [*storage.entries[b].values(), *new[b]])]
                   + [(place, n) for n, place in after.free()])
    if any(a + n > b for (a, n), (b, _) in zip(parts, parts[1:])):
        raise ClientError(STORAGE, "The game data's table of free space does not match its files; nothing was changed.")

    _check_snapshot(storage, before)
    write_atomic(_spare(storage, "shmem.old"), before, _spare(storage, "shmem.new"))
    note = {"segment": segment, "archive": digest.hexdigest(), "before": sha256(before), "reserved": sha256(reserved),
            "previous": storage.hashes, "indexes": {n: sha256(d) for n, d in indexes.items()}}
    write_atomic(_note(storage), json.dumps(note).encode(), _spare(storage, "note.new"))
    step("note written")
    archive = os.path.join(storage.folder, f"data.{segment:03d}")
    # Linking never replaces a file created since the scan. Keep the staging names until the
    # journal is retired so recovery can tell our files from identical ones owned by another run.
    os.link(_spare(storage, "archive.new"), archive)
    sync_folder(storage.folder)
    step("archive in place")
    if read(shmem_path) != before:
        raise ClientError(STORAGE, "The game data changed while reserving space.")
    write_atomic(shmem_path, reserved, _spare(storage, "shmem.new"))
    step("space reserved")
    for name, data in indexes.items():      # (written first, named last: other programs hardly ever see only some of them)
        write_atomic(_spare(storage, "index." + name[:2]), data, _spare(storage, "index.new"), 0o644)
    step("indexes written")
    for name in indexes:
        os.link(_spare(storage, "index." + name[:2]), os.path.join(storage.folder, name))
        step("index " + name[:2])
    sync_folder(storage.folder)
    current = Storage(storage.game)
    if current.hashes != note["indexes"] or any(current.raw(key) is None for key, _, _ in files):
        raise ClientError(STORAGE, "The new indexes or files could not be read back.")
    check_space(current, after)
    _check_snapshot(storage, reserved)
    write_atomic(shmem_path, bytes(after.d), _spare(storage, "shmem.new"))
    step("shmem written")
    _drop(_note(storage))
    sync_folder(storage.data)
    _drop_staging(storage)


def add(game, source, step=lambda name: None):
    """Adds what is missing from the folder `source` (one file for each, named by its key in hex). Returns what was
    done; with nothing missing, nothing is touched. If the client asks for a repair, every file is checked first; when all
    are whole, what it missed were the files added here, and its mark goes."""
    game_row(game)
    with locked(game):
        refuse_if_used(game)
        storage = Storage(game)
        settle(storage)
        check_space(storage)
        gone = missing(game, storage)
        repair = repair_wanted(storage)
        if repair and (bad := damaged(storage)):
            raise ClientError(STORAGE, f"{len(bad)} files of the game data are damaged. Repair the game with Battle.net or use a "
                              "fresh copy of the folder; nothing was changed.", damaged=bad[:100])
        if not gone and not lost_starts(storage):
            _drop(_mark(storage))
            return {"added": 0, "bytes": 0}
        files, absent, wrong = [], [], []
        for f in gone:
            path = os.path.join(source, f["key"])
            if not os.path.isfile(path):
                absent.append(f["key"])
            elif not check_blte(read(path), bytes.fromhex(f["key"]), f["size"]):
                wrong.append(f["key"])
            files.append((bytes.fromhex(f["key"]), f["size"], path))
        if absent or wrong:
            raise ClientError(FILES, f"Of {len(gone)} files {len(absent)} are not there and {len(wrong)} are damaged; nothing was changed.",
                              absent=absent, wrong=wrong)
        size = sum(f["size"] for f in gone)
        if shutil.disk_usage(storage.folder).free < size + SPACE_LEFT:
            raise ClientError(NO_SPACE, "Not enough free space on the disk.", needed=size + SPACE_LEFT)
        _need_links(storage)
        try:
            write_files(storage, files, step)
        except Exception:
            refuse_if_used(game)
            refuse_links(game)
            recover(storage)
            raise
        _drop(_mark(storage))
        return {"added": len(files), "bytes": size}
