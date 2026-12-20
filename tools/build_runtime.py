#!/usr/bin/env python3
"""Builds Emberkin's runtime for Linux x86_64 (on Ubuntu 24.04) or Windows x64 (on Windows), in GitHub Actions.

Everything the launcher needs beyond the release's server, proxy and addon, so a player installs nothing:

  python/    CPython from python-build-standalone (sha256 checked) with pymysql and anthropic
  mariadb/   MariaDB's generic Linux build (sha256 from mariadb.org), cut down to the server, the client,
             dump, install-db and their share files; lib/ holds the libraries the host must not be relied on for
  umu/       umu-launcher's zipapp (it fetches the Steam runtime and Proton itself on the first game start)
  NOTICE     where each part comes from and its license

Windows (--platform windows-x64): python/ (python.exe, pythonw.exe) with psutil too, mariadb/ from MariaDB's
winx64 zip (bin/ with the programs and their DLLs, share/), no umu (the game runs as it is).

Out: runtime-<platform>.tar.gz (reproducible: sorted, no times, no owners) and runtime-<platform>.json.

  python3 tools/build_runtime.py --out dist [--platform windows-x64] [--latest]
Versions: tools/runtime-pins.json (python-build-standalone tag, CPython, MariaDB, umu, pip packages with every
dependency as a constraint); --latest takes the newest of each instead, to see what a raise of the pins brings.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

PYTHON_SERIES = "3.14"
MARIADB_SERIES = "11.8"
# Fixed versions (tools/runtime-pins.json, 2026-12-18): None with --latest (the newest of each, as before).
PINS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime-pins.json")
PINS = None


def load_pins():
    with open(PINS_PATH, "rb") as f:
        raw = f.read()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def pip_install(py, windows):
    """pymysql and anthropic (psutil on Windows): the pinned versions with every dependency held by the
    constraints, or the newest (--latest)."""
    if PINS:
        packages = PINS["pip"] + (PINS.get("pip-windows", []) if windows else [])
        cons = os.path.join(os.path.dirname(py), "emberkin-constraints.txt")
        with open(cons, "w") as f:
            f.write("\n".join(PINS.get("constraints", [])) + "\n")
        extra = ["-c", cons]
    else:
        packages, extra = ["pymysql", "anthropic"] + (["psutil"] if windows else []), []
    subprocess.run([py, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check", "--quiet",
                    *extra, *packages], check=True)
    if PINS:
        os.remove(cons)
UA = {"User-Agent": "Emberkin-build"}
GLIBC = re.compile(r"^(ld-linux.*|libc|libm|libpthread|librt|libdl|libresolv|libnss_.*|libnsl|libutil|libanl|linux-vdso)\.so")


def get(url, token=None):
    headers = dict(UA)
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
        return r.read()


def download(url, dest, sha256=None):
    print(f"  {url}", flush=True)
    subprocess.run(["curl", "-fL", "--retry", "3", "-s", "-o", dest, url], check=True)
    if sha256:
        h = hashlib.sha256(open(dest, "rb").read()).hexdigest()
        if h != sha256:
            raise SystemExit(f"{os.path.basename(dest)}: sha256 {h} != {sha256}")


def github_release(repo, tag=None):
    what = f"tags/{tag}" if tag else "latest"
    return json.loads(get(f"https://api.github.com/repos/{repo}/releases/{what}", os.environ.get("GITHUB_TOKEN")))


def python_asset_pattern(target):
    if PINS:
        return re.compile(rf"^cpython-{re.escape(PINS['python'])}\+{re.escape(PINS['python-build-standalone'])}-{target}-install_only\.tar\.gz$")
    return re.compile(rf"^cpython-{re.escape(PYTHON_SERIES)}\.\d+\+\d+-{target}-install_only\.tar\.gz$")


# --- the parts -----------------------------------------------------------------------------------

def build_python_windows(root, tmp):
    rel = github_release("astral-sh/python-build-standalone", PINS and PINS["python-build-standalone"])
    pattern = python_asset_pattern("x86_64-pc-windows-msvc")
    asset = next(a for a in rel["assets"] if pattern.match(a["name"]))
    sums = next(a for a in rel["assets"] if a["name"] == "SHA256SUMS")
    sha = next(l.split()[0] for l in get(sums["browser_download_url"]).decode().splitlines() if l.endswith(asset["name"]))
    archive = os.path.join(tmp, asset["name"])
    download(asset["browser_download_url"], archive, sha)
    with tarfile.open(archive) as t:
        t.extractall(root, filter="data")          # -> root/python (python.exe, Lib/, DLLs/)
    py = os.path.join(root, "python", "python.exe")
    pip_install(py, True)
    lib = os.path.join(root, "python", "Lib")
    for junk in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"):
        shutil.rmtree(os.path.join(lib, junk), ignore_errors=True)
    site = os.path.join(lib, "site-packages")
    for junk in os.listdir(site):
        if junk == "pip" or junk.startswith("pip-"):
            shutil.rmtree(os.path.join(site, junk))
    shutil.rmtree(os.path.join(root, "python", "tcl"), ignore_errors=True)
    dlls = os.path.join(root, "python", "DLLs")
    for f in os.listdir(dlls):
        if f.startswith(("_tkinter", "tcl", "tk")):
            os.remove(os.path.join(dlls, f))
    for dirpath, dirnames, _ in os.walk(os.path.join(root, "python")):
        for d in list(dirnames):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(dirpath, d))
                dirnames.remove(d)
    return {"python": asset["name"].split("-")[1]}


def build_mariadb_windows(root, tmp):
    info = json.loads(get(f"https://downloads.mariadb.org/rest-api/mariadb/{MARIADB_SERIES}/"))
    version = PINS["mariadb"] if PINS else sorted(info["releases"], key=lambda s: [int(x) for x in s.split(".")])[-1]
    if version not in info["releases"]:
        raise SystemExit(f"MariaDB {version} is not listed by mariadb.org any more: raise the pin.")
    name = f"mariadb-{version}-winx64.zip"
    f = next(x for x in info["releases"][version]["files"] if x["file_name"] == name)
    archive = os.path.join(tmp, name)
    download(f["file_download_url"].replace("http://", "https://"), archive, f["checksum"]["sha256sum"])
    import zipfile
    src = os.path.join(tmp, "mariadb-src")
    with zipfile.ZipFile(archive) as z:
        z.extractall(src)
    top = os.path.join(src, os.listdir(src)[0])
    dst = os.path.join(root, "mariadb")
    os.makedirs(os.path.join(dst, "bin"))
    # mysqld.exe: a 13 KB starter of server.dll, like mariadbd.exe; mariadb-install-db.exe runs it by that name
    keep = ["mariadbd.exe", "mysqld.exe", "mariadb.exe", "mariadb-dump.exe", "mariadb-admin.exe", "mariadb-install-db.exe",
            "my_print_defaults.exe"]
    for b in keep:
        shutil.copy2(os.path.join(top, "bin", b), os.path.join(dst, "bin", b))
    for d in os.listdir(os.path.join(top, "bin")):       # the DLLs they load (server.dll, the Visual C++ runtime, …)
        if d.lower().endswith(".dll"):
            shutil.copy2(os.path.join(top, "bin", d), os.path.join(dst, "bin", d))
    share_src, share_dst = os.path.join(top, "share"), os.path.join(dst, "share")
    os.makedirs(share_dst)
    for entry in os.listdir(share_src):
        path = os.path.join(share_src, entry)
        if entry.endswith(".sql") or entry in ("english", "charsets"):
            (shutil.copytree if os.path.isdir(path) else shutil.copy2)(path, os.path.join(share_dst, entry))
    return {"mariadb": version}


def build_python(root, tmp):
    rel = github_release("astral-sh/python-build-standalone", PINS and PINS["python-build-standalone"])
    pattern = python_asset_pattern("x86_64-unknown-linux-gnu")
    asset = next(a for a in rel["assets"] if pattern.match(a["name"]))
    sums = next(a for a in rel["assets"] if a["name"] == "SHA256SUMS")
    sha = next(l.split()[0] for l in get(sums["browser_download_url"]).decode().splitlines() if l.endswith(asset["name"]))
    archive = os.path.join(tmp, asset["name"])
    download(asset["browser_download_url"], archive, sha)
    with tarfile.open(archive) as t:
        t.extractall(root, filter="data")          # -> root/python
    py = os.path.join(root, "python", "bin", "python3")
    pip_install(py, False)
    lib = os.path.join(root, "python", "lib", f"python{PYTHON_SERIES}")
    for junk in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"):
        shutil.rmtree(os.path.join(lib, junk), ignore_errors=True)
    site = os.path.join(lib, "site-packages")
    for junk in os.listdir(site):          # pip installed what is needed; the launcher installs nothing
        if junk == "pip" or junk.startswith("pip-"):
            shutil.rmtree(os.path.join(site, junk))
    pylib = os.path.join(root, "python", "lib")
    for f in os.listdir(pylib):            # Tcl/Tk: no tkinter
        if f.startswith(("libtcl", "libtk", "tcl", "tk", "itcl", "thread")):
            path = os.path.join(pylib, f)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    for f in os.listdir(os.path.join(lib, "lib-dynload")):
        if f.startswith("_tkinter"):
            os.remove(os.path.join(lib, "lib-dynload", f))
    for dirpath, dirnames, filenames in os.walk(os.path.join(root, "python")):
        for d in list(dirnames):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(dirpath, d))
                dirnames.remove(d)
        for f in filenames:                # debug symbols: libpython alone 104 -> 21 MB
            if ".so" in f and not os.path.islink(os.path.join(dirpath, f)):
                subprocess.run(["strip", "--strip-unneeded", os.path.join(dirpath, f)], capture_output=True)
    version = asset["name"].split("-")[1]
    return {"python": version}


def build_mariadb(root, tmp):
    info = json.loads(get(f"https://downloads.mariadb.org/rest-api/mariadb/{MARIADB_SERIES}/"))
    version = PINS["mariadb"] if PINS else sorted(info["releases"], key=lambda s: [int(x) for x in s.split(".")])[-1]
    if version not in info["releases"]:
        raise SystemExit(f"MariaDB {version} is not listed by mariadb.org any more: raise the pin.")
    name = f"mariadb-{version}-linux-systemd-x86_64.tar.gz"
    f = next(x for x in info["releases"][version]["files"] if x["file_name"] == name)
    archive = os.path.join(tmp, name)
    download(f["file_download_url"].replace("http://", "https://"), archive, f["checksum"]["sha256sum"])
    src = os.path.join(tmp, "mariadb-src")
    with tarfile.open(archive) as t:
        t.extractall(src, filter="data")
    top = os.path.join(src, os.listdir(src)[0])
    dst = os.path.join(root, "mariadb")
    os.makedirs(os.path.join(dst, "bin"))
    keep = ["mariadbd", "mariadb", "mariadb-dump", "mariadb-admin", "my_print_defaults", "resolveip"]
    for b in keep:
        for cand in (os.path.join(top, "bin", b), os.path.join(top, "sbin", b)):
            if os.path.exists(cand):
                shutil.copy2(os.path.realpath(cand), os.path.join(dst, "bin", b))
                break
    for cand in (os.path.join(top, "scripts", "mariadb-install-db"), os.path.join(top, "bin", "mariadb-install-db")):
        if os.path.exists(cand):
            shutil.copy2(os.path.realpath(cand), os.path.join(dst, "bin", "mariadb-install-db"))
            break
    # share: the bootstrap SQL, the English messages, the character sets
    share_src = os.path.join(top, "share")
    share_dst = os.path.join(dst, "share")
    os.makedirs(share_dst)
    for entry in os.listdir(share_src):
        path = os.path.join(share_src, entry)
        if entry.endswith(".sql") or entry in ("english", "charsets"):
            (shutil.copytree if os.path.isdir(path) else shutil.copy2)(path, os.path.join(share_dst, entry))
    # only the libraries the programs load (ldd, with the tarball's own lib/ searched first), not its whole
    # lib/ (the embedded server, Galera and the plugins are most of its size)
    os.makedirs(os.path.join(dst, "lib"), exist_ok=True)
    env = dict(os.environ, LD_LIBRARY_PATH=os.path.join(top, "lib"))
    have = set()
    for b in ("mariadbd", "mariadb", "mariadb-dump", "mariadb-admin", "my_print_defaults", "resolveip"):
        if not os.path.exists(os.path.join(dst, "bin", b)):
            continue
        out = subprocess.run(["ldd", os.path.join(dst, "bin", b)], capture_output=True, text=True, env=env).stdout
        for line in out.splitlines():
            m = re.match(r"\s*(\S+) => (/\S+)", line)
            name = os.path.basename(m.group(1)) if m else ""
            if m and not GLIBC.match(name) and name not in have:
                shutil.copy2(os.path.realpath(m.group(2)), os.path.join(dst, "lib", name))
                have.add(name)
    for f in os.listdir(os.path.join(dst, "lib")):
        subprocess.run(["strip", "--strip-unneeded", os.path.join(dst, "lib", f)], capture_output=True)
    for b in os.listdir(os.path.join(dst, "bin")):
        subprocess.run(["strip", "--strip-unneeded", os.path.join(dst, "bin", b)], capture_output=True)
    return {"mariadb": version}


def build_umu(root, tmp):
    rel = github_release("Open-Wine-Components/umu-launcher", PINS and PINS["umu"])
    asset = next(a for a in rel["assets"] if a["name"].endswith("-zipapp.tar"))
    archive = os.path.join(tmp, asset["name"])
    download(asset["browser_download_url"], archive)
    with tarfile.open(archive) as t:
        t.extractall(os.path.join(tmp, "umu"), filter="data")
    zipapp = next(os.path.join(d, f) for d, _, files in os.walk(os.path.join(tmp, "umu")) for f in files if f == "umu-run")
    os.makedirs(os.path.join(root, "umu"))
    shutil.copy2(zipapp, os.path.join(root, "umu", "umu-run"))
    os.chmod(os.path.join(root, "umu", "umu-run"), 0o755)
    return {"umu": rel["tag_name"]}


NOTICE_WINDOWS = """Emberkin runtime (Windows) – what is in here

