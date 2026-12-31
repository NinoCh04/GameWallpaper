"""Shared, distribution-independent paths and platform capability decisions."""
import os
import re
import sys
from pathlib import Path


def is_linux(platform=None):
    return (sys.platform if platform is None else platform).startswith("linux")


def xdg_directory(environment, key, fallback):
    raw = environment.get(key)
    if raw:
        path = Path(raw)
        if path.is_absolute():
            return path
    return Path(fallback)


def linux_steam_roots(environment):
    """Existing client roots, including native Steam and Flatpak; no disk crawl."""
    home = environment.get("HOME")
    if not home or not Path(home).is_absolute():
        return ()
    home = Path(home)
    data = xdg_directory(environment, "XDG_DATA_HOME", home / ".local/share")
    candidates = (data / "Steam", home / ".steam/steam", home / ".steam/root",
                  home / ".var/app/com.valvesoftware.Steam/data/Steam",
                  home / ".var/app/com.valvesoftware.Steam/.local/share/Steam")
    found = []
    for path in candidates:
        try:
            if (path / "steamapps").is_dir():
                resolved = path.resolve()
                if resolved not in found:
                    found.append(resolved)
        except (OSError, RuntimeError):
            continue
    return tuple(found)


def executable_path_allowed(path, platform=None, *, existing=False):
    """Never launch anything. Native Linux executables and PE games are accepted."""
    path = Path(path)
    if not path.is_absolute():
        return False
    if not is_linux(platform):
        return path.suffix.casefold() == ".exe" and (not existing or path.is_file())
    if not existing:
        return True  # retain offline registrations
    return path.is_file() and (path.suffix.casefold() == ".exe" or os.access(path, os.X_OK))


def desktop_family(environment=None):
    environment = os.environ if environment is None else environment
    names = {name.casefold() for name in environment.get("XDG_CURRENT_DESKTOP", "").split(":")}
    if names & {"kde", "plasma"}:
        return "plasma"
    if "gnome" in names:
        return "gnome"
    if "xfce" in names:
        return "xfce"
    return "other"


def linux_default_backend(environment=None):
    family = desktop_family(environment)
    return family if family in {"plasma", "gnome", "xfce"} else "swaybg"


def linux_desktop_backends(qt_platform, environment=None):
    environment = os.environ if environment is None else environment
    session = environment.get("XDG_SESSION_TYPE", "").lower()
    wayland = qt_platform.startswith("wayland") and session in ("", "wayland")
    x11 = qt_platform == "xcb" and session in ("", "x11")
    family = desktop_family(environment)
    if family in ("gnome", "plasma") and (wayland or x11):
        return (family,)
    if family == "xfce" and x11:
        # Only the normal X11 screen0 display namespace is supported.
        if re.fullmatch(r":\d+(?:\.0)?", environment.get("DISPLAY", "")):
            return ("xfce",)
        return ()
    if wayland and family == "other":
        return ("swaybg", "awww")
    return ()
