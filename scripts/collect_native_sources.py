"""Collect verified upstream source candidates for the exact reviewed native versions."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from urllib.request import urlopen

from scripts.collect_qt_sources import copy_source_notices

# Sources and independently recorded release hashes. LLVM's hash is from the
# historical FreeBSD port distinfo; the official release index confirms size.
ARCHIVES = (
    ("Python-3.14.11.tar.xz", "https://www.python.org/ftp/python/3.14.11/Python-3.14.11.tar.xz",
     "700b6544c39dab58dcde2d9358e77a3408995aa1bf9fa6eb51105432fe4e6335"),
    ("llvm-3.6.2.src.tar.xz", "https://releases.llvm.org/3.6.2/llvm-3.6.2.src.tar.xz",
     "f60dc158bfda6822de167e87275848969f0558b3134892ff54fced87e4667b94"),
    ("openssl-3.5.9.tar.gz", "https://github.com/openssl/openssl/releases/download/openssl-3.5.9/openssl-3.5.9.tar.gz",
     "603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a"),
    ("openssl-3.5.10.tar.gz", "https://github.com/openssl/openssl/releases/download/openssl-3.5.10/openssl-3.5.10.tar.gz",
     "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"),
)
PYPI = {
    "pillow": ("13.0.0", "pillow-13.0.0.tar.gz",
               "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510"),
    "opencv-python-headless": ("4.14.0.94", "opencv_python_headless-4.14.0.94.tar.gz",
                               "4afa2ea1214453648be88259f035712454faa9039b686de7753569ba8eec1577"),
}
MAX_BYTES = 200 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pypi_entry(project, metadata):
    version, filename, expected = PYPI[project]
    entries = [item for item in metadata["urls"]
               if item["filename"] == filename and item["packagetype"] == "sdist"
               and not item.get("yanked")]
    if len(entries) != 1:
        raise ValueError(f"Expected one non-yanked source archive for {project}")
    item = entries[0]
    url = urlsplit(item["url"])
    if (url.scheme != "https" or url.netloc != "files.pythonhosted.org"
            or item["digests"]["sha256"] != expected
            or not 0 < item["size"] <= MAX_BYTES):
        raise ValueError(f"Unexpected source metadata for {project}")
    return item


def download(destination, filename, url, expected, *, size=None, opener=urlopen):
    path = destination / filename
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=destination) as tmp:
            partial = Path(tmp) / filename
            total = 0
            with opener(url, timeout=180) as source, partial.open("xb") as target:
                while chunk := source.read(1024 * 1024):
                    total += len(chunk)
                    if total > (size if size is not None else MAX_BYTES):
                        raise ValueError(f"Archive too large: {filename}")
                    target.write(chunk)
            if (size is not None and total != size) or digest(partial) != expected:
                raise ValueError(f"Archive integrity mismatch: {filename}")
            partial.replace(path)
    if (size is not None and path.stat().st_size != size) or digest(path) != expected:
        raise ValueError(f"Archive integrity mismatch: {filename}")
    return path


def pypi_download(destination, project):
    version, filename, expected = PYPI[project]
    with urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=60) as response:
        entry = pypi_entry(project, json.load(response))
    return download(destination, filename, entry["url"], expected, size=entry["size"]), entry["url"]


def collect(bundle, destination):
    destination.mkdir(parents=True, exist_ok=True)
    native = json.loads((bundle / "NATIVE_LICENSE_INVENTORY.json").read_text(encoding="utf-8"))["files"]
    versions = {f["pe_file_version"] for f in native if f["component_hint"] == "OpenSSL"}
    expected_versions = ({"3.5.10.0"} if (bundle / "NATIVE_QT_TLS.json").is_file()
                         else {"3.5.9.0", "3.5.10.0"})
    if versions != expected_versions:
        raise ValueError(f"Unreviewed OpenSSL versions: {versions}")
    runtime = json.loads((bundle / "BUILD_RUNTIME.json").read_text(encoding="utf-8"))
    if runtime["python_version"] != "3.14.11":
        raise ValueError("Unreviewed CPython version")
    deps = dict(line.split("==", 1) for line in (bundle / "BUILD_DEPENDENCIES.txt").read_text().splitlines() if "==" in line)
    for project, (version, _, _) in PYPI.items():
        if deps.get(project) != version:
            raise ValueError(f"Unreviewed {project} version")
    records, reports = [], []
    def record(path, url):
        records.append({"name": path.name, "url": url, "bytes": path.stat().st_size, "sha256": digest(path)})
        reports.append(copy_source_notices(path, bundle / "licenses" / "upstream-native-notices"))
        print(f"Verified additional upstream source: {path.name}", flush=True)
    for name, url, expected in ARCHIVES:
        if name == "openssl-3.5.9.tar.gz" and "3.5.9.0" not in versions:
            continue
        record(download(destination, name, url, expected), url)
    for project in PYPI:
        path, url = pypi_download(destination, project)
        record(path, url)
    report = {"scope": "Verified upstream source archives, not exact downstream wheel correspondence",
              "archives": records, "notice_reports": reports}
    payload = json.dumps(report, indent=2) + "\n"
    for folder in (bundle, destination):
        (folder / "ADDITIONAL_NATIVE_SOURCES.json").write_text(payload, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    collect(args.bundle, args.destination)


if __name__ == "__main__":
    main()
