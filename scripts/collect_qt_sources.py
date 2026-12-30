"""Prepare and verify the Qt/PySide upstream source candidate for a private build.

The reviewed manifest is deliberately version-locked. These upstream archives
are not proof of the exact wheel build's configuration or downstream patches.
"""
from __future__ import annotations

import argparse
import hashlib
from http.client import IncompleteRead
import json
from pathlib import Path, PurePosixPath
import posixpath
import shutil
import tarfile
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

QT_VERSION = "6.12.1"
BASE = f"https://download.qt.io/official_releases/qt/6.12/{QT_VERSION}/submodules/"
PYSIDE_BASE = f"https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{QT_VERSION}-src/"
# SHA-256 and byte sizes published in Qt's official archive mirrorlists.
ARCHIVES = (
    (f"qtbase-everywhere-src-{QT_VERSION}.tar.xz", BASE, 51507200,
     "cd837bb9fd631e20439a04eaa0c2f252f19ad92fdf5adf10229d0fbc2fab2d53"),
    (f"qtsvg-everywhere-src-{QT_VERSION}.tar.xz", BASE, 2342960,
     "6a7157a9a0556a129ae6582c7fbe57a0d6c0b83083cfcbd38d5d4a93b30c46e1"),
    (f"qtimageformats-everywhere-src-{QT_VERSION}.tar.xz", BASE, 1847108,
     "20a40732228cf0734c5b2335d4a816c1cab97dcdcc6d13073c0b1065e1c6c608"),
    (f"pyside-setup-everywhere-src-{QT_VERSION}.tar.xz", PYSIDE_BASE, 18260624,
     "0aa1cc6fccad1a3d326c01a793597d2c7cc9c81a9da2c2dd37e5d0bab04f2300"),
    # Upstream Mesa 11.2.2 release-note checksum; the old Qt software
    # renderer includes this version (see RELEASE_COMPLIANCE.md).
    ("mesa-11.2.2.tar.xz", "https://archive.mesa3d.org/older-versions/11.x/11.2.2/",
     7860932, "40e148812388ec7c6d7b6657d5a16e2e8dabba8b97ddfceea5197947647bdfb4"),
)


# The official Mesa archive can be temporarily unreachable from Windows runners.
# The alternative is only a transport source; the same official hash and size
# must match before the archive is accepted.
ARCHIVE_MIRRORS = {
    "mesa-11.2.2.tar.xz": ("https://sources.libreelec.tv/mirror/mesa/",),
}


def verify(path, size, sha256):
    if path.stat().st_size != size:
        raise ValueError(f"Unexpected size: {path.name}")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
            raise ValueError(f"SHA-256 mismatch: {path.name}")


def retryable_download_error(error):
    # Only transient transport / HTTP failures are retried. Integrity errors,
    # permanent HTTP failures and TLS verification errors remain hard failures.
    if isinstance(error, HTTPError):
        return error.code in (408, 429, 500, 502, 503, 504)
    if isinstance(error, URLError):
        return isinstance(error.reason, (TimeoutError, ConnectionError))
    return isinstance(error, (TimeoutError, ConnectionError, IncompleteRead))


def get_archive(destination, name, base, size, sha256, *, opener=urlopen, sleep=time.sleep,
                mirrors=(), provenance=None):
    path = destination / name
    if path.exists():
        verify(path, size, sha256)
        if provenance is not None:
            provenance["retrieval"] = "verified_cache"
        return path
    urls = (base + name, *(mirror + name for mirror in mirrors))
    # Retry a transient network failure at most twice. Each attempt starts
    # afresh and never leaves an unverified archive at its final name.
    for attempt in range(1, 4):
        url = urls[min(attempt - 1, len(urls) - 1)]
        try:
            print(f"Downloading {name} (attempt {attempt}/3): {url}", flush=True)
            with tempfile.TemporaryDirectory(dir=destination) as tmp:
                incomplete = Path(tmp) / name
                with opener(url, timeout=90) as response, incomplete.open("wb") as stream:
                    remaining = size
                    while remaining:
                        chunk = response.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise IncompleteRead(b"", remaining)
                        stream.write(chunk)
                        remaining -= len(chunk)
                    if response.read(1):
                        raise ValueError(f"Archive exceeds expected size: {name}")
                verify(incomplete, size, sha256)
                incomplete.replace(path)
            if provenance is not None:
                provenance.update(retrieval="download", download_url=url)
            return path
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == 3 or not retryable_download_error(error):
                raise
            print(f"Transient download error for {name}; retrying", flush=True)
            sleep(2 ** attempt)


