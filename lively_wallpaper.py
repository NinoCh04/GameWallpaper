"""Experimental Lively installer integration using its documented CLI.

No global layout changes, no automatic launch or shutdown, and no Lively code
or binaries are bundled. Disk layout is checked before and after each command.
"""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import psutil

from app_logging import LOGGER
from i18n import tr
from scripts.validate_lively import arrangement, data_roots, key, read_json
from windows_wallpaper import (DesktopWallpaperAPI, STATIC_EXTENSIONS, digest,
                               validate_image, wallpaper_engine_running)

MEDIA_EXTENSIONS = STATIC_EXTENSIONS | {".mp4", ".webm", ".gif"}
MAX_MEDIA_BYTES = 512 * 1024 * 1024
WAIT_SECONDS = 20


class LivelyPending(OSError):
    """An asynchronous Lively change has not been confirmed yet."""


def running_installer():
    """Only use a single running Lively executable from the current user."""
    if sys.platform != "win32":
        raise OSError(tr("Lively Wallpaper non disponibile."))
    username = psutil.Process().username().casefold()
    found = []
    for process in psutil.process_iter(["name", "exe", "username", "create_time"]):
        info = process.info
        if key(info.get("name")) != "lively.exe" or key(info.get("username")) != username:
            continue
        raw = info.get("exe")
        if not raw:
            continue
        path = Path(raw)
        if (path.is_absolute() and path.name.casefold() == "lively.exe"
                and "windowsapps" not in [part.casefold() for part in path.parts]
                and path.is_file() and (path.parent / "Lively.dll").is_file()):
            found.append((path.resolve(), process.pid, info.get("create_time")))
    if len(found) != 1:
        raise OSError(tr("Lively Wallpaper non disponibile."))
    return found[0]


def live_monitor_indices():
    """Match Lively's documented screen numbers against current Win32 identities.

    The installer release enumerates the HMONITOR list using EnumDisplayMonitors.
    A saved layout index is accepted only if it agrees with this live list.
    """
    if sys.platform != "win32":
        raise OSError(tr("Lively Wallpaper non disponibile."))
    user = ctypes.WinDLL("user32", use_last_error=True)

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                    ("szDevice", wintypes.WCHAR * 32)]

    class DisplayDevice(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32),
                    ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                    ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]

    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    user.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                          callback_type, wintypes.LPARAM]
    user.EnumDisplayMonitors.restype = wintypes.BOOL
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    user.GetMonitorInfoW.restype = wintypes.BOOL
    user.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                         ctypes.POINTER(DisplayDevice), wintypes.DWORD]
    user.EnumDisplayDevicesW.restype = wintypes.BOOL
    result = []
    failed = []

    @callback_type
    def callback(handle, _dc, _rect, _param):
        try:
            info = MonitorInfo()
            info.cbSize = ctypes.sizeof(info)
            if not user.GetMonitorInfoW(handle, ctypes.byref(info)):
                return False
            matches = []
            for index in range(128):
                device = DisplayDevice()
                device.cb = ctypes.sizeof(device)
                if not user.EnumDisplayDevicesW(info.szDevice, index, ctypes.byref(device), 1):
                    break
                if device.StateFlags & 1 and not device.StateFlags & 8 and device.DeviceID:
                    matches.append(key(device.DeviceID))
            if len(matches) != 1:
                return False
            result.append(matches[0])
            return True
        except Exception as error:
            failed.append(error)
            return False

    if not user.EnumDisplayMonitors(None, None, callback, 0) or failed or len(set(result)) != len(result):
        raise OSError(tr("Identità dei monitor Lively non verificabile."))
    return {identity: index for index, identity in enumerate(result, 1)}


