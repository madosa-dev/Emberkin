#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
work=$(mktemp -d "$PWD/build/check.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
swiftc -target arm64-apple-macos26.0 -enable-bare-slash-regex -import-objc-header Archive.h \
  Archive.swift Bootstrap.swift Service.swift Tests.swift -larchive -o "$work/check"
cd "$work"
python3 - <<'PY'
import io, tarfile
def pack(name, entries):
    with tarfile.open(name,"w:gz") as archive:
        for path, mode, kind, link in entries:
            entry = tarfile.TarInfo(path)
            entry.mode, entry.type, entry.linkname = mode, kind, link
            entry.size = 3 if kind == tarfile.REGTYPE else 0
            archive.addfile(entry, io.BytesIO(b"abc"))
def file(name, mode=0o755): return name, mode, tarfile.REGTYPE, ""
def link(name, dest): return name, 0o777, tarfile.SYMTYPE, dest
pack("runtime-macos-arm64.tar.gz", [file("python/bin/python3.14"), link("python/bin/python3","python3.14"),
                                    file("mysql/bin/mysqld"),file("mysql/lib/x"),link("mysql/bin/x","../lib/x")])
pack("launcher.tar.gz",[file("contrib/eternity-admin/eternity_admin.py",0o644)])
for name, entries in {
    "up": [file("../escape")], "absolute": [file("/escape")], "backslash": [file("..\\escape")],
    "setuid": [file("bad",0o4755)], "writable": [file("bad",0o777)],
    "pipe": [("bad",0o600,tarfile.FIFOTYPE,"")], "duplicate": [file("a"),file("A")],
    "hardlink": [("bad",0o600,tarfile.LNKTYPE,"../x")], "linkup": [link("a","../escape")],
    "absoluteLink": [link("a","/escape")], "cycle": [link("a","b"),link("b","a")],
    "linkParent": [file("x"),link("a","x"),file("a/z")],
}.items(): pack("bad-"+name,entries)
PY
./check
