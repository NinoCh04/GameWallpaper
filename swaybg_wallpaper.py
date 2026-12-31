"""Temporary per-output Wayland layer; never modifies the desktop wallpaper."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageOps

from i18n import tr
from linux_wallpaper import OUTPUT_NAME
from wallpaper_images import STATIC_EXTENSIONS, validate_image


class SwaybgWallpaper:
    uses_overlay = True

    def __init__(self, monitor, *, screens, executable=None, popen=subprocess.Popen, wait=time.sleep):
        self.monitor = monitor
        self.screens = screens
        self.executable = executable or shutil.which("swaybg")
        self.popen = popen
        self.wait = wait
        self.process = None
        self.image_dir = None
        self._token = None

    def available_monitors(self):
        if not self.executable:
            raise OSError(tr("swaybg non disponibile."))
        return [m for name, m in self.screens().items() if OUTPUT_NAME.fullmatch(name) and name == m.id]

    def setup_monitors(self):
        return self.available_monitors()

    def _selected(self):
        if (not isinstance(self.monitor, str) or not OUTPUT_NAME.fullmatch(self.monitor)
                or self.monitor not in {m.id for m in self.available_monitors()}):
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))

    @staticmethod
    def supports_wallpaper(path):
        return Path(path).suffix.casefold() in STATIC_EXTENSIONS

    def get_wallpaper(self):
        """Opaque session token: the underlying desktop remains untouched."""
        self._selected()
        if self._token is None:
            self._token = object()
        return self._token

    @staticmethod
    def _stop(process):
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
            except ProcessLookupError:
                process.wait(timeout=2)

    def is_active(self):
        if self.process is None or self.process.poll() is not None:
            return False
        try:
            self._selected()
        except OSError:
            self._stop(self.process)
            self.process = None
            if self.image_dir is not None:
                self.image_dir.cleanup()
                self.image_dir = None
            return False
        return True

    def set_wallpaper(self, path):
        self._selected()
        if self._token is None:
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        path = Path(path).resolve()
        if not self.supports_wallpaper(path):
            raise ValueError(tr("Il motore nativo supporta solo immagini statiche."))
        validate_image(path)
        # PNG is supported even when swaybg lacks optional image codecs.
        # Keep the temporary file for as long as its renderer is alive.
        folder = tempfile.TemporaryDirectory(prefix="gamewallpaper-swaybg-")
        candidate = None
        try:
            image_path = Path(folder.name) / "wallpaper.png"
            with Image.open(path) as image:
                ImageOps.exif_transpose(image).convert("RGB").save(image_path, "PNG")
            # Import no desktop settings; only start our renderer on an exact
            # connector. The child execs swaybg with a parent-death signal.
            command = [sys.executable]
            if getattr(sys, "frozen", False):
                command.append("--swaybg-child")
            else:
                command.append(str(Path(__file__).with_name("swaybg_child.py")))
            command.extend([str(os.getpid()), self.executable, "-o", self.monitor,
                            "-i", str(image_path), "-m", "fill"])
            candidate = self.popen(command, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            # No swaybg readiness API; this detects immediate failures only.
            self.wait(0.35)
            if candidate.poll() is not None:
                raise OSError(tr("Impossibile avviare lo sfondo temporaneo swaybg."))
            self._selected()
            self._stop(self.process)
        except BaseException:
            self._stop(candidate)
            folder.cleanup()
            raise
        if self.image_dir is not None:
            self.image_dir.cleanup()
        self.process = candidate
        self.image_dir = folder

    def restore_wallpaper(self, original):
        if original is not self._token:
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        self._stop(self.process)
        self.process = None
        if self.image_dir is not None:
            self.image_dir.cleanup()
            self.image_dir = None
        self._token = None
