"""Offline checks for what the release jobs keep when shrinking the Mac packages."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_runtime as runtime
import check_macos_package as check


class MacNotices(unittest.TestCase):
    def test_require_the_delivered_notices(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, entries in check.REQUIRED.items():
                root = Path(tmp) / name
                for entry in entries:
                    path = root / entry.lstrip("*")
                    if entry.endswith("/"):
                        path /= "test"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("test")
                    if entry.startswith("*"):
                        path.chmod(0o755)
                if name == "server-macos":
                    for lib in ("libcrypto.3", "libmysqlclient.24"):
                        (root / f"lib/licenses/{lib}.dylib-LICENSE.txt").write_text("test")
                self.assertEqual(list(check.missing(root, name)), [])
                for file in list(root.rglob("*")):
                    if file.is_file() and "licens" in str(file.relative_to(root)).lower():
                        file.unlink()
                        self.assertTrue(list(check.missing(root, name)), file)
                        file.write_text("test")

    def test_python_keeps_both_nested_wheel_licenses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "python/lib" / ("python" + runtime.PYTHON_SERIES)
            (root / "python/bin").mkdir(parents=True)
            (lib / "lib-dynload").mkdir(parents=True)
            (lib / "LICENSE.txt").write_text("CPython")
            wheel = lib / "site-packages/example-1.dist-info"
            for vendor in ("one", "two"):
                folder = wheel / "licenses" / vendor
                folder.mkdir(parents=True)
                (folder / "LICENSE").write_text(vendor)
            (wheel / "RECORD").write_text("")
            notices = root / "python-notices"
            notices.mkdir()
            (notices / "LICENSE.zlib.txt").write_text("zlib")
            pins, _ = runtime.load_pins("macos-arm64")
            old = os.getcwd()
            try:
                os.chdir(tmp)
                with patch.object(runtime, "PINS", pins), patch.object(runtime, "download_pinned"), \
                        patch.object(runtime.tarfile, "open"), patch.object(runtime.subprocess, "run"):
                    runtime.build_python_macos(tmp, tmp)
            finally:
                os.chdir(old)
            self.assertEqual((root / "licenses/python/standalone/LICENSE.zlib.txt").read_text(), "zlib")
            for vendor in ("one", "two"):
                path = root / "licenses/python-packages/example-1/licenses" / vendor / "LICENSE"
                self.assertEqual(path.read_text(), vendor)


if __name__ == "__main__":
    unittest.main()