python/   CPython {python} (python-build-standalone, https://github.com/astral-sh/python-build-standalone):
          PSF License and the licenses of its bundled libraries (see the project page);
          with pymysql (MIT), anthropic (Apache-2.0 with earlier MIT contributions), psutil (BSD-3-Clause)
          and their dependencies (see their dist-info folders)
mariadb/  MariaDB Server {mariadb} (https://mariadb.org, source https://github.com/MariaDB/server): GPL-2.0;
          with the Microsoft Visual C++ runtime DLLs MariaDB ships
"""

NOTICE = """Emberkin runtime – what is in here

python/   CPython {python} (python-build-standalone, https://github.com/astral-sh/python-build-standalone):
          PSF License and the licenses of its bundled libraries (python/share/... and the project page);
          with pymysql (MIT), anthropic (Apache-2.0 with earlier MIT contributions)
          and their dependencies (see their dist-info folders)
mariadb/  MariaDB Server {mariadb} (https://mariadb.org): GPL-2.0
umu/      umu-launcher {umu} (https://github.com/Open-Wine-Components/umu-launcher): GPL-3.0
"""


# --- packing -------------------------------------------------------------------------------------

def pack(root, path):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        entries = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for n in dirnames + sorted(filenames):
                entries.append(os.path.join(dirpath, n))
        for full in sorted(entries, key=lambda p: os.path.relpath(p, root)):
            info = tar.gettarinfo(full, arcname=os.path.relpath(full, root).replace(os.sep, "/"))
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
            if info.isfile():
                with open(full, "rb") as f:
                    tar.addfile(info, f)
            else:
                tar.addfile(info)
    with open(path, "wb") as out, gzip.GzipFile(fileobj=out, mode="wb", mtime=0, compresslevel=6, filename="") as gz:
        gz.write(raw.getvalue())


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="dist")
    ap.add_argument("--platform", choices=["linux-x64", "windows-x64"], default="linux-x64")
    ap.add_argument("--latest", action="store_true", help="the newest versions instead of tools/runtime-pins.json")
    args = ap.parse_args()
    global PINS
    pins_sha = None
    if not args.latest:
        PINS, pins_sha = load_pins()
    windows = args.platform == "windows-x64"
    os.makedirs(args.out, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="emberkin-runtime-") as tmp:
        root = os.path.join(tmp, "runtime")
        os.makedirs(root)
        versions = {}
        parts = ((("Python", build_python_windows), ("MariaDB", build_mariadb_windows)) if windows else
                 (("Python", build_python), ("MariaDB", build_mariadb), ("umu", build_umu)))
        for name, build in parts:
            print(f"{name} …", flush=True)
            versions.update(build(root, tmp))
        with open(os.path.join(root, "NOTICE"), "w", encoding="utf-8") as f:
            f.write((NOTICE_WINDOWS if windows else NOTICE).format(**versions))
        path = os.path.join(args.out, f"runtime-{args.platform}.tar.gz")
        pack(root, path)
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    meta = {"file": os.path.basename(path), "sha256": sha, "size": os.path.getsize(path), "platform": args.platform,
            "versions": versions}
    if pins_sha:
        meta["pins"] = pins_sha       # (build_release re-uses the previous runtime when this and the versions match)
    with open(os.path.join(args.out, f"runtime-{args.platform}.json"), "w") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
