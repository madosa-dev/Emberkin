"""A made-up game folder in the client's format, without one byte of Blizzard's: files of random text, two archives'
worth of index entries, a download list, configuration files, free space table."""

import hashlib
import os
import random
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import storage as st        # noqa: E402
from common import BUILD    # noqa: E402

COLUMNS = ("Branch!STRING:0|Active!DEC:1|Build Key!HEX:16|CDN Key!HEX:16|CDN Path!STRING:0|CDN Hosts!STRING:0|CDN Servers!STRING:0|"
           "Tags!STRING:0|Version!STRING:0|Product!STRING:0")
TAGS = [("OSX", 1), ("Windows", 1), ("x86_64", 2), ("arm64", 2), ("deDE", 3), ("enUS", 3), ("EU", 4), ("US", 4), ("Alternate", 0x4000),
        ("speech", 5), ("text", 5)]


def blte(content, chunks=2):
    """Packs like the real ones: a table of blocks, one plain, one with zlib; or one block without a table."""
    if chunks == 0:
        data = b"BLTE" + bytes(4) + b"N" + content
        return hashlib.md5(data).digest(), data
    half = len(content) // 2
    blocks = [b"N" + content[:half], b"Z" + zlib.compress(content[half:])]
    head = b"BLTE" + struct.pack(">I", 12 + 24 * 2) + b"\x0f" + (2).to_bytes(3, "big")
    for block, size in zip(blocks, (half, len(content) - half)):
        head += struct.pack(">2I", len(block), size) + hashlib.md5(block).digest()
    return hashlib.md5(head).digest(), head + b"".join(blocks)


