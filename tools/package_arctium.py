#!/usr/bin/env python3
"""Packs Emberkin's build of the Arctium WoW Launcher (third_party/arctium-wow-launcher, CI job "arctium") for a
release: arctium-win-x64.tar.gz with the program and its license, and arctium.json (file, sha256, size, commit) as
the other CI parts have it. build_release.py puts it into the manifest as "arctium"; the launcher installs it into
the client folder when the player asks for it (page "Einrichtung").

    python tools/package_arctium.py --exe "out/Arctium WoW Launcher.exe" --out dist
"""

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "third_party", "arctium-wow-launcher")
EXE = "Arctium WoW Launcher.exe"          # the name the launcher starts (and Arctium wants "Arctium" in it)
LICENSE = "Arctium WoW Launcher - LICENSE.txt"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--exe", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.exe, "rb") as f:
        exe = f.read()
    if exe[:2] != b"MZ":
        raise SystemExit(f"{args.exe}: kein Windows-Programm")
    with open(os.path.join(SOURCE, "LICENSE"), "rb") as f:
        notice = f.read() + b"\n\n" + open(os.path.join(SOURCE, "EMBERKIN.md"), "rb").read()

    os.makedirs(args.out, exist_ok=True)
    name = "arctium-win-x64.tar.gz"
    path = os.path.join(args.out, name)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:   # sorted, no times, no owners
        for member, data, mode in sorted([(EXE, exe, 0o755), (LICENSE, notice, 0o644)]):
            info = tarfile.TarInfo(member)
            info.size, info.mode, info.mtime = len(data), mode, 0
            tar.addfile(info, io.BytesIO(data))
    import gzip
    with open(path, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as gz:
        gz.write(raw.getvalue())

    commit = os.environ.get("GITHUB_SHA") or subprocess.run(["git", "-C", HERE, "rev-parse", "HEAD"],
                                                           capture_output=True, text=True).stdout.strip()
    meta = {"file": name, "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(), "size": os.path.getsize(path),
            "commit": commit, "program": EXE, "program_sha256": hashlib.sha256(exe).hexdigest()}
    with open(os.path.join(args.out, "arctium.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
