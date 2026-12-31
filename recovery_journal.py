"""Bounded recovery records; no settings changed until a backend verifies ownership."""
import json
import os
from pathlib import Path
import tempfile

from i18n import tr

KINDS = ("gnome", "plasma", "xfce", "awww")
MAX_BYTES = 128 * 1024


def journal_path(state_dir, kind):
    if kind not in KINDS:
        raise ValueError("Unknown recovery backend")
    return Path(state_dir) / f"{kind}-recovery.json"


def journal_present(path):
    return path.exists() or path.is_symlink()


def pending_kinds(state_dir):
    return tuple(kind for kind in KINDS if journal_present(journal_path(state_dir, kind)))


def read_journal(path, kind):
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError()
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError()
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("backend") != kind:
            raise ValueError()
        return data
    except (OSError, ValueError, UnicodeError, RecursionError) as error:
        raise OSError(tr("File di recupero non valido. Nessuno sfondo modificato.")) from error


def write_journal(path, data):
    raw = json.dumps(data, ensure_ascii=True, indent=2).encode("utf-8")
    if len(raw) > MAX_BYTES or path.is_symlink():
        raise OSError(tr("File di recupero non valido. Nessuno sfondo modificato."))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        temp.replace(path)
        # Persist the rename on Linux before allowing a wallpaper write.
        if os.name == "posix":
            fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def recovery_monitor(data):
    import re
    monitor = data.get("monitor")
    if not isinstance(monitor, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", monitor):
        raise OSError(tr("File di recupero non valido. Nessuno sfondo modificato."))
    return monitor


def recover_pending(state_dir, factory):
    """Call only after obtaining the application lock, before monitoring."""
    failed = []
    for kind in pending_kinds(state_dir):
        try:
            data = read_journal(journal_path(state_dir, kind), kind)
            monitor = recovery_monitor(data)
            factory(kind, monitor).recover_interrupted()
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError):
            failed.append(kind)
    return tuple(failed)
