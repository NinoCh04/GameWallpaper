"""Experimental, manually invoked Linux AppImage build; never publishes or downloads.

Default mode prints the plan. A real build needs an isolated build environment,
local PyInstaller, a trusted appimagetool and matching local type-2 runtime.
This is development-only, not a Linux licensing or compatibility certification.
"""
import argparse
import json
import importlib.metadata as md
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "GameWallpaper-development-x86_64.AppImage"


def freeze_command(root, work):
    return [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
            "--name", "gamewallpaper", "--distpath", str(work / "dist"),
            "--workpath", str(work / "build"), "--specpath", str(work),
            "--add-data", f"{root / 'locales'}:locales",
            "--add-data", f"{root / 'assets-generated'}:assets-generated",
            str(root / "launcher.py")]


def stage_appdir(root, frozen, destination):
    from build_icon import make_icon
    destination.mkdir()
    shutil.copytree(frozen, destination / "usr/bin/gamewallpaper", symlinks=True)
    executable = destination / "usr/bin/gamewallpaper/gamewallpaper"
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise OSError("Frozen executable unavailable")
    entry = destination / "AppRun"
    entry.write_text('#!/bin/sh\nset -eu\nHERE="$(dirname "$(readlink -f "$0")")"\nexec "$HERE/usr/bin/gamewallpaper/gamewallpaper" "$@"\n', encoding="utf-8")
    entry.chmod(0o755)
    desktop = destination / "gamewallpaper.desktop"
    desktop.write_text("[Desktop Entry]\nType=Application\nName=GameWallpaper\n"
                       "Exec=gamewallpaper\nIcon=gamewallpaper\nTerminal=false\n"
                       "Categories=Utility;\n", encoding="utf-8")
    make_icon().save(destination / "gamewallpaper.png")
    (destination / ".DirIcon").symlink_to("gamewallpaper.png")
    notices = destination / "usr/share/doc/gamewallpaper"
    notices.mkdir(parents=True)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(root / name, notices / name)
    # Base notices only. Exact runtime and source-license audit is still due.
    (notices / "DEVELOPMENT_ONLY.txt").write_text(
        "Not a release: exact Linux native dependency/source inventory and compatibility tests are pending.\n",
        encoding="utf-8")


def audit_appdir(root, appdir, runtime, max_glibc):
    from packaging.utils import canonicalize_name
    from scripts.audit_linux_appimage import digest, inspect, version_tuple
    from scripts.release_compliance import copy_notices, runtime_names
    from scripts.linux_wheel_sboms import collect, verify

    notices = appdir / "usr/share/doc/gamewallpaper"
    for name in ("GPL-3.0.txt", "LGPL-3.0.txt"):
        shutil.copyfile(root / "licenses" / name, notices / name)
    distributions = {canonicalize_name(d.metadata["Name"]): d for d in md.distributions()}
    selected = runtime_names(distributions, (root / "requirements.txt").read_text(
        encoding="utf-8").splitlines()) | {"pyinstaller"}
    collected = {}
    for name in sorted(selected):
        dist = distributions[name]
        collected[name] = {"version": dist.version, "notice_files": copy_notices(
            dist, notices / "wheel-notices" / name),
            "sboms": collect(dist, name, notices)}
    inventory = inspect(appdir, compare=True)
    inventory["runtime_sha256"] = digest(runtime)
    inventory["build_python"] = sys.version.split()[0]
    inventory["wheel_notices"] = collected
    if (notices / "desktop-profile.json").is_file():
        verify(notices, inventory)
    inventory["status"] = "development-only; native/source licenses not certified"
    (notices / "NATIVE_INVENTORY.json").write_text(json.dumps(inventory, indent=2) + "\n",
                                                     encoding="utf-8")
    measured = inventory["glibc_max_required"]
    if not measured:
        raise RuntimeError("No versioned GLIBC requirements found in the candidate")
    if max_glibc is not None and version_tuple(measured) > max_glibc:
        raise RuntimeError(f"GLIBC compatibility gate failed: found {measured}")
    print(f"Native inventory: {inventory['elf_count']} ELF files; GLIBC {measured}")


def main(argv=None):
    from scripts.audit_linux_appimage import version_tuple
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Explicitly create a local development candidate")
    parser.add_argument("--appimagetool", type=Path)
    parser.add_argument("--runtime-file", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / NAME)
    parser.add_argument("--max-glibc", type=version_tuple,
                        help="Reject candidates requiring newer GLIBC (requires readelf)")
    parser.add_argument("--desktop-sources", type=Path, help="Use host desktop libraries and verified local notice archives")
    args = parser.parse_args(argv)
    if not args.build:
        print(json.dumps({"mode": "plan", "architecture": "x86_64", "output": str(args.output),
            "freeze": freeze_command(ROOT, Path("<temporary-build-directory>")),
            "steps": ["freeze in a clean Linux environment", "offscreen Qt smoke test",
                      "stage AppDir with launcher, icon and base notices",
                      "collect installed wheel notices and inspect ELF dependencies",
                      "pack with local appimagetool and local type-2 runtime",
                      "test on supported Linux systems and review exact licenses before release"]}, indent=2))
        return 0
    if not sys.platform.startswith("linux") or platform.machine() != "x86_64":
        parser.error("The initial development target is Linux x86_64")
    if not args.appimagetool or not args.runtime_file:
        parser.error("--build requires --appimagetool and --runtime-file")
    tool, runtime = args.appimagetool.resolve(), args.runtime_file.resolve()
    if not tool.is_file() or not os.access(tool, os.X_OK) or not runtime.is_file():
        parser.error("Local appimagetool or runtime file is unavailable")
    output = args.output.resolve()
    if output.exists():
        parser.error("Output already exists; choose a different path")
    if not shutil.which("readelf"):
        parser.error("readelf (binutils) is required for the native inventory")
    from build_icon import main as generate_icon
    generate_icon()
    with tempfile.TemporaryDirectory(prefix="gamewallpaper-build-") as folder:
        work = Path(folder)
        subprocess.run(freeze_command(ROOT, work), cwd=ROOT, check=True)
        frozen = work / "dist/gamewallpaper"
        subprocess.run([str(frozen / "gamewallpaper"), "--smoke-test"],
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, check=True)
        appdir = work / "GameWallpaper.AppDir"
        stage_appdir(ROOT, frozen, appdir)
        if args.desktop_sources:
            from scripts.linux_portable import prepare
            prepare(appdir, args.desktop_sources, runtime)
            subprocess.run([str(appdir / "AppRun"), "--smoke-test"], check=True,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        audit_appdir(ROOT, appdir, runtime, args.max_glibc)
        candidate = work / NAME
        subprocess.run([str(tool), "--runtime-file", str(runtime), str(appdir), str(candidate)],
                       env={**os.environ, "ARCH": "x86_64"}, check=True)
        if not candidate.is_file():
            raise OSError("appimagetool did not produce an AppImage")
        output.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive destination; never overwrite a release file.
        with candidate.open("rb") as source, output.open("xb") as target:
            shutil.copyfileobj(source, target)
        output.chmod(0o755)
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
