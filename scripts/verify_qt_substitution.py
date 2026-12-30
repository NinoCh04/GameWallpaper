"""Limited replacement test of a disposable Windows bundle copy.

Append an inert PE overlay marker, exercise the native Qt backends, and verify
the actual loaded paths. This tests that GameWallpaper does not require the
original file hashes; it is not an ABI test of source-rebuilt libraries.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

MARKER = b"\nGameWallpaper Qt replacement probe v1\n"
QT_FILES = ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll",
            "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "QtNetwork.pyd",
            "pyside6.abi3.dll", "shiboken6.abi3.dll", "qoffscreen.dll", "qwindows.dll")


def mark_copied_libraries(bundle):
    for name in QT_FILES:
        entries = [p for p in (bundle / "_internal").rglob("*")
                   if p.is_file() and p.name.lower() == name.lower()]
        if len(entries) != 1:
            raise RuntimeError(f"Expected one {name}; found {len(entries)}")
        with entries[0].open("ab") as stream:
            stream.write(MARKER)


def verify(bundle):
    if os.name != "nt":
        raise RuntimeError("The frozen Qt replacement probe requires Windows")
    with tempfile.TemporaryDirectory(prefix="GameWallpaper-qt-probe-") as tmp:
        clone = Path(tmp) / "GameWallpaper"
        shutil.copytree(bundle, clone)
        mark_copied_libraries(clone)
        for platform in ("offscreen", "windows"):
            env = dict(os.environ, QT_QPA_PLATFORM=platform,
                       GAMEWALLPAPER_VERIFY_QT_SUBSTITUTION="1")
            subprocess.run([str(clone / "GameWallpaper.exe"), "--smoke-test"],
                           cwd=clone, env=env, check=True, timeout=90)
            print(f"Modified-library substitution probe passed: {platform}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    verify(parser.parse_args().bundle)


if __name__ == "__main__":
    main()
