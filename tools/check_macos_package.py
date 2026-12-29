#!/usr/bin/env python3
"""Checks a macOS package of Emberkin (runtime, server or proxy): does it run on a Mac that has nothing else?

  python3 tools/check_macos_package.py [--max-macos 26.0] [--forbid TEXT]... PACKAGE...

PACKAGE is a .tar.gz (unpacked into a temporary folder) or a folder. Needs only Xcode's command line tools (otool,
codesign), so it runs on a GitHub macos runner. For every Mach-O file, in every architecture it has:

  - it has arm64 code, and runs on macOS --max-macos or an older one (LC_BUILD_VERSION / LC_VERSION_MIN_MACOSX)
  - every library it loads is the system's (/usr/lib, /System) or lies in the package; @rpath, @loader_path and
    @executable_path are resolved as dyld does
  - every RPATH is relative, stays in the package, names a folder that exists and is there once and for a reason
  - its signature is valid (codesign --verify --strict): made after the last change, ad hoc or by its publisher

and for the package: links are relative and lead to something in it, no script starts with an interpreter of the
building computer, and no file has a --forbid text in it (the build folder, for example).
Texts like /opt/homebrew inside a program (a compiled-in default folder) are only listed: they are not loaded.

Exit code 0 when everything is right, else 1 with one line per problem.
"""

import argparse
import os
import re
import subprocess
import sys
import tarfile
import tempfile

MAGIC = {b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"}
SYSTEM = ("/usr/lib/", "/System/Library/")
FOREIGN = (b"/opt/homebrew", b"/usr/local", b"/opt/local")
INTERPRETERS = ("/bin/sh", "/bin/bash", "/usr/bin/env", "/usr/bin/perl")
LOADS = {"LC_LOAD_DYLIB", "LC_LOAD_WEAK_DYLIB", "LC_REEXPORT_DYLIB", "LC_LAZY_LOAD_DYLIB", "LC_LOAD_UPWARD_DYLIB"}


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, errors="replace")


def version(text):
    return tuple(int(x) for x in (text.split(".") + ["0", "0"])[:3])


def is_macho(path):
    with open(path, "rb") as f:
        head = f.read(8)
    # (a Java class starts like a fat Mach-O file, whose next number is the count of architectures)
    return head[:4] in MAGIC and not (head[:3] == b"\xca\xfe\xba" and int.from_bytes(head[4:8], "big") > 20)


def load_commands(path, arch):
    """(minimum macOS, file type, install name, [libraries], [rpaths]) of one architecture."""
    out = run("otool", "-arch", arch, "-l", path)
    if out.returncode:
        raise RuntimeError(out.stderr.strip())
    minimum, own, loads, rpaths = None, None, [], []
    for block in re.split(r"^Load command \d+$", out.stdout, flags=re.M)[1:]:
        cmd = re.search(r"^\s+cmd (\S+)", block, re.M).group(1)
        value = re.search(r"^\s+(?:name|path) (.*) \(offset \d+\)$", block, re.M)
        if cmd == "LC_BUILD_VERSION":
            platform = re.search(r"^\s+platform (\S+)", block, re.M).group(1)
            if platform not in ("1", "MACOS"):
                raise RuntimeError(f"built for platform {platform}, not macOS")
            minimum = re.search(r"^\s+minos (\S+)", block, re.M).group(1)
        elif cmd == "LC_VERSION_MIN_MACOSX":
            minimum = re.search(r"^\s+version (\S+)", block, re.M).group(1)
        elif cmd == "LC_ID_DYLIB":
            own = value.group(1)
        elif cmd in LOADS:
            loads.append(value.group(1))
        elif cmd == "LC_RPATH":
            rpaths.append(value.group(1))
    return minimum, own, loads, rpaths


