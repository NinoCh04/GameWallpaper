"""Preserve upstream wheel SBOMs as evidence, not as the frozen payload inventory."""
import json
from pathlib import Path, PurePosixPath
import re

from scripts.audit_linux_appimage import digest


def safe_relative(value):
    path = PurePosixPath(value)
    return (not path.is_absolute() and ".." not in path.parts
            and "\\" not in value and len(path.parts) > 0)


def is_sbom(entry):
    path = PurePosixPath(entry)
    return (safe_relative(str(entry)) and len(path.parts) == 3
            and path.parts[0].endswith(".dist-info")
            and path.parts[1] == "sboms" and path.suffix == ".json")


def read_sbom(path):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 16 * 1024 * 1024:
        raise ValueError(f"Invalid wheel SBOM: {path.name}")
    data = path.read_bytes()
    obj = json.loads(data)
    if not isinstance(obj, dict) or not (obj.get("bomFormat") == "CycloneDX"
            or (str(obj.get("spdxVersion", "")).startswith("SPDX-2.")
                and obj.get("SPDXID") == "SPDXRef-DOCUMENT")):
        raise ValueError(f"Unsupported wheel SBOM: {path.name}")
    return data


def collect(dist, name, docs):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError("Invalid distribution name")
    records = []
    for entry in sorted(dist.files or [], key=str):
        if not is_sbom(str(entry)):
            continue
        path = Path(dist.locate_file(entry))
        data = read_sbom(path)
        relative = PurePosixPath("wheel-sboms", name, *PurePosixPath(entry).parts)
        destination = docs / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        records.append({"path": relative.as_posix(), "sha256": digest(destination)})
    return records


def verify(docs, inventory):
    """Check declared and actual SBOMs; require known wheel evidence for this profile."""
    declared = {}
    wheels = inventory["wheel_notices"]
    for name in ("pillow", "cryptography", "pyside6-essentials", "shiboken6"):
        if not wheels.get(name, {}).get("sboms"):
            raise ValueError(f"Missing wheel SBOM evidence: {name}")
    for name, metadata in wheels.items():
        for record in metadata.get("sboms", []):
            value = record["path"]
            p = PurePosixPath(value)
            if (not safe_relative(value) or p.parts[:2] != ("wheel-sboms", name)
                    or not is_sbom(PurePosixPath(*p.parts[2:]).as_posix())
                    or value in declared):
                raise ValueError("Invalid wheel SBOM inventory path")
            declared[value] = record["sha256"]
    directory = docs / "wheel-sboms"
    actual = {}
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise ValueError("Unexpected symlink in wheel SBOM evidence")
        if path.is_file():
            read_sbom(path)
            actual[path.relative_to(docs).as_posix()] = digest(path)
    if actual != declared:
        raise ValueError("Wheel SBOM inventory mismatch")
    return len(actual)
