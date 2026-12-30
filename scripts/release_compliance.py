"""Audit the exact Windows onedir bundle; fail closed on unknown Qt binaries."""
from __future__ import annotations

import argparse
import ast
import os
import base64
import hashlib
import json
import importlib.metadata as md
import re
import shutil
import ssl
import sys
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
# Qt 6.12 licensing: https://doc.qt.io/qt-6/licensing.html
# Explicitly reviewed Qt binaries from the previous artifact. No QML UI is used.
QT_LIBS = {"qt6core.dll", "qt6gui.dll", "qt6network.dll", "qt6widgets.dll",
           "qt6opengl.dll", "qt6svg.dll", "pyside6.abi3.dll", "qtcore.pyd", "qtgui.pyd",
           "qtnetwork.pyd", "qtwidgets.pyd"}
QT_PLUGINS = {
    "generic/qtuiotouchplugin.dll", "iconengines/qsvgicon.dll",
    "imageformats/qgif.dll", "imageformats/qicns.dll", "imageformats/qico.dll",
    "imageformats/qjpeg.dll", "imageformats/qsvg.dll", "imageformats/qtga.dll",
    "imageformats/qtiff.dll", "imageformats/qwbmp.dll", "imageformats/qwebp.dll",
    "networkinformation/qnetworklistmanager.dll", "platforms/qdirect2d.dll",
    "platforms/qminimal.dll", "platforms/qoffscreen.dll", "platforms/qwindows.dll",
    "styles/qmodernwindowsstyle.dll", "tls/qcertonlybackend.dll",
    "tls/qopensslbackend.dll", "tls/qschannelbackend.dll",
}
# Remove only explicitly identified, unused components; reject unexpected ones.
REMOVE = {"qt6virtualkeyboard.dll", "qtvirtualkeyboardplugin.dll",
          "qt6pdf.dll", "qpdf.dll", "qt6qml.dll", "qt6qmlmeta.dll",
          "qt6qmlmodels.dll", "qt6qmlworkerscript.dll", "qt6quick.dll"}
NATIVE_SUFFIXES = {".dll", ".pyd", ".exe"}
QT_OTHER = {"opengl32sw.dll", "msvcp140.dll", "msvcp140_1.dll",
            "msvcp140_2.dll", "vcruntime140.dll", "vcruntime140_1.dll"}