def send_command(executable, project, index):
    # No shell, no omitted monitor, no wildcard/global actions.
    return subprocess.Popen([str(executable), "setwp", "--file", str(project), "--monitor", str(index)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


@dataclass(frozen=True)
class Snapshot:
    process: tuple
    library: Path
    monitors: dict
    indices: dict
    projects: dict


class LivelyWallpaper:
    def __init__(self, monitor, state_dir, local=None, process=running_installer,
                 api_factory=DesktopWallpaperAPI.open, indices=live_monitor_indices,
                 command=send_command, competing=wallpaper_engine_running, clock=time.monotonic):
        self.monitor = key(monitor)
        self.state_dir = Path(state_dir)
        self.local = Path(local or os.environ.get("LOCALAPPDATA", ""))
        self.process, self.api_factory, self.indices = process, api_factory, indices
        self.command, self.competing, self.clock = command, competing, clock
        self.original = self.original_hash = self.baseline = self.owned = None
        self.pending = None
        self.abandoned = False
        self.prepared = {}
        self.recovery = self.state_dir / "lively-recovery.json"
        self.journal_owned = False

    def supports_wallpaper(self, path):
        return Path(path).suffix.casefold() in MEDIA_EXTENSIONS

    def _snapshot(self):
        if self.competing():
            raise OSError(tr("Chiudi Wallpaper Engine prima di usare Lively."))
        process = self.process()
        roots = [(kind, root) for kind, root in data_roots(self.local) if root.is_dir()]
        if len(roots) != 1 or roots[0][0] != "installer":
            raise OSError(tr("Lively Wallpaper non disponibile."))
        root = roots[0][1]
        settings = read_json(root / "Settings.json")
        if not isinstance(settings, dict) or arrangement(settings.get("WallpaperArrangement")) != "per":
            raise OSError(tr("Lively richiede uno sfondo indipendente per monitor."))
        value = settings.get("WallpaperDir")
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise OSError(tr("Libreria Lively non verificabile."))
        library = Path(value).resolve(strict=True)
        if not (library / "wallpapers").is_dir():
            raise OSError(tr("Libreria Lively non verificabile."))
        with self.api_factory() as api:
            monitors = {key(m.id): m for m in api.monitors()}
        indices = self.indices()
        if not indices or set(indices) != set(monitors):
            raise OSError(tr("Identità dei monitor Lively non verificabile."))
        projects = {}
        layout = read_json(root / "WallpaperLayout.json")
        if not isinstance(layout, list):
            raise OSError(tr("Identità dei monitor Lively non verificabile."))
        for entry in layout:
            if not isinstance(entry, dict) or not isinstance(entry.get("LivelyScreen"), dict):
                raise OSError(tr("Identità dei monitor Lively non verificabile."))
            screen = entry["LivelyScreen"]
            identity = key(screen.get("DeviceId"))
            if not identity:
                raise OSError(tr("Identità dei monitor Lively non verificabile."))
            if identity not in monitors:
                continue  # Lively may keep disconnected screens in its saved layout.
            if identity in projects or type(screen.get("Index")) is not int or screen["Index"] != indices[identity]:
                raise OSError(tr("Identità dei monitor Lively non verificabile."))
            value = entry.get("LivelyInfoPath")
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise OSError(tr("Libreria Lively non verificabile."))
            projects[identity] = Path(value).resolve()
        return Snapshot(process, library, monitors, indices, projects)

    def _project_marker(self, snapshot, project):
        if project is None or project.parent != (snapshot.library / "wallpapers").resolve():
            raise OSError(tr("Lo sfondo originale di Lively deve essere salvato nella libreria."))
        marker = project / "LivelyInfo.json"
        if not marker.is_file() or marker.resolve().parent != project:
            raise OSError(tr("Lo sfondo originale di Lively deve essere salvato nella libreria."))
        metadata = read_json(marker)
        if not isinstance(metadata, dict) or not isinstance(metadata.get("FileName"), str) or not metadata["FileName"]:
            raise OSError(tr("Lo sfondo originale di Lively deve essere salvato nella libreria."))
        if metadata.get("Type") not in (3, 10, "url", "videostream"):
            content = Path(metadata["FileName"]) if metadata.get("IsAbsolutePath") else project / metadata["FileName"]
            if not content.is_file():
                raise OSError(tr("Lo sfondo originale di Lively deve essere salvato nella libreria."))
        return marker

    def available_monitors(self):
        snapshot = self._snapshot()
        result = []
        for identity, project in snapshot.projects.items():
            try:
                self._project_marker(snapshot, project)
                result.append(snapshot.monitors[identity])
            except (OSError, ValueError):
                continue
        return result

    def setup_monitors(self):
        # A pending recovery must be resolved manually before a new setup.
        return [] if self.recovery.exists() else self.available_monitors()

    def get_wallpaper(self):
        if self.recovery.exists():
            raise OSError(tr("Ripristina manualmente lo sfondo Lively e controlla il file lively-recovery.json."))
        snapshot = self._snapshot()
        marker = self._project_marker(snapshot, snapshot.projects.get(self.monitor))
        self.original = marker
        self.original_hash = digest(marker)
        self.baseline = snapshot
        self.owned = marker.parent
        self.pending = None
        self.abandoned = False
        return str(marker)

    def _checked_snapshot(self):
        snapshot = self._snapshot()
        before = self.baseline
        if (before is None or snapshot.process != before.process or snapshot.library != before.library
                or snapshot.indices != before.indices or snapshot.monitors != before.monitors):
            raise OSError(tr("La configurazione dei monitor Lively è cambiata."))
        # Never overwrite another monitor's new wallpaper and never send a
        # command after an unverified topology or a Lively restart.
        if {k:v for k,v in snapshot.projects.items() if k != self.monitor} != {
                k:v for k,v in before.projects.items() if k != self.monitor}:
            raise OSError(tr("La configurazione dei monitor Lively è cambiata."))
        return snapshot

    def _prepare(self, snapshot, source):
        source = Path(source).resolve(strict=True)
        if not self.supports_wallpaper(source) or not source.is_file() or source.stat().st_size > MAX_MEDIA_BYTES:
            raise ValueError(tr("Formato sfondo Lively non supportato."))
        suffix = source.suffix.casefold()
        if suffix in STATIC_EXTENSIONS:
            validate_image(source)
        stat = source.stat()
        cache_key = (str(source), stat.st_size, stat.st_mtime_ns)
        cached = self.prepared.get(cache_key)
        if (cached is not None and cached.parent == (snapshot.library / "wallpapers").resolve()
                and cached.is_dir() and cached.resolve() == cached):
            checksum = cached.name.removeprefix("GameWallpaper-").removesuffix(suffix)
        else:
            checksum = digest(source)
        root = (snapshot.library / "wallpapers").resolve()
        name = "GameWallpaper-" + checksum + suffix
        target = root / name
        media_name = "wallpaper" + suffix
        kind = 11 if suffix in STATIC_EXTENSIONS else 8 if suffix == ".gif" else 7
        metadata = {"Title": "GameWallpaper · " + checksum[:12], "Type": kind,
                    "FileName": media_name, "IsAbsolutePath": False, "Thumbnail": "",
                    "Preview": "", "Arguments": "", "Author": "GameWallpaper"}
        if target.exists():
            if (target.resolve().parent != root or target.is_symlink()
                    or read_json(target / "LivelyInfo.json") != metadata
                    or digest(target / media_name) != checksum):
                raise OSError(tr("Libreria Lively non verificabile."))
            self.prepared[cache_key] = target
            return target
        temporary = Path(tempfile.mkdtemp(prefix=".gamewallpaper-", dir=root))
        try:
            shutil.copyfile(source, temporary / media_name)
            if digest(temporary / media_name) != checksum:
                raise OSError(tr("Impossibile recuperare lo sfondo originale"))
            (temporary / "LivelyInfo.json").write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
            temporary.rename(target)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        self.prepared[cache_key] = target
        return target

    def _poll(self, snapshot):
        if self.pending is None:
            return
        target, previous, deadline = self.pending
        current = snapshot.projects.get(self.monitor)
        if current == target:
            self.owned = target
            self.pending = None
            return
        if current not in (previous, None):
            self.pending = None
            self.abandoned = True
            raise OSError(tr("Lo sfondo è stato cambiato esternamente. Chiudi il gioco prima di riprendere il monitoraggio."))
        if self.clock() >= deadline:
            # The asynchronous CLI may have failed or may still be loading.
            # Do not blindly retry or launch a second command.
            raise OSError(tr("Lively non ha confermato il cambio. Controlla lo sfondo manualmente."))
        raise LivelyPending(tr("In attesa della conferma di Lively."))

    def _send(self, snapshot, target):
        previous = snapshot.projects.get(self.monitor)
        if previous != self.owned or self.abandoned:
            self.abandoned = True
            raise OSError(tr("Lo sfondo è stato cambiato esternamente. Chiudi il gioco prima di riprendere il monitoraggio."))
        if target == previous:
            return
        if digest(self.original) != self.original_hash:
            raise OSError(tr("Lo sfondo originale è cambiato durante il salvataggio."))
        index = snapshot.indices.get(self.monitor)
        if type(index) is not int or index < 1:
            raise OSError(tr("Identità dei monitor Lively non verificabile."))
        # Re-read after preparing potentially large media.
        if self._checked_snapshot() != snapshot:
            raise OSError(tr("La configurazione dei monitor Lively è cambiata."))
        if not self.journal_owned:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            with self.recovery.open("x", encoding="utf-8") as file:
                json.dump({"original_project": str(self.original.parent), "monitor": self.monitor}, file, indent=2)
            self.journal_owned = True
        self.pending = (target, previous, self.clock() + WAIT_SECONDS)
        try:
            self.command(snapshot.process[0], target, index)
        except OSError:
            self.pending = None
            raise
        raise LivelyPending(tr("In attesa della conferma di Lively."))

    def set_wallpaper(self, path):
        if self.abandoned:
            raise OSError(tr("Lo sfondo è stato cambiato esternamente. Chiudi il gioco prima di riprendere il monitoraggio."))
        snapshot = self._checked_snapshot()
        self._poll(snapshot)
        target = self._prepare(snapshot, path)
        self._send(snapshot, target)

    def restore_wallpaper(self, marker):
        if self.abandoned:
            self._reset()
            return
        current = self._snapshot()
        # If the user has restored the original manually (including after a
        # restart or timed-out command), there is no need to issue a command.
        if (self.original is not None and current.projects.get(self.monitor) == self.original.parent
                and (self.pending is None or self.pending[0] == self.original.parent
                     or self.clock() >= self.pending[2])):
            self._reset()
            return
        snapshot = self._checked_snapshot()
        self._poll(snapshot)
        if snapshot.projects.get(self.monitor) != self.owned:
            LOGGER.info("Lively restoration skipped: wallpaper changed outside GameWallpaper.")
            self._reset()
            return
        if Path(marker) != self.original:
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        target = self._project_marker(snapshot, self.original.parent).parent
        self._send(snapshot, target)
        self._reset()

    def _reset(self):
        if self.journal_owned:
            self.recovery.unlink(missing_ok=True)
            self.journal_owned = False
        self.original = self.original_hash = self.baseline = self.owned = None
        self.pending = None
        self.abandoned = False