class Game:
    """what: {name: (key, packed)}; `gone` are the names a Mac needs and the folder lacks"""

    def __init__(self, folder, journal=True, newline="\n"):
        rnd = random.Random(12)
        self.folder, self.what = str(folder), {}
        self.data = os.path.join(self.folder, "Data")
        self.archive_folder = os.path.join(self.data, "data")
        for d in ("Data/data", "Data/config", "Data/indices", "_classic_era_"):
            os.makedirs(os.path.join(self.folder, d))
        tagged = {}
        for i in range(60):
            kind = ("both", "windows", "mac", "mac-alternate", "mac-other-language", "mac-intel")[i % 6]
            tagged[f"{kind}{i}"] = {"both": {"OSX", "Windows", "x86_64", "arm64", "deDE", "enUS", "EU", "US", "speech", "text"},
                                    "windows": {"Windows", "x86_64", "arm64", "deDE", "EU", "text"},
                                    "mac": {"OSX", "arm64", "x86_64", "deDE", "EU", "US", "text", "speech"},
                                    "mac-alternate": {"OSX", "arm64", "deDE", "EU", "text", "Alternate"},
                                    "mac-other-language": {"OSX", "arm64", "enUS", "EU", "text"},
                                    "mac-intel": {"OSX", "x86_64", "deDE", "EU", "text"}}[kind]
            self.what[f"{kind}{i}"] = blte(bytes(rnd.choices(range(256), k=rnd.randrange(40, 3000))), i % 5)
        self.gone = [n for n in self.what if n.startswith("mac") and "-" not in n]
        there = [n for n in self.what if n.startswith(("both", "windows"))]

        rows = b"".join(key + len(data).to_bytes(5, "big") + b"\0" for key, data in self.what.values())
        bits = b""
        for name, group in TAGS:
            mask = 0
            for t in tagged.values():
                mask = mask << 1 | (name in t)
            mask <<= -len(tagged) % 8
            bits += name.encode() + b"\0" + struct.pack(">H", group) + mask.to_bytes((len(tagged) + 7) // 8, "big")
        listing = b"DL" + bytes([1, 16, 0]) + struct.pack(">IH", len(tagged), len(TAGS)) + rows + bits
        self.what["download"] = blte(listing)

        # half of the missing files lie in an archive of the build, the others are files of their own
        inside = sorted(self.what[n] for n in self.gone[::2])
        body, self.places, offset = b"", {}, 0
        for key, data in inside:
            body += key + struct.pack(">2I", len(data), offset)
            self.places[key.hex()] = offset
            offset += len(data)
        foot = bytes(8) + b"\1\0\0\4\4\4\20\10" + struct.pack("<I", len(inside)) + bytes(8)
        self.cdn_archive = hashlib.md5(foot).hexdigest()
        self.write("Data/indices/" + self.cdn_archive + ".index", body.ljust(4096, b"\0") + bytes(24) + foot)

        build = self.config(f"# Build Configuration\n\nroot = {'0' * 32}\ndownload = {'1' * 32} {self.what['download'][0].hex()}\n")
        cdn = self.config(f"# CDN Configuration\n\narchives = {'2' * 32} {self.cdn_archive}\n")
        row = f"eu|1|{build}|{cdn}|tpr/wow|cdn.invalid level3.invalid|http://cdn.invalid/?maxhosts=4|" \
              f"Windows x86_64 EU? deDE speech?:Windows x86_64 EU? deDE text?|{BUILD}|wow_classic_era"
        other = row.replace("wow_classic_era", "wow_classic").replace(BUILD, "2.5.1.1")
        self.write("_classic_era_/.flavor.info", b"Product Flavor!STRING:0\nwow_classic_era\n")
        self.write(".build.info", newline.join([COLUMNS, other, row, ""]).encode())

        self.segment(0, [*there, "download"], journal)

    def write(self, name, data):
        with open(os.path.join(self.folder, name), "wb") as f:
            f.write(data)

    def config(self, text):
        name = hashlib.md5(text.encode()).hexdigest()
        folder = os.path.join(self.data, "config", name[:2], name[2:4])
        os.makedirs(folder)
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return name

    def segment(self, number, names, journal):
        entries, archive, offset = {b: [] for b in range(16)}, b"", 0
        for b, key in st.segment_entries(number):
            archive += st.file_header(key + bytes(7), 30, number, offset, b"\1\0")
            entries[b].append(st.entry(key, number, offset, 30))
            offset += 30
        for name in names:
            key, data = self.what[name]
            archive += st.file_header(key, len(data) + 30, number, offset) + data
            entries[st.bucket(key)].append(st.entry(key, number, offset, len(data) + 30))
            offset += len(data) + 30
        self.write(f"Data/data/data.{number:03d}", archive)
        for b in range(16):
            head = struct.pack("<HB", 7, b) + bytes([0, 4, 5, 9, 30]) + struct.pack("<Q", 1 << 30)
            late = entries[b][-1:] if journal and len(entries[b]) > 1 else []      # as after a download: not sorted in yet
            table = bytearray(st.make_index(head, sorted(e for e in entries[b] if e not in late)))
            size = struct.unpack_from("<I", table, 32)[0]
            page = 40 + size + 0xFFF & ~0xFFF
            gone = [st.entry(b"\xEE" * 9, number, 0, 99)] if late else []          # added, then deleted
            for i, (e, state) in enumerate([(e, 0) for e in late + gone] + [(e, st.DELETED) for e in gone]):
                row = e + bytes([state])
                struct.pack_into("<I19s", table, page + 24 * i, st.hashlittle2(row)[0] | 0x80000000, row)
            self.write(f"Data/data/{b:02x}{b + 3:08x}.idx", table)
            self.write(f"Data/data/{b:02x}{b + 2:08x}.idx", b"an older version")
        shmem = bytearray(0x150 + 32 + 1090 * 10)
        struct.pack_into("<2I", shmem, 0, 4, 0x150)
        struct.pack_into("<16I", shmem, 0x110, *(b + 3 for b in range(16)))
        free = sorted([((1 << 30) - offset, offset)] + [(1 << 30, n << 30) for n in range(1, 40)])
        struct.pack_into("<2I", shmem, 0x150, 1, len(free))
        for i, (length, place) in enumerate(free):
            shmem[0x170 + 5 * i:0x175 + 5 * i] = length.to_bytes(5, "big")
            at = 0x170 + 1090 * 5 + 5 * i
            shmem[at:at + 5] = place.to_bytes(5, "big")
        self.write("Data/data/shmem", shmem)

    def deliver(self, folder, names=None):
        os.makedirs(folder, exist_ok=True)
        for name in self.gone if names is None else names:
            key, data = self.what[name]
            with open(os.path.join(folder, key.hex()), "wb") as f:
                f.write(data)
        return str(folder)

    def state(self):
        """every file of the folder with its content, except the lock"""
        out = {}
        for folder, _, names in os.walk(self.folder):
            for name in names:
                if name != ".emberkin.lock":
                    path = os.path.join(folder, name)
                    with open(path, "rb") as f:
                        out[os.path.relpath(path, self.folder)] = f.read()
        return out
