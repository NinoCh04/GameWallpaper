"""Experimental native Linux desktop adapters; read-only discovery, guarded writes.

No system settings or desktop processes are modified until an explicit monitor
selection and game association. Persistent desktop settings have a recovery
record before any write, and external wallpaper changes are not overwritten.
"""
import ast
from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit
from urllib.request import url2pathname

from recovery_journal import journal_path, journal_present, read_journal, recovery_monitor, write_journal
from app_logging import LOGGER
from i18n import tr
from linux_subprocess import host_environment
from wallpaper_images import STATIC_EXTENSIONS, validate_image
from linux_wallpaper import OUTPUT_NAME


def run_command(args):
    try:
        result = subprocess.run(args, check=True, timeout=5, capture_output=True,
                                text=True, encoding="utf-8", errors="strict", env=host_environment())
        if len(result.stdout) > 1024 * 1024:
            raise ValueError()
        return result.stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito.")) from error


def local_path(value):
    """A local absolute path or file URI; never download a remote wallpaper."""
    if not isinstance(value, str) or not value or "\x00" in value or "\n" in value:
        return None
    if value.startswith("file:"):
        parts = urlsplit(value)
        if parts.netloc not in ("", "localhost") or parts.query or parts.fragment:
            return None
        value = url2pathname(parts.path)
    if "\x00" in value:
        return None
    p = Path(value)
    return p if p.is_absolute() and p.is_file() else None


def variant_string(value):
    try:
        result = ast.literal_eval(value)
        if not isinstance(result, str):
            raise ValueError()
        return result
    except (ValueError, SyntaxError) as error:
        raise OSError(tr("Risposta del desktop Linux non riconosciuta.")) from error


@dataclass(frozen=True)
class Snapshot:
    identity: tuple
    values: dict


class DesktopWallpaper:
    """Track only changed keys of the selected desktop, never all displays."""
    kind = None

    def __init__(self, monitor, state_dir, *, screens, runner=run_command):
        self.monitor = monitor
        self.screens = screens
        self.runner = runner
        self.recovery = journal_path(state_dir, self.kind)
        self.original = None
        self.owned = {}

    @staticmethod
    def supports_wallpaper(path):
        return Path(path).suffix.casefold() in STATIC_EXTENSIONS

    def setup_monitors(self):
        if journal_present(self.recovery) and self.original is None:
            return []
        result = []
        for connector, monitor in self.screens().items():
            if not OUTPUT_NAME.fullmatch(connector):
                continue
            try:
                state = self.snapshot(connector, preparing=True)
                if state.values and all(local_path(v) for v in state.values.values()):
                    result.append(monitor)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return result

    available_monitors = setup_monitors

    def get_wallpaper(self):
        if journal_present(self.recovery):
            raise OSError(tr("È presente un file di recupero del desktop Linux. Ripristina lo sfondo prima di riprendere."))
        if self.monitor is None or self.monitor not in self.screens():
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))
        state = self.snapshot(self.monitor, preparing=True)
        paths = [local_path(v) for v in state.values.values()]
        if not paths or not all(paths):
            return None
        self.original = state
        self.owned = {key: set() for key in state.values}
        return str(paths[0])

    def _record(self):
        write_journal(self.recovery, {
            "backend": self.kind, "monitor": self.monitor,
            "identity": self.original.identity, "original": self.original.values,
            "possibly_applied": {key: sorted(values) for key, values in self.owned.items()},
        })

    def _current(self, preparing=False):
        if self.original is None:
            raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        state = self.snapshot(self.monitor, preparing=preparing)
        if state.identity != self.original.identity or state.values.keys() != self.original.values.keys():
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        return state

    def set_wallpaper(self, path):
        path = Path(path).resolve()
        if not self.supports_wallpaper(path):
            raise ValueError(tr("Il motore nativo supporta solo immagini statiche."))
        validate_image(path)
        state = self._current(preparing=True)
        if any(value != self.original.values[key] and value not in self.owned[key]
               for key, value in state.values.items()):
            raise OSError(tr("Lo sfondo è stato cambiato esternamente. Chiudi il gioco prima di riprendere il monitoraggio."))
        target = self.target_value(path)
        for key, expected in state.values.items():
            if expected == target:
                continue
            # Keep only the immediately prior owned value and new attempted value.
            self.owned[key] = {target} | ({expected} if expected != self.original.values[key] else set())
            self._record()
            self.write_value(key, expected, target, preparing=True)
            if self._current().values[key] != target:
                raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
            self.owned[key] = {target}
            self._record()

    def restore_wallpaper(self, _original):
        if self.original is None:
            return
        state = self._current()
        for key, original in self.original.values.items():
            current = state.values[key]
            if current == original:
                continue
            if current not in self.owned[key]:
                LOGGER.info("Desktop wallpaper restoration skipped: externally changed setting.")
                continue
            if local_path(original) is None:
                raise OSError(tr("Impossibile recuperare lo sfondo originale"))
            self.write_value(key, current, original, preparing=False)
            if self._current().values[key] != original:
                raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
        self.recovery.unlink(missing_ok=True)
        self.original = None
        self.owned = {}

    def recover_interrupted(self):
        """Rehydrate a prior session only if its desktop identity still matches."""
        data = read_journal(self.recovery, self.kind)
        monitor = recovery_monitor(data)
        if monitor != self.monitor or monitor not in self.screens():
            raise OSError(tr("File di recupero non valido. Nessuno sfondo modificato."))
        state = self.snapshot(monitor, preparing=False)
        original = data.get("original")
        owned = data.get("possibly_applied")
        if (data.get("identity") != list(state.identity) or not isinstance(original, dict)
                or not isinstance(owned, dict) or original.keys() != state.values.keys()
                or owned.keys() != state.values.keys()):
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        for key in original:
            if (not isinstance(original[key], str) or not isinstance(owned[key], list)
                    or len(owned[key]) > 2 or not all(isinstance(value, str) for value in owned[key])):
                raise OSError(tr("File di recupero non valido. Nessuno sfondo modificato."))
            if state.values[key] != original[key] and state.values[key] in owned[key] and local_path(original[key]) is None:
                raise OSError(tr("Impossibile recuperare lo sfondo originale"))
        self.original = Snapshot(state.identity, original)
        self.owned = {key: set(values) for key, values in owned.items()}
        self.restore_wallpaper(None)

    @staticmethod
    def target_value(path):
        return path.as_uri()


