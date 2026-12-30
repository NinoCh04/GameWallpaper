"""Private NumPy source-build experiment; never publishes a binary."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile

VERSION = "2.6.0"
SOURCE_SHA256 = "6fcc9ec1756182441386a98badcdda90f3f4146b80732bbb8dd0f46e2e5ac42f"
OPTIONS = ("--vsenv", "-Dblas=none", "-Dlapack=none", "-Dallow-noblas=true")
RUNTIME = re.compile(r"^(?:msvcp\d|vcruntime\d|concrt\d|vcomp\d|msvcr\d|ucrtbase|api-ms-win-).*\.dll$", re.I)
PRIVATE_RUNTIME = re.compile(r"^(?:msvcp\d+|vcruntime\d+|concrt\d+|vcomp\d+|msvcr\d+)-.+\.dll$", re.I)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_entry(metadata):
    name = f"numpy-{VERSION}.tar.gz"
    files = [f for f in metadata["urls"]
             if f["packagetype"] == "sdist" and f["filename"] == name
             and not f.get("yanked")]
    if len(files) != 1:
        raise RuntimeError("Expected one non-yanked NumPy source archive")
    entry = files[0]
    url = urllib.parse.urlsplit(entry["url"])
    expected = entry["digests"]["sha256"]
    if (url.scheme != "https" or url.netloc != "files.pythonhosted.org"
            or expected != SOURCE_SHA256):
        raise RuntimeError("Unexpected NumPy source URL or digest")
    return entry


def check_wheel(path):
    with zipfile.ZipFile(path) as wheel:
        names = [PurePosixPath(n).name for n in wheel.namelist()]
    unwanted = [n for n in names if RUNTIME.match(n) or "openblas" in n.lower() and n.lower().endswith(".dll")]
    if unwanted:
        raise RuntimeError(f"Unexpected bundled runtimes in local NumPy wheel: {unwanted}")
    if not any(n.startswith("_multiarray_umath.") and n.endswith(".pyd") for n in names):
        raise RuntimeError("Missing compiled NumPy core")


def run(*arguments, **kwargs):
    subprocess.run([sys.executable, *arguments], check=True, **kwargs)


def build(output):
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise RuntimeError("This experiment expects 64-bit Windows")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    endpoint = f"https://pypi.org/pypi/numpy/{VERSION}/json"
    with urllib.request.urlopen(endpoint, timeout=60) as response:
        entry = source_entry(json.load(response))
    source = output / entry["filename"]
    with urllib.request.urlopen(entry["url"], timeout=180) as response, source.open("xb") as dest:
        shutil.copyfileobj(response, dest)
    if source.stat().st_size != entry["size"] or digest(source) != entry["digests"]["sha256"]:
        raise RuntimeError("NumPy upstream source integrity mismatch")
    env = dict(os.environ, CC="cl", CXX="cl")
    args = [f"--config-settings=setup-args={option}" for option in OPTIONS]
    run("-m", "pip", "wheel", "--no-deps", "--no-cache-dir",
        "--wheel-dir", str(output), *args, str(source), env=env)
    wheels = list(output.glob("numpy-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError("Expected exactly one locally built NumPy wheel")
    wheel = wheels[0]
    check_wheel(wheel)
    record = {
        "version": VERSION, "source_url": entry["url"],
        "source_filename": source.name, "source_sha256": digest(source),
        "wheel_filename": wheel.name, "wheel_sha256": digest(wheel),
        "compiler_environment": {"CC": "cl", "CXX": "cl"},
        "meson_options": list(OPTIONS), "python": sys.version,
        "status": "private build candidate; not redistribution approval",
    }
    (output / "NUMPY_SOURCE_BUILD.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    install_and_test(wheel)


def install_and_test(wheel):
    run("-m", "pip", "install", "--no-deps", "--force-reinstall", str(wheel))
    run("-c", "import numpy as n; assert n.__version__ == '2.6.0'; "
        "assert n.allclose(n.fft.fft([1.,0.]),[1.,1.]); "
        "assert n.allclose(n.eye(2) @ n.eye(2), n.eye(2)); n.show_config()")

def restore(output):
    record = json.loads((output / "NUMPY_SOURCE_BUILD.json").read_text(encoding="utf-8"))
    source_name = f"numpy-{VERSION}.tar.gz"
    wheels = list(output.glob(f"numpy-{VERSION}-*.whl"))
    if (len(wheels) != 1 or record["version"] != VERSION
            or record["source_filename"] != source_name
            or record["source_sha256"] != SOURCE_SHA256
            or digest(output / source_name) != SOURCE_SHA256
            or record["wheel_filename"] != wheels[0].name
            or record["wheel_sha256"] != digest(wheels[0])
            or record["meson_options"] != list(OPTIONS)
            or record["compiler_environment"] != {"CC": "cl", "CXX": "cl"}
            or record["python"] != sys.version):
        raise RuntimeError("Cached NumPy candidate integrity/configuration mismatch")
    check_wheel(wheels[0])
    install_and_test(wheels[0])
    print("Verified and reused cached NumPy wheel.")


def verify_bundle(bundle, output):
    from scripts.release_compliance import imports
    record = json.loads((output / "NUMPY_SOURCE_BUILD.json").read_text(encoding="utf-8"))
    wheel = output / record["wheel_filename"]
    if digest(wheel) != record["wheel_sha256"]:
        raise RuntimeError("Local NumPy wheel hash changed")
    for path in bundle.rglob("*"):
        if not path.is_file():
            continue
        if RUNTIME.match(path.name):
            raise RuntimeError(f"Unexpected app-local Microsoft runtime: {path.name}")
        if path.suffix.lower() in {".dll", ".pyd", ".exe"}:
            private = {name for name in imports(path) if PRIVATE_RUNTIME.match(name)}
            if private:
                raise RuntimeError(f"Unexpected private Microsoft runtime imports: {path.name}: {private}")
    report = json.loads((bundle / "EXTERNAL_MSVC_RUNTIME.json").read_text(encoding="utf-8"))
    if report["retained_microsoft_runtime"] or report["retained_imports"]:
        raise RuntimeError("Microsoft runtime was retained in frozen bundle")
    # Prove the two formerly affected extensions are byte-identical to this wheel.
    with zipfile.ZipFile(wheel) as archive:
        for module in ("_multiarray_umath", "_pocketfft_umath"):
            names = [n for n in archive.namelist()
                     if PurePosixPath(n).name.startswith(module + ".") and n.endswith(".pyd")]
            if len(names) != 1:
                raise RuntimeError(f"Expected exactly one wheel extension for {module}")
            bundled = bundle / "_internal" / names[0]
            if not bundled.is_file() or digest(bundled) != hashlib.sha256(archive.read(names[0])).hexdigest():
                raise RuntimeError(f"Frozen module is not from the source-built wheel: {module}")
    shutil.copyfile(output / "NUMPY_SOURCE_BUILD.json", bundle / "NUMPY_SOURCE_BUILD.json")
    print("Source-built NumPy verified in frozen bundle; no app-local Microsoft runtime found.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify-bundle", type=Path)
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    if args.reuse:
        if args.verify_bundle is not None:
            parser.error("--reuse and --verify-bundle are mutually exclusive")
        restore(args.output)
    elif args.verify_bundle is None:
        build(args.output)
    else:
        verify_bundle(args.verify_bundle, args.output)


if __name__ == "__main__":
    main()
