"""Opt-in XDG autostart, only for the current user; no shell or elevated privileges."""
import os
from pathlib import Path
import tempfile

from platform_support import xdg_directory

FILENAME = "gamewallpaper.desktop"
MARKER = "X-GameWallpaper-Managed=true"


def startup_path(environment=None):
    env = os.environ if environment is None else environment
    home = Path(env.get("HOME") or Path.home())
    return xdg_directory(env, "XDG_CONFIG_HOME", home / ".config") / "autostart" / FILENAME


def _quote(value):
    # Desktop Entry Exec has two escaping layers, not shell syntax. Reject
    # ambiguous field codes/newlines instead of generating an unsafe command.
    value = str(value)
    if not value or any(c in value for c in ("\x00", "\n", "\r", "\t", "%")):
        raise ValueError("Unsupported autostart path")
    quoted = '"' + "".join("\\" + c if c in '\\"$' + chr(96) else c for c in value) + '"'
    return quoted.replace("\\", "\\\\")


def startup_command(python_executable, launcher, frozen=False, environment=None):
    env = os.environ if environment is None else environment
    # Preserve the virtualenv interpreter symlink. Resolving it would bypass
    # the virtualenv. APPIMAGE must refer to the persistent AppImage file.
    executable = Path(env.get("APPIMAGE") or python_executable).absolute() if frozen else Path(python_executable).absolute()
    if not executable.is_file() or not os.access(executable, os.X_OK) or "=" in str(executable):
        raise OSError("Autostart executable unavailable")
    args = [executable]
    if not frozen:
        launcher = Path(launcher).absolute()
        if not launcher.is_file():
            raise OSError("Autostart launcher unavailable")
        args.append(launcher)
    return " ".join(_quote(arg) for arg in (*args, "--minimized"))


def _read(path):
    if path.is_symlink():
        raise OSError("Autostart entry is a symlink")
    try:
        if not path.is_file():
            if path.exists():
                raise OSError("Autostart entry is not a regular file")
            return None
        with path.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise OSError("Autostart entry is too large")
        lines = raw.decode("utf-8").splitlines()
        if MARKER not in lines or "[Desktop Entry]" not in lines:
            raise OSError("Autostart entry is not managed by GameWallpaper")
        return lines
    except UnicodeError as error:
        raise OSError("Autostart entry cannot be read") from error


def is_startup_enabled(environment=None):
    lines = _read(startup_path(environment))
    return bool(lines and "Hidden=true" not in lines and "X-GNOME-Autostart-enabled=false" not in lines
                and any(line.startswith("Exec=") and line[5:] for line in lines))


def set_startup_enabled(enabled, python_executable, launcher, frozen=False, environment=None):
    path = startup_path(environment)
    existing = _read(path)
    if not enabled:
        if existing is not None:
            path.unlink()
        return
    command = startup_command(python_executable, launcher, frozen=frozen, environment=environment)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = ("[Desktop Entry]\nType=Application\nName=GameWallpaper\n"
            f"Exec={command}\nTerminal=false\nHidden=false\n{MARKER}\n")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(data)
        # Recheck ownership before replacement, so a foreign entry is not overwritten.
        _read(path)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
