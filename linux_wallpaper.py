"""Opt-in per-output integration with an existing awww daemon (JSON CLI).

No distro defaults, no daemon installation/start/stop, no global wallpaper
commands. Unrecognized or unrecoverable daemon state prevents a change.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app_logging import LOGGER
from i18n import tr
from linux_subprocess import host_environment
from recovery_journal import journal_path, journal_present, read_journal, recovery_monitor, write_journal
from wallpaper_images import Monitor, STATIC_EXTENSIONS, MAX_BYTES, digest, validate_image

OUTPUT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


@dataclass(frozen=True)
class Output:
    name: str
    width: int
    height: int
    image: str | None


def parse_outputs(raw):
    """Accept only the documented awww 0.12+ JSON, one daemon namespace."""
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or len(data) != 1:
            raise ValueError()
        namespace, outputs = next(iter(data.items()))
        if not isinstance(outputs, list) or not outputs or len(outputs) > 64:
            raise ValueError()
        parsed = {}
        for value in outputs:
            name, width, height = value["name"], value["width"], value["height"]
            if (not isinstance(name, str) or not OUTPUT_NAME.fullmatch(name) or name in parsed
                    or type(width) is not int or type(height) is not int
                    or not 1 <= width <= 32768 or not 1 <= height <= 32768):
                raise ValueError()
            displaying = value["displaying"]
            if not isinstance(displaying, dict):
                raise ValueError()
            image = displaying.get("image")
            if not isinstance(image, str) or "\x00" in image or not Path(image).is_absolute():
                image = None  # colors/cache-only/unknown state cannot be restored by this adapter
            parsed[name] = Output(name, width, height, image)
        return namespace, parsed
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise OSError(tr("Risposta awww non riconosciuta. Nessuno sfondo modificato.")) from error


def run_cli(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5,
                                check=True, encoding="utf-8", errors="strict", env=host_environment())
        if len(result.stdout) > 256 * 1024:
            raise ValueError()
        return result.stdout
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise OSError(tr("awww non disponibile o comando non riuscito.")) from error


class AwwwWallpaper:
    def __init__(self, monitor, state_dir, *, runner=run_cli, executable=None, screens=None):
        self.monitor = monitor
        self.state_dir = Path(state_dir) / "awww-wallpaper"
        self.recovery = journal_path(state_dir, "awww")
        self.geometry = None
        self.runner = runner
        self.executable = executable or shutil.which("awww")
        self.screens = screens  # maps output name to Qt geometry in physical pixels
        self.namespace = None
        self.original = self.backup = self.original_digest = None
        self.last_applied = self.last_digest = None
        self.previous_applied = self.previous_digest = None

    def _query(self):
        if not self.executable:
            raise OSError(tr("awww non disponibile o comando non riuscito."))
        namespace, outputs = parse_outputs(self.runner([self.executable, "query", "-j"]))
        if self.namespace is not None and namespace != self.namespace:
            raise OSError(tr("Il gestore awww è cambiato durante la sessione."))
        self.namespace = namespace
        return outputs

    def available_monitors(self):
        screens = self.screens() if self.screens else None
        outputs = self._query()
        # If Qt knows the real output geometry, require an exact connector
        # name match; never guess based on ordering or resolution.
        if screens is not None:
            return [screens[name] for name in outputs if name in screens]
        return [Monitor(name, 0, 0, output.width, output.height) for name, output in outputs.items()]

    def setup_monitors(self):
        if journal_present(self.recovery) and self.original is None:
            return []
        outputs = self._query()
        screens = self.screens() if self.screens else None
        result = []
        for name, output in outputs.items():
            if (not output.image or not self.supports_wallpaper(output.image)
                    or not Path(output.image).is_file()):
                continue
            if screens is None:
                result.append(Monitor(name, 0, 0, output.width, output.height))
            elif name in screens:
                result.append(screens[name])
        return result

    def _selected(self):
        if not isinstance(self.monitor, str) or not OUTPUT_NAME.fullmatch(self.monitor):
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))
        output = self._query().get(self.monitor)
        if output is None or (self.screens is not None and self.monitor not in self.screens()):
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))
        return output

    @staticmethod
    def supports_wallpaper(path):
        return Path(path).suffix.casefold() in STATIC_EXTENSIONS

    @staticmethod
    def _checksum(path):
        try:
            path = Path(path) if path else None
            if path and path.is_file() and path.stat().st_size <= MAX_BYTES:
                return digest(path)
        except (OSError, ValueError):
            pass
        return None

    def _matches(self, observed, path, checksum):
        return bool(observed and path and checksum and
                    Path(observed).resolve() == Path(path).resolve() and self._checksum(observed) == checksum)

    def get_wallpaper(self):
        if journal_present(self.recovery):
            raise OSError(tr("È presente un file di recupero del desktop Linux. Ripristina lo sfondo prima di riprendere."))
        output = self._selected()
        self.geometry = (output.width, output.height)
        if not output.image or not self.supports_wallpaper(output.image):
            return None
        path = Path(output.image)
        image_format = validate_image(path)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        suffix = {"JPEG": ".jpg", "PNG": ".png", "BMP": ".bmp", "WEBP": ".webp"}[image_format]
        fd, backup = tempfile.mkstemp(prefix="original-", suffix=suffix, dir=self.state_dir)
        os.close(fd)
        backup = Path(backup)
        try:
            shutil.copyfile(path, backup)
            # The journal must never point to a backup that was only buffered.
            with backup.open("rb") as stream:
                os.fsync(stream.fileno())
            if os.name == "posix":
                fd = os.open(self.state_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            checksum = self._checksum(backup)
            if checksum is None or checksum != self._checksum(path):
                raise OSError(tr("Lo sfondo originale è cambiato durante il salvataggio."))
        except BaseException:
            backup.unlink(missing_ok=True)
            raise
        self.original, self.backup, self.original_digest = str(path), backup, checksum
        self.last_applied = self.last_digest = None
        self.previous_applied = self.previous_digest = None
        return self.original

    def _apply(self, path):
        # _selected already verified the strict connector ID and namespace.
        # Absolute paths and explicit output arguments avoid option/shell injection.
        self.runner([self.executable, "img", "--outputs", self.monitor,
                     "--transition-type", "none", str(Path(path).resolve())])

    def _record(self):
        write_journal(self.recovery, {
            "backend": "awww", "monitor": self.monitor, "namespace": self.namespace,
            "geometry": self.geometry, "original": self.original, "backup": str(self.backup),
            "original_digest": self.original_digest, "last_applied": self.last_applied,
            "last_digest": self.last_digest, "previous_applied": self.previous_applied,
            "previous_digest": self.previous_digest,
        })

    def recover_interrupted(self):
        data = read_journal(self.recovery, "awww")
        def valid_pair(path, checksum, optional=False):
            if optional and path is None and checksum is None:
                return True
            return (isinstance(path, str) and "\x00" not in path and Path(path).is_absolute()
                    and isinstance(checksum, str) and re.fullmatch(r"[a-f0-9]{64}", checksum))
        if (recovery_monitor(data) != self.monitor or not isinstance(data.get("namespace"), str)
                or not valid_pair(data.get("original"), data.get("original_digest"))
                or not valid_pair(data.get("last_applied"), data.get("last_digest"))
                or not valid_pair(data.get("previous_applied"), data.get("previous_digest"), optional=True)
                or not isinstance(data.get("backup"), str)):
            raise OSError(tr("File di recupero non valido. Nessuno sfondo modificato."))
        backup = Path(data["backup"])
        if (not backup.is_absolute() or backup.parent != self.state_dir or backup.is_symlink()
                or not backup.name.startswith("original-") or self._checksum(backup) != data["original_digest"]):
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        self.namespace = data["namespace"]
        output = self._selected()
        if data.get("geometry") != [output.width, output.height]:
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        self.original, self.backup, self.original_digest = data["original"], backup, data["original_digest"]
        self.geometry = (output.width, output.height)
        self.last_applied, self.last_digest = data["last_applied"], data["last_digest"]
        self.previous_applied, self.previous_digest = data.get("previous_applied"), data.get("previous_digest")
        self.restore_wallpaper(self.original)

    def set_wallpaper(self, path):
        path = Path(path).resolve()
        if not self.supports_wallpaper(path):
            raise ValueError(tr("Il motore nativo supporta solo immagini statiche."))
        validate_image(path)
        if self.original is None or not self.backup or not self.backup.is_file():
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        output = self._selected()
        if (output.width, output.height) != self.geometry:
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        current = output.image
        previous, checksum = ((self.last_applied, self.last_digest) if self.last_applied
                              else (self.original, self.original_digest))
        if not (self._matches(current, previous, checksum) or
                self._matches(current, self.previous_applied, self.previous_digest)):
            raise OSError(tr("Lo sfondo è stato cambiato esternamente. Chiudi il gioco prima di riprendere il monitoraggio."))
        # Retain both the original and the attempted target if the CLI times out
        # after submitting the command. Restore only if we still own the output.
        # Remember only the currently verified owned image and the new attempt.
        # A failed second change must not strand the first game's wallpaper.
        if self._matches(current, self.last_applied, self.last_digest):
            self.previous_applied, self.previous_digest = self.last_applied, self.last_digest
        self.last_applied, self.last_digest = str(path), digest(path)
        self._record()
        self._apply(path)
        if not self._matches(self._selected().image, self.last_applied, self.last_digest):
            raise OSError(tr("awww non disponibile o comando non riuscito."))
        self.previous_applied = self.previous_digest = None
        self._record()

    def restore_wallpaper(self, original):
        output = self._selected()
        if (output.width, output.height) != self.geometry or (self.last_applied and output.image is None):
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        current = output.image
        if (self._matches(current, self.last_applied, self.last_digest) or
                self._matches(current, self.previous_applied, self.previous_digest)):
            path = Path(original)
            target = path if self._checksum(path) == self.original_digest else self.backup
            if target is None or self._checksum(target) != self.original_digest:
                raise OSError(tr("Impossibile recuperare lo sfondo originale"))
            self._apply(target)
            if not self._matches(self._selected().image, target, self.original_digest):
                raise OSError(tr("awww non disponibile o comando non riuscito."))
            if target == self.backup:
                self.backup = None  # daemon may continue referring to the backup
        elif self.last_applied and not self._matches(current, self.original, self.original_digest):
            LOGGER.info("awww restoration skipped: output no longer owned by GameWallpaper.")
            self.backup = None  # preserve backup for manual recovery
        # Clearing the journal first is safe after the visual state is verified;
        # a crash here can leave a backup, never a false pending restoration.
        self.recovery.unlink(missing_ok=True)
        if self.backup:
            self.backup.unlink(missing_ok=True)
        self.original = self.backup = self.original_digest = None
        self.last_applied = self.last_digest = None
        self.previous_applied = self.previous_digest = None
