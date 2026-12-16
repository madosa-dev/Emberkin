#!/usr/bin/env python3
"""Builds Emberkin-x86_64.AppImage and its appimage.json (for the release script).

Inside: packaging/linux/AppRun, which on the first start sets Emberkin up from what lies beside it - the newest
release's launcher, Linux runtime, installer script and manifest.json (checked against the manifest's sha256 sums).
The AppImage runtime (AppImage/type2-runtime, statically linked: no libfuse2 needed) is pinned by its sha256.

  python3 tools/build_appimage.py --out dist [--release-dir <a release's files instead of GitHub>]

Needs mksquashfs (squashfs-tools).
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "madosa-dev/Emberkin"
TYPE2_RUNTIME = ("https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64",
                 "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d")
FILE = "Emberkin-x86_64.AppImage"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Emberkin-build"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def release_file(name, release_dir):
    if release_dir:
        with open(os.path.join(release_dir, name), "rb") as f:
            return f.read()
    return get(f"https://github.com/{REPO}/releases/latest/download/{name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="dist")
    ap.add_argument("--release-dir", help="a release's files (manifest.json and the rest) instead of the newest on GitHub")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    manifest_raw = release_file("manifest.json", args.release_dir)
    manifest = json.loads(manifest_raw)
    c = manifest["components"]
    if "runtime" not in c:
        raise SystemExit(f"Release {manifest['version']} hat keine Linux-Laufzeit.")
    payload = {"manifest.json": manifest_raw}
    for name, sha in ((c["launcher"]["file"], c["launcher"]["sha256"]), (c["runtime"]["file"], c["runtime"]["sha256"]),
                      (manifest["installer"]["file"], manifest["installer"]["sha256"])):
        data = release_file(name, args.release_dir)
        if sha256(data) != sha:
            raise SystemExit(f"{name}: Prüfsumme stimmt nicht mit manifest.json überein.")
        payload[name] = data
    print(f"Release {manifest['version']}: " + ", ".join(f"{n} ({len(d) / 1048576:.1f} MB)" for n, d in payload.items()))

    runtime = get(TYPE2_RUNTIME[0])
    if sha256(runtime) != TYPE2_RUNTIME[1]:
        raise SystemExit("Die AppImage-Laufzeit (type2-runtime) hat eine andere Prüfsumme als festgelegt.")

    with tempfile.TemporaryDirectory(prefix="emberkin-appimage-") as tmp:
        app = os.path.join(tmp, "Emberkin.AppDir")
        os.makedirs(os.path.join(app, "release"))
        for name in ("AppRun", "emberkin.desktop", "emberkin.png"):
            shutil.copy(os.path.join(HERE, "packaging", "linux", name), os.path.join(app, name))
        os.chmod(os.path.join(app, "AppRun"), 0o755)
        os.symlink("emberkin.png", os.path.join(app, ".DirIcon"))
        for name, data in payload.items():
            with open(os.path.join(app, "release", name), "wb") as f:
                f.write(data)
        os.chmod(os.path.join(app, "release", manifest["installer"]["file"]), 0o755)
        squash = os.path.join(tmp, "image.squashfs")
        subprocess.run(["mksquashfs", app, squash, "-root-owned", "-noappend", "-no-xattrs", "-comp", "zstd",
                        "-mkfs-time", "0", "-all-time", "0", "-quiet"], check=True)
        out = os.path.join(args.out, FILE)
        with open(out, "wb") as f, open(squash, "rb") as s:
            f.write(runtime)
            shutil.copyfileobj(s, f)
    os.chmod(out, 0o755)
    with open(out, "rb") as f:
        data = f.read()
    meta = {"file": FILE, "sha256": sha256(data), "size": len(data), "release": manifest["version"],
            "launcher": c["launcher"]["sha256"], "runtime": c["runtime"]["sha256"]}
    with open(os.path.join(args.out, "appimage.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