# Exact app-local files from the inspected main artifact. New runtime names
# require explicit review before an experimental build can proceed.
EXTERNAL_MSVC_PATHS = {
    "_internal/pyside6/msvcp140.dll",
    "_internal/pyside6/msvcp140_1.dll",
    "_internal/pyside6/msvcp140_2.dll",
    "_internal/pyside6/vcruntime140.dll",
    "_internal/pyside6/vcruntime140_1.dll",
    "_internal/vcruntime140.dll",
    "_internal/vcruntime140_1.dll",
    "_internal/api-ms-win-core-console-l1-1-0.dll",
    "_internal/api-ms-win-core-datetime-l1-1-0.dll",
    "_internal/api-ms-win-core-debug-l1-1-0.dll",
    "_internal/api-ms-win-core-errorhandling-l1-1-0.dll",
    "_internal/api-ms-win-core-fibers-l1-1-0.dll",
    "_internal/api-ms-win-core-fibers-l1-1-1.dll",
    "_internal/api-ms-win-core-file-l1-1-0.dll",
    "_internal/api-ms-win-core-file-l1-2-0.dll",
    "_internal/api-ms-win-core-file-l2-1-0.dll",
    "_internal/api-ms-win-core-handle-l1-1-0.dll",
    "_internal/api-ms-win-core-heap-l1-1-0.dll",
    "_internal/api-ms-win-core-interlocked-l1-1-0.dll",
    "_internal/api-ms-win-core-kernel32-legacy-l1-1-1.dll",
    "_internal/api-ms-win-core-libraryloader-l1-1-0.dll",
    "_internal/api-ms-win-core-localization-l1-2-0.dll",
    "_internal/api-ms-win-core-memory-l1-1-0.dll",
    "_internal/api-ms-win-core-namedpipe-l1-1-0.dll",
    "_internal/api-ms-win-core-processenvironment-l1-1-0.dll",
    "_internal/api-ms-win-core-processthreads-l1-1-0.dll",
    "_internal/api-ms-win-core-processthreads-l1-1-1.dll",
    "_internal/api-ms-win-core-profile-l1-1-0.dll",
    "_internal/api-ms-win-core-rtlsupport-l1-1-0.dll",
    "_internal/api-ms-win-core-string-l1-1-0.dll",
    "_internal/api-ms-win-core-synch-l1-1-0.dll",
    "_internal/api-ms-win-core-synch-l1-2-0.dll",
    "_internal/api-ms-win-core-sysinfo-l1-1-0.dll",
    "_internal/api-ms-win-core-sysinfo-l1-2-0.dll",
    "_internal/api-ms-win-core-timezone-l1-1-0.dll",
    "_internal/api-ms-win-core-util-l1-1-0.dll",
    "_internal/api-ms-win-crt-conio-l1-1-0.dll",
    "_internal/api-ms-win-crt-convert-l1-1-0.dll",
    "_internal/api-ms-win-crt-environment-l1-1-0.dll",
    "_internal/api-ms-win-crt-filesystem-l1-1-0.dll",
    "_internal/api-ms-win-crt-heap-l1-1-0.dll",
    "_internal/api-ms-win-crt-locale-l1-1-0.dll",
    "_internal/api-ms-win-crt-math-l1-1-0.dll",
    "_internal/api-ms-win-crt-private-l1-1-0.dll",
    "_internal/api-ms-win-crt-process-l1-1-0.dll",
    "_internal/api-ms-win-crt-runtime-l1-1-0.dll",
    "_internal/api-ms-win-crt-stdio-l1-1-0.dll",
    "_internal/api-ms-win-crt-string-l1-1-0.dll",
    "_internal/api-ms-win-crt-time-l1-1-0.dll",
    "_internal/api-ms-win-crt-utility-l1-1-0.dll",
    "_internal/shiboken6/msvcp140.dll",
    "_internal/shiboken6/vcruntime140.dll",
    "_internal/shiboken6/vcruntime140_1.dll",
    "_internal/ucrtbase.dll",
}
NUMPY_PRIVATE_MSVC = "_internal/numpy.libs/msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll"


def imports(path):
    import pefile
    pe = pefile.PE(str(path), fast_load=True)
    try:
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        return {entry.dll.decode("ascii").lower()
                for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT")
                for entry in getattr(pe, attr, [])}
    finally:
        pe.close()


def unused_video_plugin(path, bundle):
    # GameWallpaper only uses cv2.inpaint; this separately loaded video backend
    # is not needed. Keep the main OpenCV extension and its image codecs.
    return (path.parent.relative_to(bundle).as_posix().lower() == "_internal/cv2"
            and bool(re.fullmatch(r"opencv_videoio_ffmpeg\d+_64\.dll", path.name.lower())))


def prune_qt(bundle, dependency_reader=imports):
    native = [p for p in bundle.rglob("*") if p.is_file()
              and p.suffix.lower() in NATIVE_SUFFIXES]
    # Pillow ImageMath is not used by GameWallpaper. Fail closed if its
    # native extension reappears in a frozen bundle (CVE-2026-137940).
    imagingmath = [p.relative_to(bundle).as_posix() for p in native
                   if p.name.lower().split(".")[0] == "_imagingmath"]
    if imagingmath:
        raise RuntimeError(f"Unused vulnerable Pillow ImageMath extension bundled: {imagingmath}")
    remove = {p for p in native if p.name.lower() in REMOVE or unused_video_plugin(p, bundle)}
    for path in native:
        if path in remove:
            continue
        rel = path.relative_to(bundle).as_posix().lower()
        name = path.name.lower()
        if "/pyside6/" in "/" + rel:
            local = rel.split("pyside6/", 1)[1]
            if local.startswith("plugins/"):
                if local.removeprefix("plugins/") not in QT_PLUGINS:
                    raise RuntimeError(f"Unreviewed Qt plugin: {rel}")
            elif local not in QT_LIBS | QT_OTHER:
                raise RuntimeError(f"Unreviewed PySide6 binary: {rel}")
        elif name.startswith("qt6") and name not in QT_LIBS:
            raise RuntimeError(f"Unreviewed Qt library: {rel}")
        if remove and dependency_reader(path) & {p.name.lower() for p in remove}:
            raise RuntimeError(f"Cannot prune a dependency of {rel}")
    for path in sorted(remove):
        print(f"Removing unused native component: {path.relative_to(bundle)}")
        path.unlink()
    files = {p.name.lower() for p in native if p not in remove}
    required = {"qt6core.dll", "qt6gui.dll", "qt6widgets.dll", "qt6network.dll",
                "qtcore.pyd", "qtgui.pyd", "qtwidgets.pyd", "qtnetwork.pyd", "qwindows.dll"}
    if not required <= files:
        raise RuntimeError(f"Missing Qt runtime files: {sorted(required - files)}")
    return [p.relative_to(bundle).as_posix() for p in native if p not in remove]


