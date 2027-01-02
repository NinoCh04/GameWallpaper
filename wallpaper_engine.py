import json
import getpass
import subprocess
import re
from pathlib import Path

from discovery_context import DiscoveryContext
from windows_wallpaper import lively_running, wallpaper_engine_running
from i18n import tr
from game_libraries import default_steam_path, steam_library_roots, read_manifest_text

WALLPAPER_ENGINE_APPID = "431960"


def find_wallpaper_engine(steam_path=None, additional_paths=(), context=None):
    """Locate the installed app using Steam metadata, without scanning drives."""
    context = context or DiscoveryContext()
    steam_path = Path(steam_path) if steam_path is not None else default_steam_path(context)
    confirmed = set()
    fallback = set()
    for library in steam_library_roots(steam_path, additional_paths, context=context):
        try:
            common = (library / "steamapps" / "common").resolve()
            manifest = library / "steamapps" / f"appmanifest_{WALLPAPER_ENGINE_APPID}.acf"
            if manifest.is_file():
                content = read_manifest_text(manifest, context.max_manifest_bytes)
                if content is None:
                    continue
                appid = re.search(r'"appid"\s+"([0-9]+)"', content)
                folder = re.search(r'"installdir"\s+"([^"]+)"', content)
                if (not appid or appid[1] != WALLPAPER_ENGINE_APPID or not folder
                        or folder[1] in (".", "..") or any(c in folder[1] for c in "/\\:")
                        or folder[1].endswith((" ", "."))):
                    continue
                directory = (common / folder[1]).resolve()
                candidates = confirmed
            else:
                # Preserve installations with missing Steam metadata, but only
                # at the fixed conventional subdirectory of a known library.
                directory = (common / "wallpaper_engine").resolve()
                candidates = fallback
            if directory.parent != common:
                continue
            executable = (directory / "wallpaper64.exe").resolve()
            if executable.parent == directory and executable.name.casefold() == "wallpaper64.exe" and executable.is_file():
                candidates.add(executable)
        except (OSError, ValueError, UnicodeError, RuntimeError):
            continue
    candidates = confirmed or fallback
    if len(candidates) == 1:
        return next(iter(candidates))
    if candidates:
        raise OSError("Multiple Wallpaper Engine installations found")
    raise FileNotFoundError("Wallpaper Engine installation not found")


class WallpaperEngine:

    def __init__(self, monitor=1, steam_path=None, additional_paths=(), context=None):
        self.executable = find_wallpaper_engine(steam_path, additional_paths, context)
        self.monitor = monitor

    def supports_wallpaper(self, path):
        # Keep the existing Wallpaper Engine file/project behavior.
        return True

    def restore_wallpaper(self, path):
        self.set_wallpaper(path)

    @staticmethod
    def _require_running():
        if lively_running():
            raise OSError(tr("Chiudi Lively prima di usare un altro motore."))
        # Invoking the CLI executable when its player is closed can launch it.
        # Respect an intentional shutdown rather than relaunching on every tick.
        if not wallpaper_engine_running(include_ui=False):
            raise OSError(tr("Avvia Wallpaper Engine manualmente prima di usare questo motore."))

    def set_wallpaper(self, path):
        self._require_running()
        path = Path(path).resolve()

        if not path.is_file():
            raise FileNotFoundError(path)

        subprocess.run([
            str(self.executable),
            "-control", "openWallpaper",
            "-monitor", str(self.monitor),
            "-file", str(path)
        ], check=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def _selected_wallpapers(self):
        config_path = self.executable.parent / "config.json"
        with config_path.open(encoding="utf-8-sig") as file:
            config = json.load(file)
        username = getpass.getuser()
        return config[username]["general"]["wallpaperconfig"]["selectedwallpapers"]

    def available_monitors(self):
        """Return Wallpaper Engine indices, never infer them from Windows screen order."""
        monitors = self._selected_wallpapers()
        result = []
        for key in monitors:
            if key.startswith("Monitor") and key[7:].isdigit():
                result.append(int(key[7:]))
        return sorted(set(result))

    def setup_monitors(self):
        self._require_running()
        wallpapers = self._selected_wallpapers()
        result = []
        for key, entry in wallpapers.items():
            if (not key.startswith("Monitor") or not key[7:].isdigit()
                    or not isinstance(entry, dict)):
                continue
            path = entry.get("file")
            if isinstance(path, str) and path and Path(path).is_file():
                result.append(int(key[7:]))
        return sorted(set(result))

    def get_wallpaper(self):
        self._require_running()
        wallpapers = self._selected_wallpapers()
        return wallpapers.get(f"Monitor{self.monitor}", {}).get("file")


if __name__ == "__main__":
    engine = WallpaperEngine()

    original = engine.get_wallpaper()

    print(f"Sfondo attuale: {original!r}")