def verify_bundle_version(bundle):
    raw = (bundle / "BUILD_DEPENDENCIES.txt").read_text(encoding="utf-8")
    versions = dict(line.split("==", 1) for line in raw.splitlines() if "==" in line)
    for name in ("pyside6-essentials", "shiboken6"):
        if versions.get(name) != QT_VERSION:
            raise ValueError(f"{name}: expected {QT_VERSION}, got {versions.get(name)}")


# Non-text resources and build/example files are not license notices.
# These exact Mesa headers carry notices cited by Mesa's docs/license.html.
# They are evidence for the software renderer, not additional runtime binaries.
MESA_NOTICE_HEADERS = tuple(PurePosixPath("mesa-11.2.2/include") / path for path in (
    "GL/glext.h", "GL/glxext.h", "c11/threads.h",
    "c11/threads_win32.h", "c11/threads_posix.h"))

NON_NOTICE_SUFFIXES = {".py", ".cpp", ".c", ".h", ".cmake", ".hpp", ".png",
                       ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".qrc", ".pro",
                       ".pyproject", ".qdoc", ".ini", ".ui", ".qml", ".pyc", ".pyo", ".pyd", ".exe", ".dll", ".so", ".dylib"}


def safe_member(member):
    rel = PurePosixPath(member.name)
    if (member.isfile() and rel.parts and not rel.is_absolute()
            and ".." not in rel.parts
            and not any("\\" in part or ":" in part for part in rel.parts)):
        return rel
    return None


def resolve_reference(metadata, name):
    """Qt metadata uses paths relative to its own directory, not its Path field."""
    if not isinstance(name, str) or not name.strip():
        return None
    if "\\" in name or ":" in name or "\x00" in name:
        return None
    relative = PurePosixPath(name)
    if relative.is_absolute():
        return None
    resolved = PurePosixPath(posixpath.normpath(str(metadata.parent / relative)))
    if not resolved.parts or resolved.parts[0] != metadata.parts[0] or ".." in resolved.parts:
        return None
    return resolved