# Windows Qt can use its Schannel plugin instead of a runner-provided OpenSSL.
QT_OPENSSL_REMOVE = {
    "_internal/pyside6/plugins/tls/qopensslbackend.dll",
    "_internal/libcrypto-3-x64.dll",
    "_internal/libssl-3-x64.dll",
}
QT_NATIVE_TLS_REQUIRED = {
    "_internal/pyside6/plugins/tls/qschannelbackend.dll",
    "_internal/libcrypto-3.dll",
    "_internal/libssl-3.dll",
}


def prune_qt_openssl(bundle, native, dependency_reader=imports):
    """Keep Python's OpenSSL; remove Qt's optional backend and runner DLLs."""
    paths = {rel.lower(): rel for rel in native}
    if not QT_NATIVE_TLS_REQUIRED <= paths.keys():
        raise RuntimeError("Schannel plugin or CPython OpenSSL missing")
    remove = sorted(rel for rel in native if rel.lower() in QT_OPENSSL_REMOVE)
    keep = sorted(rel for rel in native if rel not in remove)
    names = {Path(rel).name.lower() for rel in QT_OPENSSL_REMOVE}
    for rel in keep:
        if Path(rel).name.lower() in names:
            raise RuntimeError(f"Unreviewed OpenSSL backend location: {rel}")
        if dependency_reader(bundle / rel) & names:
            raise RuntimeError(f"Cannot prune a dependency of {rel}")
    removed = []
    for rel in remove:
        path = bundle / rel
        with path.open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        removed.append({"path": rel, "sha256": sha})
    for rel in remove:
        print(f"Removing optional Qt OpenSSL component: {rel}")
        (bundle / rel).unlink()
    return keep, {"schema_version": 1, "qt_backend": "schannel",
                  "removed": removed, "retained": sorted(paths[p] for p in QT_NATIVE_TLS_REQUIRED),
                  "note": "CPython OpenSSL is retained; Qt uses Windows TLS."}


def prune_external_msvc_runtime(bundle, native, dependency_reader=imports):
    """Opt-in experiment: keep the renamed NumPy runtime and report its imports."""
    remove = sorted(rel for rel in native if rel.lower() in EXTERNAL_MSVC_PATHS)
    keep = sorted(rel for rel in native if rel not in remove)
    retained = [rel for rel in keep if native_family(rel) == "Microsoft runtime"]
    unknown = [rel for rel in retained if rel.lower() != NUMPY_PRIVATE_MSVC]
    if unknown:
        raise RuntimeError(f"Unreviewed app-local Microsoft runtime: {unknown}")
    if not remove:
        raise RuntimeError("No reviewed Microsoft runtime files found to externalize")
    names = {Path(rel).name.lower() for rel in remove}
    private_names = {Path(rel).name.lower() for rel in retained}
    external_imports = {}
    retained_imports = {}
    # Do this before deleting any file; includes normal and delay imports.
    for rel in keep:
        dependencies = dependency_reader(bundle / rel)
        for name in sorted(dependencies & names):
            external_imports.setdefault(name, []).append(rel)
        for name in sorted(dependencies & private_names):
            retained_imports.setdefault(name, []).append(rel)
    report = {
        "schema_version": 1,
        "mode": "experimental external Microsoft runtime",
        "removed": remove,
        "retained_microsoft_runtime": retained,
        "external_imports": external_imports,
        "retained_imports": retained_imports,
        "prerequisite": "Windows 10/11 x64 with current compatible Microsoft Visual C++ v14 x64 Redistributable",
        "redistributable_url": "https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist",
        "note": "The private NumPy runtime is retained; not a redistribution approval.",
    }
    for rel in remove:
        print(f"Externalizing Microsoft runtime: {rel}")
        (bundle / rel).unlink()
    return keep, report


