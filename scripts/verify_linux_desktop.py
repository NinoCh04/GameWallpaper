"""Recheck a trusted local desktop AppImage after packaging, without FUSE."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from scripts.audit_linux_appimage import digest, elf, glibc_needs, command, version_tuple
from scripts.linux_portable import check_cxx, desktop_qt_archives, NATIVE_NOTICE_ARCHIVES


def verify_tree(root):
    docs = root / "usr/share/doc/gamewallpaper"
    inventory = json.loads((docs / "NATIVE_INVENTORY.json").read_text())
    profile = json.loads((docs / "desktop-profile.json").read_text())
    expected = {entry["path"]: entry["sha256"] for entry in inventory["elf"]}
    actual = {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*") if elf(p)}
    if not actual or actual != expected or len(actual) != inventory["elf_count"]:
        raise ValueError("Extracted ELF inventory mismatch")
    if check_cxx(root) != profile["cxx_max_required"]:
        raise ValueError("C++ requirements differ from staged profile")
    versions = [version_tuple(v) for name in actual
                for v in glibc_needs(command("readelf", "-W", "--version-info", str(root / name)))]
    if not versions or max(versions) > (2, 35) or max(versions) != version_tuple(inventory["glibc_max_required"]):
        raise ValueError("Unexpected GLIBC requirements")
    if any(Path(name).name.startswith(("libavcodec", "libavformat", "libswscale")) for name in actual):
        raise ValueError("Unexpected FFmpeg library")
    if ({item["archive"]: item["sha256"] for item in profile["qt_sources"]}
            != {name: sha for name, _, _, sha in desktop_qt_archives()}
            or any(item["unresolved"] for item in profile["qt_sources"])):
        raise ValueError("Incomplete Qt notice collection")
    expected_notices = {notice: (name, sha) for name, sha, _, notice in NATIVE_NOTICE_ARCHIVES}
    actual_notices = {r["notice"]: (r["archive"], r["sha256"]) for r in profile.get("native_notices", [])}
    if actual_notices != expected_notices or any(not (docs / notice).is_file() for notice in actual_notices):
        raise ValueError("Incomplete native notice collection")
    from scripts.linux_wheel_sboms import verify
    from scripts.linux_runtime import verify_runtime_notices, LOCAL_RUNTIME
    verify_runtime_notices(docs, inventory["runtime_sha256"])
    if inventory["runtime_sha256"] == LOCAL_RUNTIME:
        from scripts.linux_python_provenance import verify_python
        verify_python(docs, root)
    sbom_count = verify(docs, inventory)
    print(f"Verified {len(actual)} ELF files, version requirements and {sbom_count} upstream wheel SBOMs")


def check_loaded(debug, roots):
    paths = re.findall(r"calling init:\s+([^\n]+)", debug)
    if not paths:
        raise ValueError("Loader diagnostics missing")
    for line in paths:
        path = Path(line.strip()).resolve()
        if not any(path.is_relative_to(base) for base in roots):
            raise ValueError(f"Unexpected host dependency: {path}")
    return len(paths)


def smoke(root, sysroot, env):
    app = root / "usr/bin/gamewallpaper"
    lib = sysroot / "lib/x86_64-linux-gnu"
    search = os.pathsep.join(map(str, (app / "_internal", lib, sysroot / "usr/lib/x86_64-linux-gnu")))
    inventory = json.loads((root / "usr/share/doc/gamewallpaper/NATIVE_INVENTORY.json").read_text())
    checked = 0
    for entry in inventory["elf"]:
        if not entry["needed"]:
            continue
        binary = root / entry["path"]
        listing = subprocess.run([str(lib / "ld-linux-x86-64.so.2"), "--inhibit-cache",
                                  "--library-path", search, "--list", str(binary)],
                                 env=env, capture_output=True, text=True, timeout=15)
        # ld.so may report missing symbol versions even with a zero exit status.
        if listing.returncode or listing.stderr:
            raise RuntimeError(f"{binary.name}: {listing.stderr.strip()}")
        for line in listing.stdout.splitlines():
            if " => " in line:
                resolved = line.partition(" => ")[2].rsplit(" (", 1)[0].strip()
                if not Path(resolved).is_absolute() or not any(
                        Path(resolved).resolve().is_relative_to(base) for base in (root, sysroot)):
                    raise ValueError(f"{binary.name}: unexpected resolution {line}")
        checked += 1
    print(f"Checked dependency resolution of {checked} dynamically linked files")
    result = subprocess.run([str(lib / "ld-linux-x86-64.so.2"), "--inhibit-cache",
                             "--library-path", search, str(app / "gamewallpaper"), "--smoke-test"],
                            env=dict(env, LD_LIBRARY_PATH=search, LD_DEBUG="libs"),
                            stderr=subprocess.PIPE, text=True, timeout=90)
    if result.returncode:
        errors = [line for line in result.stderr.splitlines() if not re.match(r"^\s*\d+:", line)]
        raise RuntimeError("Sysroot smoke test failed\n" + "\n".join(errors[-15:]))
    count = check_loaded(result.stderr, (root, sysroot))
    print(f"Sysroot smoke test passed, {count} library initializations checked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--sysroot", type=Path, help="Trusted Ubuntu 22.04 x86_64 filesystem tree")
    args = parser.parse_args()
    image = args.image.resolve(strict=True)
    with tempfile.TemporaryDirectory() as temp:
        env = dict(PATH="/usr/bin:/bin", HOME=temp, QT_QPA_PLATFORM="offscreen", LANG="C.UTF-8")
        subprocess.run([str(image), "--smoke-test"], cwd=temp, check=True, timeout=120,
                       env=dict(env, APPIMAGE_EXTRACT_AND_RUN="1"))
        subprocess.run([str(image), "--appimage-extract"], cwd=temp, env=env, check=True,
                       stdout=subprocess.DEVNULL, timeout=120)
        root = (Path(temp) / "squashfs-root").resolve(strict=True)
        verify_tree(root)
        from scripts.linux_runtime import verify_local_header
        inventory = json.loads((root / "usr/share/doc/gamewallpaper/NATIVE_INVENTORY.json").read_text())
        verify_local_header(image, inventory["runtime_sha256"])
        if args.sysroot:
            smoke(root, args.sysroot.resolve(strict=True), env)
    print("SHA256", digest(image))


if __name__ == "__main__":
    main()
