"""Per-user settings, with a non-destructive migration from the source checkout."""
from i18n import tr, normalize_language
from game_libraries import DISCOVERY_STORES
import json
import os
import sys
import tempfile
from pathlib import Path
from platform_support import is_linux, xdg_directory, executable_path_allowed, linux_default_backend


def state_directory():
    if is_linux():
        return xdg_directory(os.environ, "XDG_DATA_HOME", Path.home() / ".local/share") / "gamewallpaper"
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "GameWallpaper"


def application_directory():
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


DEFAULT_ARTWORK_SIZE = (1080, 1920)


def normalize_artwork_size(value):
    if (isinstance(value, (tuple, list)) and len(value) == 2
            and all(type(n) is int for n in value)):
        w, h = value
        if 320 <= min(w, h) <= max(w, h) <= 8192 and w * h <= 16_000_000 and max(w, h) <= 4 * min(w, h):
            return w, h
    return None


def resolve_artwork_size(screens, preferred=None, selected=None):
    """Use explicit size, then the selected native display, then legacy auto."""
    if size := normalize_artwork_size(preferred):
        return size
    if size := normalize_artwork_size(selected):
        return size
    screens = [size for value in screens if (size := normalize_artwork_size(value))]
    if len(screens) == 1:
        return screens[0]
    portraits = [size for size in screens if size[1] > size[0]]
    return portraits[0] if len(portraits) == 1 else DEFAULT_ARTWORK_SIZE

# Common presets, alongside the actual resolutions detected on the computer.
ARTWORK_PRESETS = ((720, 1280), (1080, 1920), (1440, 2560), (2160, 3840),
                   (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160),
                   (1920, 1200), (2560, 1600), (3440, 1440), (2560, 1080),
                   (3840, 1600), (5120, 1440), (1280, 1024), (1080, 1080),
                   (1024, 768), (768, 1024))


def normalize_library_settings(value):
    """Keep unknown/offline absolute paths, discard invalid entries and keys."""
    value = value if isinstance(value, dict) else {}
    result = {}
    for store in DISCOVERY_STORES:
        settings = value.get(store)
        settings = settings if isinstance(settings, dict) else {}
        automatic = settings.get("auto_detect", True)
        paths = settings.get("additional_paths", [])
        normalized = []
        seen = set()
        if isinstance(paths, list):
            for raw in paths[:64]:
                if not isinstance(raw, str) or not raw.strip() or len(raw) > 4096 or "\x00" in raw:
                    continue
                path = Path(raw.strip())
                if not path.is_absolute() or path == path.parent:
                    continue
                key = os.path.normcase(os.path.normpath(str(path)))
                if key not in seen:
                    seen.add(key)
                    normalized.append(str(path))
        result[store] = {"auto_detect": automatic if type(automatic) is bool else True,
                         "additional_paths": normalized}
    return result


def normalize_manual_games(value, platform=None):
    """User-selected executable paths are data, never commands or launch arguments."""
    result = []
    seen = set()
    if not isinstance(value, list):
        return result
    for entry in value[:256]:
        if not isinstance(entry, dict):
            continue
        name, raw = entry.get("name"), entry.get("executable")
        if (not isinstance(name, str) or not name.strip() or len(name) > 256
                or "\x00" in name or not isinstance(raw, str) or not raw.strip()
                or len(raw) > 4096 or "\x00" in raw):
            continue
        path = Path(raw.strip())
        if not executable_path_allowed(path, platform):
            continue
        key = os.path.normcase(os.path.normpath(str(path)))
        if key not in seen:
            seen.add(key)
            result.append({"name": name.strip(), "executable": str(path)})
    return result


def default_config():
    return {
        "monitor": 1, "wallpaper_backend": linux_default_backend() if is_linux() else "native", "native_monitor": None, "lively_monitor": None, "linux_monitor": None, "swaybg_monitor": None, "gnome_monitor": None, "plasma_monitor": None, "xfce_monitor": None, "check_interval": 3, "games": {}, "previous_artwork": {}, "artwork_disabled": [],
        "game_libraries": normalize_library_settings(None), "manual_games": [],
        "auto_artwork": True, "fit_mode": "fill", "artwork_size": None, "ui_animations": True, "language": "en",
    }