def runtime_names(distributions, requirements):
    pending = [Requirement(line) for line in requirements
               if line.strip() and not line.lstrip().startswith("#")]
    found = set()
    while pending:
        req = pending.pop()
        if req.marker and not req.marker.evaluate({"extra": ""}):
            continue
        name = canonicalize_name(req.name)
        if name in found:
            continue
        found.add(name)
        if name not in distributions:
            raise RuntimeError(f"Missing dependency: {name}")
        pending.extend(Requirement(r) for r in distributions[name].requires or [])
    return found


def is_notice(path):
    # A Python package can itself have a "licenses" subpackage; do not copy code,
    # bytecode or binaries simply because that directory appears in its path.
    if path.suffix.lower() in {".xml", ".py", ".pyi", ".pyc", ".pyo", ".pyd",
                               ".dll", ".exe", ".so", ".dylib", ".c", ".cpp", ".h"}:
        return False
    return any(part.lower() == "licenses" for part in path.parts) or bool(
        re.search(r"(^|[_.-])(licen[cs]e|copying|notice|copyright|authors)([_.-]|$)",
                  path.name, re.I))


def copy_notices(dist, target):
    count = 0
    for entry in dist.files or []:
        if not is_notice(entry) or ".." in entry.parts or entry.is_absolute():
            continue
        source = Path(dist.locate_file(entry))
        if not source.is_file():
            continue
        dest = target / entry
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        count += 1
    return count


def native_family(relative):
    """Classify by bundle layout, independently of exact hash provenance."""
    parts = relative.lower().split("/")
    name = parts[-1]
    if name.startswith(("msvcp140", "vcruntime140", "api-ms-win-", "ucrtbase")):
        return "Microsoft runtime"
    if name.startswith(("libcrypto-", "libssl-")):
        return "OpenSSL"
    if name == "opengl32sw.dll":
        return "Mesa software renderer"
    if name.startswith("libffi"):
        return "libffi"
    if name.startswith("libscipy_openblas"):
        return "OpenBLAS"
    for folder, family in (("pyside6", "Qt/PySide6"), ("shiboken6", "Shiboken6"),
                           ("pil", "Pillow"), ("cv2", "OpenCV"),
                           ("numpy", "NumPy"), ("numpy.libs", "NumPy"),
                           ("psutil", "psutil")):
        if folder in parts[:-1]:
            return family
    if relative == "GameWallpaper.exe":
        return "GameWallpaper/PyInstaller (bootloader)"
    if len(parts) == 2 and parts[0] == "_internal" and (
            re.fullmatch(r"python\d+\.dll", name) or name.endswith(".pyd")):
        return "Possible CPython extension (verify)"
    return "Unclassified"


def wheel_hash_index(distributions):
    """Use installed wheel RECORD hashes; only exact byte matches count."""
    index = {}
    for name, dist in distributions.items():
        for entry in dist.files or []:
            digest = entry.hash
            if (entry.suffix.lower() not in NATIVE_SUFFIXES or not digest
                    or digest.mode != "sha256"):
                continue
            key = digest.value.rstrip("=")
            index.setdefault(key, []).append(f"{name}=={dist.version}: {entry.as_posix()}")
    return index


def installed_python_hash_index(base):
    """Match unmodified interpreter-installation files without exposing its path."""
    index = {}
    for folder in (base, base / "DLLs"):
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            if not path.is_file() or path.suffix.lower() not in NATIVE_SUFFIXES:
                continue
            with path.open("rb") as stream:
                raw = hashlib.file_digest(stream, "sha256").digest()
            key = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
            index.setdefault(key, []).append(path.relative_to(base).as_posix())
    return index


