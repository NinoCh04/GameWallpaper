"""Static, per-monitor Windows wallpaper support (IDesktopWallpaper).

No COM object crosses threads; no registry writes or global wallpaper position
changes. The API adapter is injectable so tests never change the real desktop.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

import psutil
from PIL import Image, ImageOps

from app_logging import LOGGER
from i18n import tr

STATIC_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_BYTES = 100 * 1024 * 1024
MAX_PIXELS = 64_000_000


@dataclass(frozen=True)
class Monitor:
    id: str
    x: int
    y: int
    width: int
    height: int


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]


def guid(value):
    return GUID.from_buffer_copy(uuid.UUID(value).bytes_le)


def check_hresult(result, operation):
    # HRESULT is a signed 32-bit value even on 64-bit Windows.
    if ctypes.c_int32(result).value < 0:
        raise OSError(f"{operation}: HRESULT 0x{result & 0xffffffff:08X}")


class DesktopWallpaperAPI:
    """Thin bindings to the documented IDesktopWallpaper vtable in shobjidl.h."""
    CLSID = "C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD"
    IID = "B92B56A9-8B55-4E14-9A89-0199BBB6F93B"

    @classmethod
    @contextmanager
    def open(cls):
        if sys.platform != "win32":
            raise OSError(tr("Il motore nativo è disponibile solo su Windows."))
        # Use WinDLL rather than OleDLL for explicit HRESULT handling.
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        ole.CoInitializeEx.restype = ctypes.c_int32
        ole.CoUninitialize.argtypes = []
        ole.CoUninitialize.restype = None
        ole.CoCreateInstance.argtypes = [
            ctypes.POINTER(GUID), ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p),
        ]
        ole.CoCreateInstance.restype = ctypes.c_int32
        ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole.CoTaskMemFree.restype = None
        result = ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        # A caller such as Qt may already have initialized this thread in MTA.
        # RPC_E_CHANGED_MODE means COM is already initialized, but we do not
        # own an initialization reference in that case.
        owns_init = result in (0, 1)
        if not owns_init and result & 0xffffffff != 0x80010106:
            check_hresult(result, "CoInitializeEx")
        pointer = ctypes.c_void_p()
        api = None
        try:
            check_hresult(ole.CoCreateInstance(
                ctypes.byref(guid(cls.CLSID)), None, 5,  # in-process or local server only
                ctypes.byref(guid(cls.IID)), ctypes.byref(pointer),
            ), "CoCreateInstance")
            if not pointer.value:
                raise OSError("IDesktopWallpaper: null interface")
            api = cls(pointer, ole)
            yield api
        finally:
            try:
                if api is not None:
                    api._call(2, wintypes.ULONG)  # IUnknown::Release
            finally:
                if owns_init:
                    ole.CoUninitialize()

    def __init__(self, pointer, ole):
        self.pointer = pointer
        self.ole = ole

    def _call(self, slot, result_type, *args):
        table = ctypes.cast(self.pointer, ctypes.POINTER(
            ctypes.POINTER(ctypes.c_void_p))).contents
        prototype = ctypes.WINFUNCTYPE(result_type, ctypes.c_void_p,
                                      *(type_ for type_, _ in args))
        return prototype(table[slot])(self.pointer, *(value for _, value in args))

    def _hr(self, slot, name, *args):
        result = self._call(slot, ctypes.c_int32, *args)
        check_hresult(result, name)
        return result

    def _string(self, slot, name, *args):
        result = ctypes.c_void_p()
        try:
            self._hr(slot, name, *args,
                     (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(result)))
            return ctypes.wstring_at(result.value) if result.value else ""
        finally:
            if result.value:
                self.ole.CoTaskMemFree(result)

    def monitors(self):
        count = wintypes.UINT()
        self._hr(6, "GetMonitorDevicePathCount",
                 (ctypes.POINTER(wintypes.UINT), ctypes.byref(count)))
        monitors = []
        for index in range(count.value):
            device = self._string(5, "GetMonitorDevicePathAt", (wintypes.UINT, index))
            if not device:
                continue
            rect = wintypes.RECT()
            result = self._hr(7, "GetMonitorRECT", (wintypes.LPCWSTR, device),
                              (ctypes.POINTER(wintypes.RECT), ctypes.byref(rect)))
            if result == 0 and rect.right > rect.left and rect.bottom > rect.top:
                monitors.append(Monitor(device, rect.left, rect.top,
                                        rect.right - rect.left, rect.bottom - rect.top))
        return monitors

    def get_wallpaper(self, monitor):
        if not monitor:
            raise ValueError("A specific monitor ID is required")
        return self._string(4, "GetWallpaper", (wintypes.LPCWSTR, monitor))

    def set_wallpaper(self, monitor, path):
        if not monitor:
            raise ValueError("A specific monitor ID is required")
        self._hr(3, "SetWallpaper", (wintypes.LPCWSTR, monitor),
                 (wintypes.LPCWSTR, str(path)))

    def _number(self, slot, name):
        value = ctypes.c_int32()
        self._hr(slot, name, (ctypes.POINTER(ctypes.c_int32), ctypes.byref(value)))
        return value.value

    def status(self):
        return self._number(17, "GetStatus")

    def position(self):
        return self._number(11, "GetPosition")


def picture_mode():
    """Conservative, read-only check for Windows 11 Spotlight/non-picture modes.

    BackgroundType is a Windows implementation detail, not a public API.
    If absent on Windows 11, require explicit Picture mode rather than guess.
    """
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers") as key:
            value, _ = winreg.QueryValueEx(key, "BackgroundType")
            return value == 0
    except FileNotFoundError:
        return sys.getwindowsversion().build < 22000


def wallpaper_engine_running(include_ui=True):
    names = {"wallpaper32.exe", "wallpaper64.exe"}
    if include_ui:
        names.add("wallpaperui.exe")
    for process in psutil.process_iter(["name"]):
        try:
            if (process.info.get("name") or "").casefold() in names:
                return True
        except (psutil.Error, OSError):
            continue
    return False


def lively_running():
    for process in psutil.process_iter(["name"]):
        try:
            if (process.info.get("name") or "").casefold() == "lively.exe":
                return True
        except (psutil.Error, OSError):
            continue
    return False


def same_path(a, b):
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_image(path):
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(tr("Immagine troppo grande o non valida."))
        with Image.open(path) as image:
            if (image.format not in {"JPEG", "PNG", "BMP", "WEBP"}
                    or image.width * image.height > MAX_PIXELS
                    or getattr(image, "is_animated", False)):
                raise ValueError(tr("Immagine troppo grande o non valida."))
            image_format = image.format
            image.verify()
        return image_format
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(tr("Immagine troppo grande o non valida.")) from error


class WindowsWallpaper:
    """Manage a single selected monitor, with a copy of the original picture."""

    def __init__(self, monitor, state_dir, api_factory=DesktopWallpaperAPI.open,
                 is_picture=picture_mode, engine_running=wallpaper_engine_running,
                 lively_is_running=lively_running):
        self.monitor = monitor
        self.state_dir = Path(state_dir) / "native-wallpaper"
        self.api_factory = api_factory
        self.is_picture = is_picture
        self.engine_running = engine_running
        self.lively_is_running = lively_is_running
        self.original = None
        self.backup = None
        self.original_digest = None
        self.last_applied = None
        self.last_observed = None
        self.last_applied_digest = self.last_observed_digest = None

    def available_monitors(self):
        with self.api_factory() as api:
            return api.monitors()

    def setup_monitors(self):
        # Read-only readiness. Never copy or replace the current wallpaper.
        if self.engine_running() or self.lively_is_running() or not self.is_picture():
            return []
        with self.api_factory() as api:
            if api.status() & 6 or api.position() == 5:
                return []
            result = []
            for monitor in api.monitors():
                try:
                    original = api.get_wallpaper(monitor.id)
                    if original:
                        validate_image(Path(original))
                        result.append(monitor)
                except (OSError, ValueError):
                    continue
            return result

    def supports_wallpaper(self, path):
        return Path(path).suffix.lower() in STATIC_EXTENSIONS

    def _guard(self, api):
        if not self.monitor or not any(m.id == self.monitor for m in api.monitors()):
            raise OSError(tr("Seleziona un monitor Windows collegato nelle impostazioni."))
        if self.engine_running():
            raise OSError(tr("Chiudi Wallpaper Engine prima di usare il motore nativo."))
        if self.lively_is_running():
            raise OSError(tr("Chiudi Lively prima di usare un altro motore."))
        if not self.is_picture() or api.status() & 6 or api.position() == 5:
            raise OSError(tr("Il motore nativo richiede uno sfondo Windows statico, non una presentazione, Spotlight o un'immagine estesa su più monitor."))

    def get_wallpaper(self):
        with self.api_factory() as api:
            self._guard(api)
            original = api.get_wallpaper(self.monitor)
        if not original or not Path(original).is_file():
            return None
        path = Path(original)
        image_format = validate_image(path)
        # Windows may overwrite its own transcoded wallpaper cache. Keep a
        # private backup before applying anything; preserve the real path
        # when its contents have not changed.
        self.state_dir.mkdir(parents=True, exist_ok=True)
        suffix = {"JPEG": ".jpg", "PNG": ".png", "BMP": ".bmp", "WEBP": ".webp"}[image_format]
        fd, backup = tempfile.mkstemp(prefix="original-", suffix=suffix, dir=self.state_dir)
        os.close(fd)
        backup = Path(backup)
        try:
            shutil.copyfile(path, backup)
            backup_hash = digest(backup)
            if digest(path) != backup_hash:
                raise OSError(tr("Lo sfondo originale è cambiato durante il salvataggio."))
        except BaseException:
            backup.unlink(missing_ok=True)
            raise
        self.original, self.backup, self.original_digest = original, backup, backup_hash
        self.last_applied = self.last_observed = None
        self.last_applied_digest = self.last_observed_digest = None
        return original

    def _compatible_image(self, path):
        image_format = validate_image(path)
        compatible_suffixes = {"JPEG": {".jpg", ".jpeg"}, "PNG": {".png"}, "BMP": {".bmp"}}
        if path.suffix.lower() in compatible_suffixes.get(image_format, ()):
            return path
        # Persistent PNG: Windows may refer to this file after this process exits.
        self.state_dir.mkdir(parents=True, exist_ok=True)
        target = self.state_dir / f"converted-{digest(path)}.png"
        if target.is_file():
            try:
                if validate_image(target) == "PNG":
                    return target
            except ValueError:
                pass
        fd, tmp = tempfile.mkstemp(prefix="convert-", suffix=".tmp", dir=self.state_dir)
        os.close(fd)
        tmp = Path(tmp)
        try:
            with Image.open(path) as image:
                ImageOps.exif_transpose(image).convert("RGB").save(tmp, format="PNG")
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)
        return target

    @staticmethod
    def _current_digest(path):
        try:
            if path and Path(path).stat().st_size <= MAX_BYTES:
                return digest(path)
        except OSError:
            pass
        return None

    def _matches_applied(self, current, current_digest):
        # The Windows wallpaper cache can reuse one pathname for different
        # images. A path match alone is not proof of ownership.
        return current_digest is not None and any(
            same_path(current, path) and current_digest == checksum
            for path, checksum in (
                (self.last_applied, self.last_applied_digest),
                (self.last_observed, self.last_observed_digest),
            )
        )

    def set_wallpaper(self, path):
        path = Path(path).resolve()
        if not self.supports_wallpaper(path):
            raise ValueError(tr("Il motore nativo supporta solo immagini statiche."))
        if self.original is None:
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        target = self._compatible_image(path)
        with self.api_factory() as api:
            self._guard(api)
            current = api.get_wallpaper(self.monitor)
            current_digest = self._current_digest(current)
            if self.last_applied and not self._matches_applied(current, current_digest):
                raise OSError(tr("Lo sfondo è stato cambiato esternamente. Chiudi il gioco prima di riprendere il monitoraggio."))
            if not self.last_applied and (not same_path(current, self.original)
                                          or current_digest != self.original_digest):
                raise OSError(tr("Lo sfondo originale è cambiato durante il salvataggio."))
            # Keep the before-state for a retry if Windows rejects the call.
            self.last_observed, self.last_observed_digest = current, current_digest
            self.last_applied, self.last_applied_digest = str(target), digest(target)
            api.set_wallpaper(self.monitor, target)
            self.last_observed = api.get_wallpaper(self.monitor)
            self.last_observed_digest = self._current_digest(self.last_observed)

    def restore_wallpaper(self, original):
        with self.api_factory() as api:
            self._guard(api)
            current = api.get_wallpaper(self.monitor)
            if not current:
                raise OSError(tr("Impossibile recuperare lo sfondo originale"))
            if not self._matches_applied(current, self._current_digest(current)):
                # Do not replace wallpaper selected externally, including
                # a changed image at the same path. Preserve the private
                # backup if there had been an apply attempt.
                LOGGER.info("Native wallpaper restoration skipped: desktop no longer owned by GameWallpaper.")
                if self.last_applied:
                    self.backup = None
            else:
                path = Path(original)
                try:
                    unchanged = path.is_file() and digest(path) == self.original_digest
                except OSError:
                    unchanged = False
                target = path if unchanged else self.backup
                if target is None or not target.is_file():
                    raise OSError(tr("Impossibile recuperare lo sfondo originale"))
                compatible = self._compatible_image(target)
                api.set_wallpaper(self.monitor, compatible)
                if same_path(compatible, self.backup):
                    # Windows may continue using this backup. Keep it on disk.
                    self.backup = None
        if self.backup:
            self.backup.unlink(missing_ok=True)
        self.original = self.backup = self.original_digest = None
        self.last_applied = self.last_observed = None
        self.last_applied_digest = self.last_observed_digest = None
