#!/usr/bin/env python3
"""Builds Emberkin's runtime for Linux x86_64 (on Ubuntu 24.04), Windows x64 (on Windows) or macOS arm64
(on a Mac with Apple silicon), in GitHub Actions.

Everything the launcher needs beyond the release's server, proxy and addon, so a player installs nothing:

  python/    CPython from python-build-standalone (sha256 checked) with pymysql and anthropic
  mariadb/   MariaDB's generic Linux build (sha256 from mariadb.org), cut down to the server, the client,
             dump, install-db and their share files; lib/ holds the libraries the host must not be relied on for
  umu/       umu-launcher's zipapp (it fetches the Steam runtime and Proton itself on the first game start)
  NOTICE     where each part comes from and its license

Windows (--platform windows-x64): python/ (python.exe, pythonw.exe) with psutil too, mariadb/ from MariaDB's
winx64 zip (bin/ with the programs and their DLLs, share/), no umu (the game runs as it is).

macOS (--platform macos-arm64): python/ with psutil and cryptography too (MySQL's caching_sha2_password over TCP needs
it), mysql/ from Oracle's MySQL 8.4 archive (MariaDB publishes none for macOS), licenses/ with every license text and
SOURCE.md, the GPL source to offer beside it. All files, the wheels too, are pinned with their sha256; the programs
stay as they were signed. tools/check_macos_package.py checks the result.

Out: runtime-<platform>.tar.gz (reproducible: sorted, no times, no owners) and runtime-<platform>.json.

  python3 tools/build_runtime.py --out dist [--platform windows-x64|macos-arm64] [--latest] [--downloads DIR]
Versions: tools/runtime-pins.json (python-build-standalone tag, CPython, MariaDB, umu, pip packages with every
dependency as a constraint); --latest takes the newest of each instead, to see what a raise of the pins brings
(not for macOS, whose pins carry checksums). --downloads (macOS): a folder with the pinned files, wheels in wheels/.
For macOS, stage the matching python-build-standalone LICENSE* files under python-notices/ as in build.yml.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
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
DOWNLOADS = None        # --downloads: files already here (still checked against their pins)
MACOS_PINS = re.compile(rb',\r?\n  "macos-arm64": \{.*?\n  \}', re.S)    # (a Windows checkout has CRLF)


def load_pins(platform):
    """The pins and the hash that says whether a platform's runtime is still the same. The macOS block does not count
    for Linux and Windows: a new MySQL for macOS must not make their players download their runtime again."""
    with open(PINS_PATH, "rb") as f:
        raw = f.read()
    if platform != "macos-arm64":
        raw, found = MACOS_PINS.subn(b"", raw)
        if found != 1:
            raise SystemExit("runtime-pins.json: the macos-arm64 block is not where load_pins expects it.")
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


def download_pinned(pin, tmp):
    """A file from the pins (file, urls, size, sha256): from --downloads or the first address that has it."""
    dest = os.path.join(tmp, pin["file"])
    have = os.path.join(DOWNLOADS, pin["file"]) if DOWNLOADS else None
    if have and os.path.isfile(have):
        shutil.copyfile(have, dest)
    else:
        for url in pin["urls"]:
            print(f"  {url}", flush=True)
            if subprocess.run(["curl", "-fL", "--retry", "3", "-s", "-o", dest, url]).returncode == 0:
                break
        else:
            raise SystemExit(f"{pin['file']}: none of its addresses has it.")
    if os.path.getsize(dest) != pin["size"]:
        raise SystemExit(f"{pin['file']}: {os.path.getsize(dest)} bytes, not {pin['size']}")
    with open(dest, "rb") as f:
        found = hashlib.file_digest(f, "sha256").hexdigest()
    if found != pin["sha256"]:
        raise SystemExit(f"{pin['file']}: sha256 {found} != {pin['sha256']}")
    return dest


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


# --- macOS ----------------------------------------------------------------------------------------

def macos_requirements():
    """pip's requirements file for macOS: every wheel with its sha256. The versions are those of the other platforms."""
    wheels = PINS["macos-arm64"]["wheels"]
    norm = lambda s: re.sub(r"\[.*?\]", "", s).lower().replace("-", "_")
    have = {norm(w) for w in wheels}
    missing = [p for p in PINS["pip"] + PINS["pip-windows"] + PINS["constraints"] if norm(p) not in have]
    if missing:
        raise SystemExit("runtime-pins.json: no macOS wheel for " + ", ".join(missing))
    return "".join(f"{name} --hash=sha256:{sha}\n" for name, sha in wheels.items())