class GnomeWallpaper(DesktopWallpaper):
    kind = "gnome"
    schema = "org.gnome.desktop.background"

    def __init__(self, monitor, state_dir, *, screens, runner=run_command, executable=None):
        super().__init__(monitor, state_dir, screens=screens, runner=runner)
        self.executable = executable or shutil.which("gsettings")

    def _run(self, command, *args):
        if not self.executable:
            raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
        return self.runner([self.executable, command, self.schema, *args])

    def snapshot(self, monitor, preparing=False):
        if preparing:
            screens = self.screens()
            if len(screens) != 1 or monitor not in screens:
                raise OSError(tr("GNOME supporta lo sfondo nativo solo con un monitor collegato."))
        keys = set(self._run("list-keys").splitlines())
        if "picture-uri" not in keys or "picture-options" not in keys:
            raise OSError(tr("Risposta del desktop Linux non riconosciuta."))
        image_keys = [key for key in ("picture-uri", "picture-uri-dark") if key in keys]
        if preparing:
            if variant_string(self._run("get", "picture-options")) == "none":
                raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
            if any(self._run("writable", key) != "true" for key in image_keys):
                raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
        return Snapshot(("gnome",), {key: variant_string(self._run("get", key)) for key in image_keys})

    def write_value(self, key, expected, value, *, preparing):
        # Disconnection or a second display prevents a new application; the
        # original global preferences can still be restored after hot-plug.
        if self._current(preparing=preparing).values.get(key) != expected:
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        self._run("set", key, json.dumps(value, ensure_ascii=False))


class XfceWallpaper(DesktopWallpaper):
    kind = "xfce"
    channel = "xfce4-desktop"

    def __init__(self, monitor, state_dir, *, screens, runner=run_command, executable=None):
        super().__init__(monitor, state_dir, screens=screens, runner=runner)
        self.executable = executable or shutil.which("xfconf-query")

    def _run(self, *args):
        if not self.executable:
            raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
        return self.runner([self.executable, "-c", self.channel, *args])

    def _value(self, key):
        return self._run("-p", key)

    def snapshot(self, monitor, preparing=False):
        if not isinstance(monitor, str) or not OUTPUT_NAME.fullmatch(monitor):
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))
        if preparing and monitor not in self.screens():
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))
        # Explicit named screen0 properties only; never guess numeric monitor
        # indices or create unknown properties. Default single-workspace is true.
        properties = set(self._run("-l").splitlines())
        mode = "/backdrop/single-workspace-mode"
        number = "/backdrop/single-workspace-number"
        if mode in properties and self._value(mode) != "true":
            raise OSError(tr("Xfce richiede lo stesso sfondo su tutti gli spazi di lavoro."))
        workspace = self._value(number) if number in properties else "0"
        if not re.fullmatch(r"[0-9]{1,6}", workspace):
            raise OSError(tr("Risposta del desktop Linux non riconosciuta."))
        prefix = f"/backdrop/screen0/monitor{monitor}/workspace{workspace}"
        key = prefix + "/last-image"
        if key not in properties:
            raise OSError(tr("Risposta del desktop Linux non riconosciuta."))
        # Avoid spanning or animated slideshow configurations.
        style = prefix + "/image-style"
        cycle = prefix + "/backdrop-cycle-enable"
        if (style not in properties or self._value(style) not in {"1", "2", "3", "4", "5"}
                or cycle in properties and self._value(cycle) != "false"):
            raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
        return Snapshot(("xfce", monitor, workspace), {key: self._value(key)})

    def write_value(self, key, expected, value, *, preparing):
        if self._current(preparing=preparing).values.get(key) != expected:
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        self._run("-p", key, "-s", value)

    @staticmethod
    def target_value(path):
        return str(path)