# What each package must hold (by the start of its file name): a missing part would only show on a player's Mac.
# A trailing / is a folder with something in it, a leading * a program that must be executable.
REQUIRED = {
    "runtime-macos": ("*python/bin/python3", "*mysql/bin/mysqld", "*mysql/bin/mysql", "*mysql/bin/mysqldump",
                      "*mysql/bin/mysqladmin", "mysql/share/charsets/", "mysql/share/english/", "licenses/SOURCE.md",
                      "NOTICE", "licenses/mysql/LICENSE", "licenses/mysql/README", "licenses/mysql/INFO_SRC",
                      "licenses/python/LICENSE.txt", "licenses/python/standalone/LICENSE.openssl-3.txt",
                      "licenses/python/standalone/LICENSE.zlib.txt", "licenses/python-packages/"),
    "server-macos": ("*bin/mangosd", "*bin/realmd", "bin/Extractors/", "bin/i18n/de.json", "bin/i18n/en.json",
                     "bin/i18n/zh.json", "bin/dungeons/", "etc/mangosd.conf.dist", "etc/realmd.conf.dist",
                     "lib/ossl-modules/legacy.dylib", "lib/licenses/NOTICE.txt", "lib/licenses/vMaNGOS-LICENSE.txt"),
    "proxy-macos": ("*HermesProxy", "CSV/", "appsettings.json.eternity", "licenses/dotnet/LICENSE.TXT",
                    "licenses/dotnet/THIRD-PARTY-NOTICES.TXT", "licenses/HermesProxy-LICENSE", "licenses/packages.txt",
                    "licenses/BouncyCastle.md", "licenses/Sep.txt", "licenses/Serilog.txt", "licenses/Google.Protobuf.txt"),
    "client-macos": ("emberkinpatch.dylib", "emberkinpatch.dylib.sha256", "LICENSE-Classic-Launcher.txt",
                     "LICENSE-Arctium.txt"),
}


def missing(root, name):
    """The parts of REQUIRED this package lacks; nothing is asked of a package with another name."""
    for start, parts in REQUIRED.items():
        if os.path.basename(name.rstrip("/")).startswith(start):
            if start == "server-macos":
                for prefix in ("libcrypto", "libmysqlclient"):
                    folder = os.path.join(root, "lib", "licenses")
                    if not os.path.isdir(folder) or not any(name.startswith(prefix + ".") and name.endswith("-LICENSE.txt")
                                                           and os.path.getsize(os.path.join(folder, name)) for name in os.listdir(folder)):
                        yield f"missing {prefix} license"
            for part in parts:
                path = os.path.join(root, part.lstrip("*"))
                if part.endswith("/"):
                    if not os.path.isdir(path) or not os.listdir(path):
                        yield f"{part} is missing or empty"
                elif not os.path.isfile(path) or not os.path.getsize(path):
                    yield f"{part.lstrip('*')} is missing or empty"
                elif part.startswith("*") and not os.access(path, os.X_OK):
                    yield f"{part.lstrip('*')} is not executable"


