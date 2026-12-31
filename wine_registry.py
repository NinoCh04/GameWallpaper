"""Bounded read-only Wine registry metadata, without invoking Wine."""
from itertools import islice
from pathlib import PureWindowsPath
import re

MAX_REGISTRY_BYTES = 64 * 1024 * 1024
MAX_ENTRIES = 4096
SECTION = re.compile(r'^\[([^\]]+)\]')
VALUE = re.compile(r'^"([^"]+)"="((?:[^"\\]|\\.)*)"$')
UNINSTALL = re.compile(r'^software\\(?:wow6432node\\)?microsoft\\windows\\currentversion\\uninstall\\([^\\]+)$', re.I)
UBISOFT_INSTALL = re.compile(r'^software\\(?:wow6432node\\)?ubisoft\\launcher\\installs\\([0-9]{1,20})$', re.I)
FIELDS = {"displayname", "displayicon", "installlocation", "publisher", "uninstallstring"}


def unescape(value):
    # Wine reg files use escaped slashes, quotes and hexadecimal characters.
    return re.sub(r'\\(x[0-9a-fA-F]{4}|["\\])',
                  lambda m: chr(int(m[1][1:], 16)) if m[1].startswith("x") else m[1], value)


def registry_entries(prefix, context, pattern, fields):
    path = prefix / "system.reg"
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_REGISTRY_BYTES:
            return
        with path.open("rb") as stream:
            key, values, count, size = None, {}, 0, 0
            for line in stream:
                size += len(line)
                if size > MAX_REGISTRY_BYTES or context.is_cancelled():
                    return
                if len(line) > 16384:
                    continue
                line = line.decode("utf-8", errors="replace").strip()
                if line.startswith("["):
                    if key is not None:
                        yield key, values
                        count += 1
                        if count >= MAX_ENTRIES:
                            return
                    match = SECTION.match(line)
                    section = pattern.fullmatch(unescape(match[1])) if match else None
                    key, values = (section[1], {}) if section else (None, {})
                elif key is not None:
                    match = VALUE.fullmatch(line)
                    if match and match[1].casefold() in fields:
                        value = unescape(match[2])
                        if "\x00" not in value:
                            values[match[1].casefold()] = value
            if key is not None:
                yield key, values
    except (OSError, ValueError):
        context.warn("unreadable_wine_registry")


def uninstall_entries(prefix, context):
    yield from registry_entries(prefix, context, UNINSTALL, FIELDS)


def ubisoft_install_entries(prefix, context):
    yield from registry_entries(prefix, context, UBISOFT_INSTALL, {"installdir"})


def windows_path(prefix, raw):
    """Resolve a literal path through a Wine drive, with case-insensitive lookup."""
    if not isinstance(raw, str) or not raw or len(raw) > 4096 or "\x00" in raw:
        return None
    win = PureWindowsPath(raw)
    if not win.is_absolute() or not re.fullmatch(r"[a-zA-Z]:", win.drive) or ".." in win.parts:
        return None
    drive = (prefix / "drive_c" if win.drive.casefold() == "c:" else
             prefix / "dosdevices" / win.drive.casefold())
    try:
        root = drive.resolve(strict=True)
        if not root.is_dir():
            return None
        # The C drive must remain within the selected Wine prefix.
        if win.drive.casefold() == "c:" and not root.is_relative_to(prefix.resolve()):
            return None
        path = root
        for part in win.parts[1:]:
            if ":" in part:
                return None
            candidate = path / part
            if not candidate.exists():
                matches = [p for p in islice(path.iterdir(), 4096) if p.name.casefold() == part.casefold()]
                if len(matches) != 1:
                    return None
                candidate = matches[0]
            path = candidate.resolve(strict=True)
            if not path.is_relative_to(root):
                return None
        return path
    except (OSError, RuntimeError, ValueError):
        return None