class PlasmaWallpaper(DesktopWallpaper):
    kind = "plasma"

    # KDE's documented scripting API exposes logical screen geometry,
    # activity and containment ID. Do not equate Plasma indices to Qt order.
    query_script = """
var result = [];
var activity = currentActivity();
var ds = desktopsForActivity(activity);
for (var i = 0; i < ds.length; ++i) {
    var d = ds[i];
    if (d.screen < 0 || d.wallpaperPlugin !== "org.kde.image") continue;
    var g = screenGeometry(d.screen);
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    result.push({activity:activity,id:d.id,screen:d.screen,
        geometry:[g.x,g.y,g.width,g.height],image:d.readConfig("Image","")});
}
print(JSON.stringify(result));
"""

    def __init__(self, monitor, state_dir, *, screens, logical_screens, runner=run_command, executable=None):
        super().__init__(monitor, state_dir, screens=screens, runner=runner)
        self.logical_screens = logical_screens
        self.executable = executable or next((p for name in ("qdbus6", "qdbus-qt6", "qdbus", "gdbus")
                                              if (p := shutil.which(name))), None)

    def _evaluate(self, script):
        if not self.executable:
            raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
        if Path(self.executable).name == "gdbus":
            value = self.runner([self.executable, "call", "--session", "--dest", "org.kde.plasmashell",
                                 "--object-path", "/PlasmaShell", "--method", "org.kde.PlasmaShell.evaluateScript",
                                 json.dumps(script)])
            try:
                value = ast.literal_eval(value)
                if not isinstance(value, tuple) or len(value) != 1 or not isinstance(value[0], str):
                    raise ValueError()
                return value[0].strip()
            except (ValueError, SyntaxError) as error:
                raise OSError(tr("Risposta del desktop Linux non riconosciuta.")) from error
        return self.runner([self.executable, "org.kde.plasmashell", "/PlasmaShell",
                            "org.kde.PlasmaShell.evaluateScript", script])

    def snapshot(self, monitor, preparing=False):
        geometry = self.logical_screens()
        if monitor not in geometry or list(geometry.values()).count(geometry[monitor]) != 1:
            raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni."))
        try:
            rows = json.loads(self._evaluate(self.query_script))
            matched = [row for row in rows if row["geometry"] == list(geometry[monitor])]
            if len(matched) != 1:
                raise ValueError()
            row = matched[0]
            if (not isinstance(row["activity"], str) or type(row["id"]) is not int
                    or type(row["screen"]) is not int or row["screen"] < 0 or not isinstance(row["image"], str)):
                raise ValueError()
            return Snapshot(("plasma", row["activity"], row["id"], row["screen"], *row["geometry"]),
                            {"Image": row["image"]})
        except (ValueError, TypeError, KeyError) as error:
            raise OSError(tr("Risposta del desktop Linux non riconosciuta.")) from error

    def write_value(self, key, expected, value, *, preparing):
        state = self._current(preparing=preparing)
        if key != "Image" or state.values[key] != expected:
            raise OSError(tr("La configurazione del desktop Linux è cambiata durante la sessione."))
        _, activity, desktop, screen, *geometry = state.identity
        # JSON encoding protects every data value. The script rechecks the
        # containment and original value on the shell side before writing.
        parameters = json.dumps([activity, desktop, screen, geometry, expected, value], ensure_ascii=True)
        script = """
var p = """ + parameters + """;
var d = desktopById(p[1]);
if (!d || currentActivity() !== p[0] || d.screen !== p[2] ||
    d.wallpaperPlugin !== "org.kde.image") { throw Error("changed desktop"); }
var g = screenGeometry(d.screen);
if (JSON.stringify([g.x,g.y,g.width,g.height]) !== JSON.stringify(p[3])) {
    throw Error("changed geometry");
}
d.currentConfigGroup = ["Wallpaper","org.kde.image","General"];
if (d.readConfig("Image","") !== p[4]) { throw Error("changed image"); }
d.writeConfig("Image", p[5]);
d.reloadConfig();
print("ok");
"""
        if self._evaluate(script) != "ok":
            raise OSError(tr("Motore desktop Linux non disponibile o comando non riuscito."))
