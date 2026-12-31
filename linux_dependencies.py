"""Read-only dependency guidance; commands are suggestions, never executed."""
import os
from pathlib import Path
import shlex
import shutil

from platform_support import linux_desktop_backends

REQUIRED = {"swaybg": ("swaybg",), "awww": ("awww",), "gnome": ("gsettings",),
            "plasma": ("qdbus6", "qdbus-qt6", "qdbus", "gdbus"), "xfce": ("xfconf-query",)}


def system_release(path=Path("/etc/os-release")):
    """Parse only the ID fields; never source os-release or execute its contents."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(32769)
        if len(raw) > 32768:
            return {}
        result = {}
        for line in raw.decode("utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key in ("ID", "ID_LIKE", "VARIANT_ID"):
                values = shlex.split(value, comments=False, posix=True)
                if len(values) == 1:
                    result[key] = values[0].lower()
        return result
    except (OSError, UnicodeError, ValueError):
        return {}


def missing_commands(kind, which=shutil.which):
    tools = REQUIRED.get(kind, ())
    return tools if tools and not any(which(tool) for tool in tools) else ()


def install_suggestion(kind, qt_platform, *, release=None, environment=None, which=shutil.which):
    """Offer a fixed distro-specific swaybg command only on compatible sessions."""
    if (kind != "swaybg" or kind not in linux_desktop_backends(qt_platform, environment)
            or not missing_commands(kind, which)):
        return None
    release = system_release() if release is None else release
    names = {release.get("ID", ""), *release.get("ID_LIKE", "").split()}
    # rpm-ostree / immutable systems have a different workflow: don't guess.
    if (names & {"silverblue", "kinoite", "bazzite", "ublue", "steamos", "nixos"}
            or release.get("VARIANT_ID") in {"silverblue", "kinoite", "sericea", "sway-atomic"}
            or which("rpm-ostree")):
        return None
    if "arch" in names and which("pacman"):
        return "sudo pacman -S swaybg"
    if names & {"debian", "ubuntu"} and which("apt"):
        return "sudo apt install swaybg"
    if "fedora" in names and which("dnf"):
        return "sudo dnf install swaybg"
    return None


def dependency_report(qt_platform, environment=None, which=shutil.which):
    compatible = linux_desktop_backends(qt_platform, environment)
    return {kind: {"compatible": kind in compatible, "missing_commands": list(missing_commands(kind, which))}
            for kind in REQUIRED}
