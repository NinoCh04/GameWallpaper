"""Inventory an extracted Linux AppImage without executing its binaries.

Requires readelf (binutils). Optionally compare bytes with the build interpreter's
installed wheel files and Debian's registered shared libraries. A byte match
is provenance evidence, not a license or corresponding-source certification.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def command(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL,
                                   env={**os.environ, "LC_ALL": "C"})


def elf(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as stream:
        return stream.read(4) == b"\x7fELF"


def glibc_needs(output):
    # Only consumer requirements, not versions exported by the library.
    needs = output.split("Version needs section", 1)
    if len(needs) == 1:
        return []
    return sorted(set(re.findall(r"Name: GLIBC_(\d+(?:\.\d+)+)\b", needs[1])),
                  key=lambda v: tuple(map(int, v.split("."))))


def inspect(root, compare=False):
    items = sorted(p for p in root.rglob("*") if elf(p))
    hashes = {}
    if compare:
        wanted = {p.name for p in items}
        for dist in importlib.metadata.distributions():
            for record in dist.files or []:
                if record.name not in wanted:
                    continue
                path = Path(dist.locate_file(record))
                if elf(path):
                    hashes.setdefault(digest(path), set()).add(
                        f"wheel:{dist.metadata['Name']}=={dist.version}")
        try:
            for name, path in re.findall(r"^\s*(\S+) \([^\n]*\) => (\S+)$",
                                         command("ldconfig", "-p"), re.M):
                if name not in wanted:
                    continue
                real = Path(path).resolve()
                if not elf(real):
                    continue
                origin = "host:" + name
                for candidate in (path, str(real), str(real).replace("/usr/lib/", "/lib/", 1)):
                    try:
                        package = command("dpkg-query", "-S", candidate).split(": ", 1)[0].strip()
                        version = command("dpkg-query", "-W", "-f=${Version}", package).strip()
                        origin = f"debian:{package}=={version}"
                        break
                    except (OSError, subprocess.CalledProcessError):
                        pass
                hashes.setdefault(digest(real), set()).add(origin)
        except (OSError, subprocess.CalledProcessError):
            pass
        lib = Path(sys.base_prefix) / "lib"
        for path in [*lib.glob("*.so*"), *lib.glob("python*/lib-dynload/*.so*")]:
            if path.name in wanted and elf(path):
                hashes.setdefault(digest(path), set()).add(f"python:{sys.version.split()[0]}")
    names = {p.name for p in root.rglob("*") if (p.is_file() or p.is_symlink())}
    records, versions, external = [], set(), set()
    for path in items:
        ver = glibc_needs(command("readelf", "-W", "--version-info", str(path)))
        needed = sorted(set(re.findall(r"Shared library: \[([^\]]+)\]",
                                      command("readelf", "-W", "-d", str(path)))))
        checksum = digest(path)
        versions.update(ver)
        external.update(set(needed) - names)
        records.append({"path": path.relative_to(root).as_posix(), "sha256": checksum,
                        "glibc_required": ver[-1] if ver else None,
                        "needed": needed, "exact_origin_matches": sorted(hashes.get(checksum, []))})
    return {"elf_count": len(records),
            "glibc_max_required": max(versions, key=lambda v: tuple(map(int, v.split("."))), default=None),
            "external_needed_names": sorted(external), "elf": records}


def version_tuple(version):
    if not re.fullmatch(r"\d+(?:\.\d+)+", version):
        raise argparse.ArgumentTypeError("Expected numeric GLIBC version, e.g. 2.35")
    return tuple(map(int, version.split(".")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("appdir", type=Path)
    parser.add_argument("--compare-build-inputs", action="store_true")
    parser.add_argument("--max-glibc", type=version_tuple,
                        help="Return failure if any ELF requires newer GLIBC")
    args = parser.parse_args()
    if not (args.appdir / "AppRun").is_file():
        parser.error("Provide the extracted AppDir containing AppRun")
    report = inspect(args.appdir, args.compare_build_inputs)
    print(json.dumps(report, indent=2))
    if args.max_glibc is not None:
        maximum = report["glibc_max_required"]
        if not maximum or version_tuple(maximum) > args.max_glibc:
            print("GLIBC compatibility gate failed", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