def build_python_macos(root, tmp):
    pin = PINS["macos-arm64"]["python"]
    if not python_asset_pattern("aarch64-apple-darwin").match(pin["file"]):
        raise SystemExit(f"runtime-pins.json: {pin['file']} is not the Python of the other platforms.")
    archive = download_pinned(pin, tmp)
    with tarfile.open(archive) as t:
        t.extractall(root, filter="data")          # -> root/python
    base = os.path.join(root, "python")
    py = os.path.join(base, "bin", "python3")
    requirements = os.path.join(tmp, "requirements.txt")
    with open(requirements, "w") as f:
        f.write(macos_requirements())
    wheels = os.path.join(DOWNLOADS, "wheels") if DOWNLOADS else ""
    source = ["--no-index", "--find-links", wheels] if os.path.isdir(wheels) else []
    # (no pip settings of this computer; no wheel means an error, nothing is compiled here)
    subprocess.run([py, "-I", "-m", "pip", "install", "--isolated", "--no-cache-dir", "--disable-pip-version-check",
                    "--quiet", "--require-hashes", "--only-binary", ":all:", "--no-compile", *source, "-r", requirements],
                   check=True)
    lib = os.path.join(base, "lib", f"python{PYTHON_SERIES}")
    for junk in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"):
        shutil.rmtree(os.path.join(lib, junk), ignore_errors=True)
    for f in os.listdir(os.path.join(lib, "lib-dynload")):
        if f.startswith("_tkinter"):
            os.remove(os.path.join(lib, "lib-dynload", f))
    # only the interpreter: pip's scripts name this build folder in their first line, the headers and libpython
    # (the interpreter does not link it) serve only programs that are built against it
    for f in os.listdir(os.path.join(base, "bin")):
        if f not in ("python", "python3", f"python{PYTHON_SERIES}"):
            os.remove(os.path.join(base, "bin", f))
    for f in os.listdir(os.path.join(base, "lib")):
        if f != f"python{PYTHON_SERIES}":
            path = os.path.join(base, "lib", f)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    for f in ("include", "share"):
        shutil.rmtree(os.path.join(base, f), ignore_errors=True)
    licenses = os.path.join(root, "licenses")
    os.makedirs(os.path.join(licenses, "python"))
    shutil.copyfile(os.path.join(lib, "LICENSE.txt"), os.path.join(licenses, "python", "LICENSE.txt"))
    standalone = os.path.join(licenses, "python", "standalone")
    os.makedirs(standalone)
    for name in sorted(os.listdir("python-notices")):
        if name.startswith("LICENSE") and os.path.isfile(os.path.join("python-notices", name)):
            shutil.copyfile(os.path.join("python-notices", name), os.path.join(standalone, name))
    site = os.path.join(lib, "site-packages")
    for name in sorted(os.listdir(site)):
        path = os.path.join(site, name)
        if name == "pip" or name.startswith("pip-"):
            shutil.rmtree(path)
        elif name.endswith(".dist-info"):
            # pip's list of files without the scripts removed above (their hash has this build folder's name in it)
            with open(os.path.join(path, "RECORD"), encoding="utf-8") as f:
                lines = [line for line in f if not line.startswith("../../../bin/")]
            with open(os.path.join(path, "RECORD"), "w", encoding="utf-8") as f:
                f.writelines(lines)
            texts = [os.path.join(d, f) for d, _, files in os.walk(path) for f in files
                     if "licenses" in os.path.relpath(d, path).split(os.sep)
                     or re.match(r"(?i)(licen[cs]e|copying|notice|authors|third.party)", f)]
            for text in texts:
                dst = os.path.join(licenses, "python-packages", name.removesuffix(".dist-info"))
                target = os.path.join(dst, os.path.relpath(text, path))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(text, target)
    for dirpath, dirnames, _ in os.walk(base):
        for d in list(dirnames):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(dirpath, d))
                dirnames.remove(d)
    return {"python": PINS["python"]}


# mysqld and the clients; of the plugins only the component mysqld loads by itself at every start (without it, it
# complains on stderr). caching_sha2_password is built in, the others (replication, keyring, LDAP …) nobody uses here
MYSQL_FILES = ("bin/mysqld", "bin/mysql", "bin/mysqldump", "bin/mysqladmin", "lib/plugin/component_reference_cache.so")


def macho_loads(path):
    """The libraries a program or library loads, as they are written in it (without a library's own name)."""
    show = lambda flag: subprocess.run(["otool", flag, path], check=True, capture_output=True, text=True).stdout
    own = show("-D").splitlines()[1:]
    return [m.group(1) for m in re.finditer(r"^\s+(\S.*?) \(compatibility version", show("-L"), re.M) if m.group(1) not in own]