class Package:
    def __init__(self, root, limit, forbid):
        self.root, self.limit, self.forbid = os.path.realpath(root), limit, forbid
        self.problems, self.notes, self.machos, self.files = [], [], [], 0
        self.minimum, self.signed = (0, 0, 0), {}

    def rel(self, path):
        return os.path.relpath(path, self.root)

    def bad(self, path, text):
        self.problems.append(f"{self.rel(path)}: {text}")

    def inside(self, path):
        return os.path.realpath(path).startswith(self.root + os.sep)

    def expand(self, value, path, library):
        """A relative path as a real one, or None. A library does not know which program loads it: for it only
        @loader_path says a place."""
        for prefix in ("@loader_path",) if library else ("@loader_path", "@executable_path"):
            if value == prefix or value.startswith(prefix + "/"):
                return os.path.normpath(os.path.dirname(path) + value[len(prefix):])
        return None

    def check_link(self, path):
        target = os.readlink(path)
        if os.path.isabs(target):
            self.bad(path, f"absolute link to {target}")
        elif not os.path.exists(path):
            self.bad(path, f"link to {target}, which is missing")
        elif not self.inside(path):
            self.bad(path, f"link out of the package: {target}")

    def check_content(self, path):
        with open(path, "rb") as f:
            data = f.read()
        for text in self.forbid:
            if text.encode() in data:
                self.bad(path, f"has the text {text}")
        if data[:2] == b"#!":
            line = data.split(b"\n", 1)[0][2:].decode(errors="replace").strip()
            if line.split(" ")[0] not in INTERPRETERS and os.access(path, os.X_OK):
                self.bad(path, f"starts with {line}")
        if is_macho(path):
            found = sorted({m.group(0).decode(errors="replace") for t in FOREIGN
                            for m in re.finditer(re.escape(t) + rb"[\x21-\x7e]*", data)})
            if found:
                self.notes.append(f"{self.rel(path)}: names " + ", ".join(found[:4]) + (" …" if len(found) > 4 else ""))

    def check_macho(self, path):
        self.machos.append(path)
        archs = run("lipo", "-archs", path).stdout.split()
        if "arm64" not in archs:
            self.bad(path, f"no arm64 code ({' '.join(archs)})")
        for arch in archs:
            try:
                minimum, own, loads, rpaths = load_commands(path, arch)
            except RuntimeError as e:
                self.bad(path, f"otool: {e}")
                continue
            if not minimum:
                self.bad(path, f"{arch}: does not say which macOS it needs")
            else:
                self.minimum = max(self.minimum, version(minimum))
                if version(minimum) > self.limit:
                    self.bad(path, f"{arch}: needs macOS {minimum}")
            if own and own.startswith("/") and not own.startswith(SYSTEM):
                self.bad(path, f"its own name is {own}")
            self.check_loads(path, loads, rpaths, bool(own))
        verify = run("codesign", "--verify", "--strict", "--all-architectures", path)
        if verify.returncode:
            self.bad(path, "signature: " + (verify.stderr.strip().split("\n")[0].replace(path + ": ", "") or "invalid"))
        else:
            info = run("codesign", "-dvv", path).stderr
            who = re.search(r"^Authority=(.*)$", info, re.M)
            who = "ad hoc" if "Signature=adhoc" in info else who.group(1) if who else "unknown"
            self.signed[who] = self.signed.get(who, 0) + 1

    def check_loads(self, path, loads, rpaths, library):
        folders = {}
        for rpath in rpaths:
            folder = self.expand(rpath, path, library)
            if folder is None:
                self.bad(path, f"RPATH {rpath} is not relative")
            elif not os.path.isdir(folder) or not self.inside(os.path.join(folder, "x")):
                self.bad(path, f"RPATH {rpath} leads to no folder of the package")
            elif folder in folders:
                self.bad(path, f"RPATH {rpath} is there twice")
            else:
                folders[folder] = False
        for load in loads:
            if load.startswith(SYSTEM):
                continue
            if load.startswith("@rpath/"):
                name = load[len("@rpath/"):]
                where = next((f for f in folders if os.path.exists(os.path.join(f, name))), None)
                if where is None:
                    self.bad(path, f"loads {load}, which no RPATH has")
                    continue
                folders[where] = True
                target = os.path.join(where, name)
            else:
                target = self.expand(load, path, library)
                if target is None:
                    self.bad(path, f"loads {load}")
                    continue
                if not os.path.exists(target):
                    self.bad(path, f"loads {load}, which is missing")
                    continue
            if not self.inside(target) or not is_macho(target):
                self.bad(path, f"loads {load}, which is no library of the package")
        if any(load.startswith("@rpath/") for load in loads):
            for folder, used in folders.items():
                if not used:
                    self.bad(path, f"RPATH to {self.rel(folder)} finds nothing: a leftover")

    def check(self):
        for folder, dirs, files in os.walk(self.root):
            for name in dirs + files:
                path = os.path.join(folder, name)
                if os.path.islink(path):
                    self.check_link(path)
                elif os.path.isfile(path):
                    self.files += 1
                    self.check_content(path)
                    if is_macho(path):
                        self.check_macho(path)
        if not self.machos:
            self.problems.append("no Mach-O file at all: is this a package?")
        return not self.problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("packages", nargs="+", metavar="PACKAGE")
    ap.add_argument("--max-macos", default="26.0", help="the newest macOS a file may need (26.0)")
    ap.add_argument("--forbid", action="append", default=[], metavar="TEXT", help="a text no file may have")
    args = ap.parse_args()
    fine = True
    for name in args.packages:
        with tempfile.TemporaryDirectory(prefix="emberkin-check-") as tmp:
            root = name
            if os.path.isfile(name):
                root = os.path.join(tmp, "a b")          # (a blank in the path, as in "Application Support")
                with tarfile.open(name) as t:
                    t.extractall(root, filter="data")
            package = Package(root, version(args.max_macos), args.forbid)
            package.problems += missing(root, name)
            ok = package.check()
        fine = fine and ok
        print(f"{name}: {package.files} files, {len(package.machos)} Mach-O, needs macOS "
              f"{'.'.join(map(str, package.minimum[:2]))}, signatures: "
              + (", ".join(f"{n} {who}" for who, n in sorted(package.signed.items())) or "none"))
        for text in package.notes:
            print(f"  note: {text}")
        for text in package.problems:
            print(f"  PROBLEM: {text}")
        print("  " + ("ok" if ok else f"{len(package.problems)} problems"))
    return 0 if fine else 1


if __name__ == "__main__":
    sys.exit(main())