def pe_file_version(path):
    """PE version resources are useful evidence, not a vulnerability verdict."""
    import pefile
    pe = None
    try:
        pe = pefile.PE(str(path), fast_load=True)
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        info = getattr(pe, "VS_FIXEDFILEINFO", [])
        if info:
            version = info[0]
            return ".".join(str(n) for n in (version.FileVersionMS >> 16,
                version.FileVersionMS & 0xFFFF, version.FileVersionLS >> 16,
                version.FileVersionLS & 0xFFFF))
        return None
    except pefile.PEFormatError:
        return None
    finally:
        if pe is not None:
            pe.close()


def native_inventory(bundle, native, hash_index, python_index=None, version_reader=None):
    entries = []
    python_index = python_index or {}
    for relative in sorted(native):
        path = bundle / relative
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").digest()
        key = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
        entries.append({
            "path": relative,
            "bytes": path.stat().st_size,
            "sha256": digest.hex(),
            "component_hint": native_family(relative),
            "exact_wheel_record_matches": sorted(set(hash_index.get(key, []))),
            "exact_python_installation_matches": sorted(set(python_index.get(key, []))),
            "pe_file_version": version_reader(path) if version_reader else None,
            "license_and_source_review": "pending",
        })
    return {
        "schema_version": 2,
        "scope": "Native files in the frozen Windows bundle after pruning",
        "notes": [
            "Component hints are inferred from filenames and layout, not legal determinations.",
            "Matching SHA-256 identifies identical wheel files, not licenses of embedded code.",
            "No match may indicate a system runtime or a binary modified by packaging.",
            "PE version resources and Python file matches are evidence; they do not prove security status.",
            "All entries require explicit license, redistribution and source review.",
        ],
        "files": entries,
    }


