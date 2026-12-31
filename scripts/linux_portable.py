"""Opt-in desktop system library profile for staged development AppImages."""
from pathlib import Path
import json
import re
import shutil
import sys
import sysconfig
import tarfile

from scripts.audit_linux_appimage import command, digest, elf, inspect


def externalize(appdir, report):
    internal = appdir / "usr/bin/gamewallpaper/_internal"
    removed = []
    for entry in report["elf"]:
        path = appdir / entry["path"]
        matches = entry["exact_origin_matches"]
        if (path.parent != internal or not path.name.startswith("lib") or ".so" not in path.name
                or not matches or not all(m.startswith(("debian:", "host:")) for m in matches)):
            continue
        if path.is_symlink() or digest(path) != entry["sha256"]:
            raise ValueError(f"Staged library changed: {path.name}")
        path.unlink()
        removed.append(path.name)
    return removed


# Version definitions exported by Ubuntu 22.04's libstdc++.so.6.
LIMITS = {"GLIBCXX": (3, 4, 30), "CXXABI": (1, 3, 13)}


def cxx_requirements(output):
    needs = output.partition("Version needs section")[2]
    for family, version in re.findall(r"Name: (GLIBCXX|CXXABI)_(\d+(?:\.\d+)+)\b", needs):
        yield family, tuple(map(int, version.split(".")))


def check_cxx(appdir):
    highest = {}
    for path in sorted(appdir.rglob("*")):
        if not elf(path):
            continue
        data = command("readelf", "-W", "--version-info", str(path))
        for family, version in cxx_requirements(data):
            if version > LIMITS[family]:
                value = ".".join(map(str, version))
                raise ValueError(f"{path.name} requires unsupported {family}_{value}")
            highest[family] = max(version, highest.get(family, ()))
    return {k: ".".join(map(str, v)) for k, v in highest.items()}


# Linux retains the Wayland module in addition to the shared Qt source set.
def desktop_qt_archives():
    from scripts.collect_qt_sources import ARCHIVES, BASE, QT_VERSION
    return (*ARCHIVES[:4], (
        f"qtwayland-everywhere-src-{QT_VERSION}.tar.xz", BASE, 908124,
        "226cafcfd3b8c009f178d157d0772f902f6ee693ee39d219aba50eef0473c143",
    ))


# The exact runtime build recipe pins libfuse and squashfuse; ICU 73.2 was
# identified by calling u_getVersion_73 in the bundled library.
NATIVE_NOTICE_ARCHIVES = (
    ("fuse-3.15.0.tar.xz", "70589cfd5e1cff7ccd6ac91c86c01be340b227285c5e200baa284e401eea2ca0",
     "fuse-3.15.0/LICENSE", "libfuse-LICENSE.txt"),
    ("fuse-3.15.0.tar.xz", "70589cfd5e1cff7ccd6ac91c86c01be340b227285c5e200baa284e401eea2ca0",
     "fuse-3.15.0/LGPL2.txt", "libfuse-LGPL-2.1.txt"),
    ("fuse-3.15.0.tar.xz", "70589cfd5e1cff7ccd6ac91c86c01be340b227285c5e200baa284e401eea2ca0",
     "fuse-3.15.0/GPL2.txt", "libfuse-GPL-2.txt"),
    ("squashfuse-0.5.2.tar.gz", "db0238c5981dabbd80ee09ae15387f390091668ca060a7bc38047912491443d3",
     "squashfuse-0.5.2/LICENSE", "squashfuse-LICENSE.txt"),
    ("icu4c-73_2-src.tgz", "818a80712ed3caacd9b652305e01afc7fa167e6f2e94996da44b90c2ab604ce1",
     "icu/LICENSE", "ICU-LICENSE.txt"),
)


def native_notices(sources, docs):
    records = []
    for name, expected, member, output in NATIVE_NOTICE_ARCHIVES:
        archive = sources / name
        if digest(archive) != expected:
            raise ValueError(f"Unreviewed source archive: {name}")
        with tarfile.open(archive, "r:*") as stream:
            entry = stream.getmember(member)
            if not entry.isfile() or not 0 < entry.size <= 1024 * 1024:
                raise ValueError(f"Invalid license member: {member}")
            with stream.extractfile(entry) as license_stream:
                (docs / output).write_bytes(license_stream.read())
        records.append(dict(archive=name, sha256=expected, notice=output))
    return records


def prepare(appdir, sources, runtime):
    from scripts.collect_qt_sources import verify, copy_source_notices
    from scripts.build_opencv_source import verify_config
    import cv2
    modules = verify_config(cv2.getBuildInformation())
    internal = appdir / "usr/bin/gamewallpaper/_internal"
    extension, = (internal / "cv2").glob("cv2*.so")
    installed, = Path(cv2.__file__).parent.glob("cv2*.so")
    if digest(extension) != digest(installed):
        raise ValueError("Frozen OpenCV mismatch")
    if any((internal / "opencv_python_headless.libs").glob("*.so*")):
        raise ValueError("Unexpected private OpenCV dependencies")
    docs = appdir / "usr/share/doc/gamewallpaper"
    removed = externalize(appdir, inspect(appdir, compare=True))
    reports = []
    for name, _, size, sha in desktop_qt_archives():
        archive = sources / name
        verify(archive, size, sha)
        report = copy_source_notices(archive, docs / "qt-notices")
        if report["unresolved"]:
            raise ValueError(f"Unresolved attribution in {name}")
        reports.append(dict(report, sha256=sha))
    if len(reports) != len(desktop_qt_archives()):
        raise ValueError("Incomplete Qt archive set")
    from scripts.linux_runtime import stage_runtime, LOCAL_RUNTIME
    if stage_runtime(sources, docs, runtime) == LOCAL_RUNTIME:
        from scripts.linux_python_provenance import stage_python
        stage_python(sources, docs, appdir)
    shutil.copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", docs / "CPython-LICENSE.txt")
    (docs / "desktop-profile.json").write_text(json.dumps(dict(
        python=sys.version.split()[0], opencv_modules=modules, externalized=removed,
        cxx_max_required=check_cxx(appdir), qt_sources=reports,
        native_notices=native_notices(sources, docs)), indent=2), encoding="utf-8")