def build_mysql_macos(root, tmp):
    pin = PINS["macos-arm64"]["mysql"]
    archive = download_pinned(pin, tmp)
    src = os.path.join(tmp, "mysql-src")
    with tarfile.open(archive) as t:
        t.extractall(src, filter="data")
    top = os.path.join(src, os.listdir(src)[0])
    dst = os.path.join(root, "mysql")
    # the programs and the libraries they load from beside them, unchanged (each keeps Oracle's signature); a link
    # (bin/libprotobuf-lite -> ../lib/...) stays a relative link
    todo = list(MYSQL_FILES)
    done = set()
    while todo:
        rel = todo.pop()
        if rel in done:
            continue
        done.add(rel)
        source, dest = os.path.join(top, rel), os.path.join(dst, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(source, dest, follow_symlinks=False)
        if os.path.islink(source):
            todo.append(os.path.normpath(os.path.join(os.path.dirname(rel), os.readlink(source))))
            continue
        for load in macho_loads(source):
            if load.startswith("@loader_path/"):
                todo.append(os.path.normpath(os.path.join(os.path.dirname(rel), load.removeprefix("@loader_path/"))))
            elif not load.startswith(("/usr/lib/", "/System/")) and "/" in load:
                raise SystemExit(f"{rel} loads {load}: where from?")
    # ICU's data for regular expressions; the character sets and the English messages, as on the other platforms
    shutil.copytree(os.path.join(top, "lib", "private"), os.path.join(dst, "lib", "private"), symlinks=True)
    for entry in ("charsets", "english"):
        shutil.copytree(os.path.join(top, "share", entry), os.path.join(dst, "share", entry))
    licenses = os.path.join(root, "licenses", "mysql")
    os.makedirs(licenses)
    for text in ("LICENSE", "README", os.path.join("docs", "INFO_SRC")):
        shutil.copyfile(os.path.join(top, text), os.path.join(licenses, os.path.basename(text)))
    source = pin["source"]
    with open(os.path.join(root, "licenses", "SOURCE.md"), "w", encoding="utf-8") as f:
        f.write(SOURCE_MACOS.format(version=pin["version"], archive=pin["file"], urls="\n".join(f"  {u}" for u in source["urls"]),
                                    **{k: source[k] for k in ("file", "size", "md5")}))
    return {"mysql": pin["version"]}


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

NOTICE_MACOS = """Emberkin runtime (macOS, Apple silicon) – what is in here

python/    CPython {python} (python-build-standalone, https://github.com/astral-sh/python-build-standalone):
           PSF License and bundled library notices in licenses/python/ (standalone includes
           notices for other configurations of the same upstream build too).
           with pymysql (MIT), anthropic (Apache-2.0 with earlier MIT contributions), psutil (BSD-3-Clause),
           cryptography (Apache-2.0 or BSD-3-Clause) and their dependencies
mysql/     MySQL Community Server {mysql} (https://www.mysql.com): GPL-2.0, parts of Oracle's macOS archive,
           unchanged; with OpenSSL (Apache-2.0), Protocol Buffers (BSD-3-Clause) and ICU (Unicode License)
licenses/  the license texts, and SOURCE.md: where the source of MySQL is
"""

SOURCE_MACOS = """# Source code of the GPL programs in this runtime

mysql/ holds programs, libraries and data files of MySQL Community Server {version} (GPL-2.0), taken unchanged from
Oracle's archive {archive}. The complete corresponding source, with the
libraries it bundles and the build files, is

  {file} ({size} bytes, MD5 {md5})
{urls}

Whoever publishes this runtime has to offer that file beside it.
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
    ap.add_argument("--platform", choices=["linux-x64", "windows-x64", "macos-arm64"], default="linux-x64")
    ap.add_argument("--latest", action="store_true", help="the newest versions instead of tools/runtime-pins.json")
    ap.add_argument("--downloads", metavar="DIR", help="macOS: take the pinned files from here when they are there")
    args = ap.parse_args()
    global PINS, DOWNLOADS
    pins_sha = None
    if not args.latest:
        PINS, pins_sha = load_pins(args.platform)
    windows, macos = args.platform == "windows-x64", args.platform == "macos-arm64"
    if macos and args.latest:
        ap.error("--latest does not work for macOS: its pins carry checksums, raise them in tools/runtime-pins.json")
    if macos:
        # Check the same minimum set as the final archive before fetching Python or MySQL.
        notices = Path("python-notices")
        required = ("LICENSE.openssl-3.txt", "LICENSE.zlib.txt")
        missing = [str(notices / name) for name in required
                   if not (notices / name).is_file() or not (notices / name).stat().st_size]
        if missing:
            ap.error("Missing or empty python-build-standalone notices (stage LICENSE* as in build.yml): "
                     + ", ".join(missing))
    DOWNLOADS = args.downloads and os.path.abspath(args.downloads)
    os.makedirs(args.out, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="emberkin-runtime-") as tmp:
        root = os.path.join(tmp, "runtime")
        os.makedirs(root)
        versions = {}
        parts = ((("Python", build_python_macos), ("MySQL", build_mysql_macos)) if macos else
                 (("Python", build_python_windows), ("MariaDB", build_mariadb_windows)) if windows else
                 (("Python", build_python), ("MariaDB", build_mariadb), ("umu", build_umu)))
        for name, build in parts:
            print(f"{name} …", flush=True)
            versions.update(build(root, tmp))
        with open(os.path.join(root, "NOTICE"), "w", encoding="utf-8") as f:
            f.write((NOTICE_MACOS if macos else NOTICE_WINDOWS if windows else NOTICE).format(**versions))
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