def copy_notice_member(source, member, rel, target):
    out = target.joinpath(*rel.parts)
    if not out.resolve().is_relative_to(target.resolve()):
        raise ValueError(f"Notice target escapes destination: {rel}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with source.extractfile(member) as inp, out.open("wb") as dest:
        shutil.copyfileobj(inp, dest)


def attribution_references(payload, metadata):
    """Return exact notice references and malformed metadata records."""
    refs, problems = [], []
    try:
        # Some official upstream files contain unescaped control characters.
        # Extract the original bytes unchanged; relax parsing for lookup only.
        parsed = json.loads(payload, strict=False)
    except (ValueError, UnicodeError):
        return [], [{"metadata": str(metadata), "reason": "invalid JSON"}]
    records = parsed if isinstance(parsed, list) else [parsed]
    for obj in records:
        if not isinstance(obj, dict):
            problems.append({"metadata": str(metadata), "reason": "invalid attribution entry"})
            continue
        for field in ("LicenseFile", "LicenseFiles", "CopyrightFile", "CopyrightFiles"):
            if field not in obj:
                continue
            values = obj[field]
            if not isinstance(values, list):
                values = [values]
            for value in values:
                resolved = resolve_reference(metadata, value)
                if resolved is None:
                    problems.append({"metadata": str(metadata), "field": field,
                                     "reason": "invalid or out-of-archive reference"})
                else:
                    refs.append((metadata, field, resolved))
    return refs, problems


def copy_source_notices(archive, target, supplemental=()):
    """Copy common notices and all explicit attribution references safely.

    Two forward passes avoid repeatedly decompressing an xz archive for each
    lookup. Links and paths outside the archive root are never extracted.
    """
    refs, problems, copied = [], [], set()
    with tarfile.open(archive, "r:*") as source:
        for member in source:
            rel = safe_member(member)
            if rel is None:
                continue
            name = rel.name.lower()
            if name == "qt_attribution.json":
                with source.extractfile(member) as inp:
                    payload = inp.read()
                found, errors = attribution_references(payload, rel)
                refs.extend(found)
                problems.extend(errors)
                # Reopening current member is safe; no extraction of its links.
                copy_notice_member(source, member, rel, target)
                copied.add(rel)
                continue
            if rel.suffix.lower() in NON_NOTICE_SUFFIXES:
                continue
            if (any(part.lower() == "licenses" for part in rel.parts[:-1])
                    or name.startswith(("license", "licence", "copying", "notice", "copyright"))
                    or name.endswith(("-license.txt", "_license.txt"))):
                copy_notice_member(source, member, rel, target)
                copied.add(rel)
    required = {rel for _, _, rel in refs}
    extra = set(supplemental)
    remaining = (required | extra) - copied
    if remaining:
        with tarfile.open(archive, "r:*") as source:
            for member in source:
                rel = safe_member(member)
                if rel in remaining:
                    # An explicitly referenced source header may carry the
                    # license itself; copy it even if not a plain text notice.
                    copy_notice_member(source, member, rel, target)
                    copied.add(rel)
                    remaining.remove(rel)
    for metadata, field, rel in refs:
        if rel not in copied:
            problems.append({"metadata": str(metadata), "field": field,
                             "path": str(rel), "reason": "regular file not found"})
    for rel in sorted(extra - copied):
        problems.append({"path": str(rel), "reason": "supplemental notice not found"})
    return {"archive": archive.name, "copied_files": len(copied),
            "supplemental_notices": sorted(map(str, extra & copied)),
            "reference_count": len(refs), "unique_references": len(required),
            "resolved_references": len(required & copied),
            "unresolved": problems}


def collect(bundle, destination):
    verify_bundle_version(bundle)
    destination.mkdir(parents=True, exist_ok=True)
    records, notice_reports = [], []
    for name, base, size, sha256 in ARCHIVES:
        record = {"name": name, "url": base + name, "bytes": size, "sha256": sha256}
        path = get_archive(destination, name, base, size, sha256,
                           mirrors=ARCHIVE_MIRRORS.get(name, ()), provenance=record)
        records.append(record)
        print(f"Verified {name}")
        notice_reports.append(copy_source_notices(
            path, bundle / "licenses" / "upstream-source-notices",
            MESA_NOTICE_HEADERS if name == "mesa-11.2.2.tar.xz" else ()))
    notice_report = {"scope": "Upstream attribution file lookup, not legal certification",
                     "archives": notice_reports}
    (bundle / "UPSTREAM_NOTICE_REPORT.json").write_text(
        json.dumps(notice_report, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(bundle / "UPSTREAM_NOTICE_REPORT.json",
                    destination / "UPSTREAM_NOTICE_REPORT.json")
    unresolved = sum(len(item["unresolved"]) for item in notice_reports)
    print(f"Upstream attribution reference issues: {unresolved}")
    (destination / "UPSTREAM_SOURCE_MANIFEST.json").write_text(
        json.dumps({"qt_version": QT_VERSION, "archives": records,
                    "status": "verified upstream archives; exact downstream build correspondence review pending"},
                   indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(destination / "UPSTREAM_SOURCE_MANIFEST.json",
                    bundle / "UPSTREAM_SOURCE_MANIFEST.json")
    if unresolved:
        raise ValueError(f"{unresolved} unresolved upstream attribution references; review UPSTREAM_NOTICE_REPORT.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    collect(args.bundle, args.destination)


if __name__ == "__main__":
    main()