def read_config(path, legacy=False):
    with Path(path).open(encoding="utf-8-sig") as file:
        data = json.load(file)
    if not isinstance(data, dict) or not isinstance(data.get("games", {}), dict):
        raise ValueError(tr('Configurazione GameWallpaper non valida; il file originale è stato conservato.'))
    # Keep only application settings, never copy a legacy API key or unknown secret.
    config = default_config()
    for key in config:
        if key in data:
            config[key] = data[key]
    # Existing users keep their Wallpaper Engine selection and numeric index.
    # A Windows monitor device ID is never inferred from that index.
    if "wallpaper_backend" not in data:
        config["wallpaper_backend"] = linux_default_backend() if is_linux() else "wallpaper_engine"
    if config["wallpaper_backend"] not in ("native", "wallpaper_engine", "lively", "awww", "swaybg", "gnome", "plasma", "xfce"):
        raise ValueError(tr("Motore degli sfondi non valido."))
    for monitor_key in ("native_monitor", "lively_monitor", "linux_monitor", "swaybg_monitor", "gnome_monitor", "plasma_monitor", "xfce_monitor"):
        monitor = config[monitor_key]
        if monitor is not None and (not isinstance(monitor, str) or not monitor.strip()
                                    or len(monitor) > 4096 or "\x00" in monitor):
            raise ValueError(tr("Identificativo monitor Windows non valido."))
    if type(config["monitor"]) is not int or config["monitor"] < 0:
        raise ValueError(tr('Indice monitor non valido nella configurazione.'))
    if type(config["check_interval"]) not in (int, float) or not 0.5 <= config["check_interval"] <= 60:
        raise ValueError(tr('Intervallo di monitoraggio non valido nella configurazione.'))
    if not isinstance(config["artwork_disabled"], list):
        raise ValueError(tr('Lista delle esclusioni non valida.'))
    config["artwork_disabled"] = [str(x) for x in config["artwork_disabled"]]
    for appid, value in list(config["games"].items()):
        if value is None or value == "":
            del config["games"][appid]
            continue
        if not isinstance(value, str):
            raise ValueError(tr('Percorso sfondo non valido nella configurazione.'))
        if legacy:
            config["games"][appid] = str((Path(path).parent / value).resolve())
    if not isinstance(config["previous_artwork"], dict):
        config["previous_artwork"] = {}
    config["previous_artwork"] = {
        str(key): value for key, value in config["previous_artwork"].items()
        if isinstance(value, str) and value
    }
    if config["fit_mode"] not in ("fill", "contain"):
        config["fit_mode"] = "fill"
    config["artwork_size"] = normalize_artwork_size(config["artwork_size"])
    config["language"] = normalize_language(config["language"])
    config["game_libraries"] = normalize_library_settings(config["game_libraries"])
    config["manual_games"] = normalize_manual_games(config["manual_games"])
    if type(config["ui_animations"]) is not bool:
        config["ui_animations"] = True
    return config


def write_config(path, config):
    """Atomic replacement: never truncate the previous configuration on failure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)
            json.dump(config, file, indent=4, ensure_ascii=False)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load_config(path, legacy_candidates=()):
    path = Path(path)
    if path.is_file():
        return read_config(path)
    for candidate in legacy_candidates:
        candidate = Path(candidate)
        if candidate.is_file():
            config = read_config(candidate, legacy=True)
            write_config(path, config)
            return config
    config = default_config()
    write_config(path, config)
    return config


def set_association(config, appid, filename):
    appid = str(appid)
    filename = str(Path(filename).resolve())
    history = dict(config.get("previous_artwork", {}))
    current = config["games"].get(appid)
    if current != filename:
        if current and Path(current).is_file():
            history[appid] = current
        else:
            history.pop(appid, None)
    return {**config,
            "games": {**config["games"], appid: filename},
            "previous_artwork": history,
            "artwork_disabled": [x for x in config.get("artwork_disabled", []) if x != appid]}


def restore_previous_artwork(config, appid):
    appid = str(appid)
    previous = config.get("previous_artwork", {}).get(appid)
    if not previous or not Path(previous).is_file():
        return None
    restored = set_association(config, appid, previous)
    # Respect the explicit undo, even if it restores a different layout.
    restored["artwork_disabled"] = sorted(set(restored["artwork_disabled"]) | {appid})
    return restored


def remove_association(config, appid):
    appid = str(appid)
    return {**config,
            "games": {key: value for key, value in config["games"].items() if key != appid},
            "previous_artwork": {key: value for key, value in config.get("previous_artwork", {}).items() if key != appid},
            "artwork_disabled": sorted(set(config.get("artwork_disabled", [])) | {appid})}


def resume_artwork(config, appid):
    return {**config, "artwork_disabled": [x for x in config.get("artwork_disabled", []) if x != str(appid)]}
