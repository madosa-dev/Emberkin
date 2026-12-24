"""Build the Windows server's libcrypto from the official release in GitHub Actions."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

# GitHub release API, assets[].digest for the upstream .tar.gz (not GitHub's source snapshot).
VERSION = "3.5.10"
SHA256 = "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"
NAME = f"openssl-{VERSION}"
URL = f"https://github.com/openssl/openssl/releases/download/{NAME}/{NAME}.tar.gz"


def build(work, prefix):
    archive = work / f"{NAME}.tar.gz"
    with urllib.request.urlopen(URL, timeout=120) as response, archive.open("xb") as target:
        shutil.copyfileobj(response, target)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise SystemExit(f"Wrong SHA256 for {archive.name}")
    source = work / "src"
    source.mkdir()
    with tarfile.open(archive) as tar:
        tar.extractall(source, filter="data")

    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    vs = subprocess.check_output([vswhere, "-latest", "-version", "[17.0,18.0)", "-products", "*",
                                  "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                  "-property", "installationPath"], text=True).strip()
    if not vs:
        raise SystemExit("Visual Studio 2022 x64 tools not found")
    vcvars = Path(vs) / "VC/Auxiliary/Build/vcvars64.bat"
    # windows-2022 has Perl and ml64 but does not guarantee NASM. With no-module,
    # providers/build.info links legacy (RC4) into libcrypto, independent of CWD.
    # install_dev depends on install_runtime_libs and builds no command-line tools.
    command = (f'"{vcvars}" && perl Configure VC-WIN64A shared no-asm no-module no-tests no-docs no-apps '
               f'--prefix="{prefix}" --libdir=lib && nmake /nologo install_dev')
    subprocess.run(f'cmd.exe /d /s /c "{command}"', cwd=source / NAME, check=True, timeout=1800)
    shutil.copyfile(source / NAME / "LICENSE.txt", prefix / "OpenSSL-LICENSE.txt")
    (prefix / "OpenSSL-NOTICE.txt").write_text(
        f"OpenSSL {VERSION} (libcrypto, including the legacy provider)\n"
        f"Copyright The OpenSSL Project Authors. Apache-2.0, see OpenSSL-LICENSE.txt.\n"
        f"Source: {URL}\nSHA256: {SHA256}\n", encoding="utf-8")


if __name__ == "__main__":
    prefix = Path.cwd() / "openssl"
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        build(Path(folder), prefix)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
        env.write(f"WIN_OPENSSL_DIR={prefix.as_posix()}\nOPENSSL_VERSION={VERSION}\n")