def frozen_source_evidence(bundle, native, toc, roots):
    """Trace selected binaries to PyInstaller's recorded input, not a license verdict."""
    targets = {rel: [] for rel in native
               if native_family(rel) in {"OpenSSL", "Mesa software renderer"}}
    if not toc.is_file():
        return {"status": "analysis table missing", "files": targets}

    def sha(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    def visit(value):
        if not isinstance(value, (tuple, list)):
            return
        if (len(value) == 3 and all(isinstance(item, str) for item in value)
                and value[2] in {"BINARY", "EXTENSION"}):
            dest, filename, _ = value
            rel = "_internal/" + dest.replace("\\", "/")
            if rel not in targets:
                return
            source = Path(filename)
            location = {"root": "unclassified", "relative_path": source.name}
            for label, root in roots:
                if root is None:
                    continue
                try:
                    location = {"root": label, "relative_path": source.relative_to(root).as_posix()}
                    break
                except ValueError:
                    continue
            entry = {"input": location, "available": source.is_file()}
            if entry["available"]:
                entry["input_sha256"] = sha(source)
                entry["exact_frozen_match"] = entry["input_sha256"] == sha(bundle / rel)
            if entry not in targets[rel]:
                targets[rel].append(entry)
        else:
            for item in value:
                visit(item)

    visit(ast.literal_eval(toc.read_text(encoding="utf-8")))
    return {"status": "analysis table inspected", "files": targets,
            "note": "Recorded build input and optional byte match are not proof of corresponding source."}


def inventory(bundle, native):
    distributions = {canonicalize_name(d.metadata["Name"]): d
                     for d in md.distributions() if d.metadata["Name"]}
    runtime = runtime_names(distributions, (ROOT / "requirements.txt").read_text().splitlines())
    licenses = bundle / "licenses"
    licenses.mkdir(exist_ok=True)
    for name in ("GPL-3.0.txt", "LGPL-3.0.txt"):
        shutil.copyfile(ROOT / "licenses" / name, licenses / name)
    shutil.copytree(ROOT / "licenses" / "native", licenses / "native", dirs_exist_ok=True)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "RELEASE_COMPLIANCE.md", "SECURITY.md"):
        shutil.copyfile(ROOT / name, bundle / name)
    (bundle / "docs").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "docs" / "NATIVE_LICENSE_REVIEW.md",
                    bundle / "docs" / "NATIVE_LICENSE_REVIEW.md")
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        raise RuntimeError("CPython LICENSE.txt not found")
    shutil.copyfile(python_license, licenses / "CPython-LICENSE.txt")
    lines = ["# Installed dependency inventory", "",
             "Runtime means the resolved requirements.txt closure, not proof every module is frozen.",
             "Build-only packages may contribute bootloader/runtime helper code (e.g. PyInstaller).",
             "License metadata is not a legal determination. See THIRD_PARTY_NOTICES.md.", "",
             "| Package | Version | Role | Declared license | Copied notice files |",
             "| --- | --- | --- | --- | --- |"]
    for name, dist in sorted(distributions.items()):
        role = "Runtime" if name in runtime else "Build/environment"
        license_text = (dist.metadata.get("License-Expression") or
                        dist.metadata.get("License") or "; ".join(
                            c for c in dist.metadata.get_all("Classifier", [])
                            if c.startswith("License ::")) or "Not declared")
        license_text = " ".join(license_text.split()).replace("|", r"\|")
        count = copy_notices(dist, licenses / f"{name}-{dist.version}")
        lines.append(f"| {name} | {dist.version} | {role} | {license_text[:500]} | {count} |")
    (bundle / "THIRD_PARTY_LICENSES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (bundle / "BUNDLED_NATIVE_FILES.txt").write_text("\n".join(sorted(native)) + "\n", encoding="utf-8")
    (bundle / "NATIVE_LICENSE_INVENTORY.json").write_text(
        json.dumps(native_inventory(bundle, native, wheel_hash_index(distributions),
                                    installed_python_hash_index(Path(sys.base_prefix)),
                                    pe_file_version),
                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    roots = [("interpreter", Path(sys.base_prefix)), ("project", ROOT)]
    roots.extend((name, Path(os.environ[name])) for name in
                 ("ProgramFiles", "ProgramFiles(x86)", "SystemRoot") if os.environ.get(name))
    (bundle / "NATIVE_BUILD_INPUTS.json").write_text(json.dumps(
        frozen_source_evidence(bundle, native, ROOT / "build" / "GameWallpaper" /
                               "Analysis-00.toc", roots), indent=2) + "\n", encoding="utf-8")
    (bundle / "BUILD_RUNTIME.json").write_text(json.dumps({
        "python_version": sys.version.split()[0],
        "python_ssl_version": ssl.OPENSSL_VERSION,
        "note": "Build interpreter versions; inspect native PE versions for other OpenSSL copies."
    }, indent=2) + "\n", encoding="utf-8")
    qt = distributions["pyside6-essentials"].version
    major_minor = ".".join(qt.split(".")[:2])
    (bundle / "DEPENDENCY_SOURCES.md").write_text(
        f"# Corresponding source references\n\n"
        f"Qt {qt} (complete archive): https://download.qt.io/official_releases/qt/{major_minor}/{qt}/single/\n\n"
        f"Qt {qt} (individual modules): https://download.qt.io/official_releases/qt/{major_minor}/{qt}/submodules/\n\n"
        f"CPython {sys.version.split()[0]}: https://www.python.org/ftp/python/{sys.version.split()[0]}/\n\n"
        f"PySide6/Shiboken6 {qt}: https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{qt}-src/\n\n"
        "The links identify upstream source, not a distributor-controlled source offer. "
        "Before public binary distribution, make corresponding sources and build instructions "
        "available under the distributor's control, review the actual third-party native "
        "components and notices, and verify LGPL replacement/relinking rights.\n",
        encoding="utf-8")
    (bundle / "BUILD_DEPENDENCIES.txt").write_text(
        "".join(f"{name}=={d.version}\n" for name, d in sorted(distributions.items())),
        encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--external-msvc-runtime", action="store_true")
    parser.add_argument("--native-qt-tls", action="store_true")
    args = parser.parse_args()
    native = prune_qt(args.bundle)
    if args.external_msvc_runtime:
        native, report = prune_external_msvc_runtime(args.bundle, native)
        (args.bundle / "EXTERNAL_MSVC_RUNTIME.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
        shutil.copyfile(ROOT / "docs/EXTERNAL_MSVC_RUNTIME_EXPERIMENT.md",
                        args.bundle / "EXTERNAL_MSVC_RUNTIME_EXPERIMENT.md")
    if args.native_qt_tls:
        native, report = prune_qt_openssl(args.bundle, native)
        (args.bundle / "NATIVE_QT_TLS.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
    inventory(args.bundle, native)


if __name__ == "__main__":
    main()
