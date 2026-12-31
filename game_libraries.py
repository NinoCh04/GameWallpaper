"""Read installed-game metadata locally; never log in to a game store."""
import hashlib
import json
import os
import re
from pathlib import Path

from app_logging import LOGGER
from discovery_context import DiscoveryContext
from platform_support import is_linux, linux_steam_roots

DISCOVERY_STORES = {"steam": "Steam", "epic": "Epic Games", "gog": "GOG",
                    "ubisoft": "Ubisoft Connect", "ea": "EA app",
                    "bnet": "Battle.net", "xbox": "Xbox / PC Game Pass"}
WINDOWS_DISCOVERY_STORES = dict(DISCOVERY_STORES)
LINUX_DISCOVERY_STORES = {"steam": "Steam", "epic": "Epic Games", "gog": "GOG",
                          "amazon": "Amazon Games", "ea": "EA app", "ubisoft": "Ubisoft Connect", "bnet": "Battle.net", "lutris": "Lutris", "bottles": "Bottles"}
DISCOVERY_STORES.update(LINUX_DISCOVERY_STORES)
STORES = {**DISCOVERY_STORES, "manual": "Independent"}


def available_stores(linux):
    return LINUX_DISCOVERY_STORES if linux else WINDOWS_DISCOVERY_STORES
MAX_MANIFEST_BYTES = 2 * 1024 * 1024


def read_manifest_text(path, max_bytes):
    """Bound bytes read even when the file grows during discovery."""
    with path.open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        return None
    return raw.decode("utf-8-sig")


def valid_game_id(value):
    return bool(re.fullmatch(r"[0-9]{1,20}|(?:gog|ubisoft)-[0-9]{1,20}|(?:epic|ea|bnet|xbox|manual|amazon|lutris|bottles)-[a-f0-9]{32}|(?:epic|gog|ubisoft|ea|bnet|xbox)-local-[a-f0-9]{32}", str(value)))


def store_name(game):
    if game.get("store") == "manual":
        from i18n import tr
        return tr("Giochi indipendenti")
    return STORES.get(game.get("store", "steam"), "Steam")


def game_record(appid, name, location, store, *, source=None, confidence=None, context=None):
    def reject(reason):
        if context is not None:
            context.skip(reason)
        return None

    if not valid_game_id(appid) or not isinstance(name, str) or not name.strip():
        return reject("invalid_identity")
    if not isinstance(location, (str, Path)) or not Path(location).is_absolute():
        return reject("invalid_location")
    try:
        path = Path(location).resolve()
        if path == path.parent:
            return reject("invalid_location")
        if not path.is_dir():
            return reject("unavailable_installation")
    except PermissionError:
        if context is not None:
            context.warn("access_denied")
        return reject("unavailable_installation")
    except (OSError, ValueError, RuntimeError):
        return reject("unavailable_installation")
    game = {"appid": appid, "name": name.strip(), "path": path, "store": store}
    if source is not None:
        game["source"] = source
        game["confidence"] = confidence or "authoritative"
    return game


def steam_library_roots(path, additional_paths=(), auto_detect=True, context=None):
    """Read Steam's library roots once, including explicit additional libraries."""
    context = context or DiscoveryContext()
    path = Path(path) if path is not None else None
    defaults = ((path,) if path is not None else ())
    if auto_detect and is_linux(context.platform):
        defaults += linux_steam_roots(context.environment)
    configured = context.roots_for(
        "steam", defaults=defaults if auto_detect else (), selected=additional_paths
    )
    libraries = {p.parent if p.name.casefold() == "steamapps" else p for p in configured}
    for client in tuple(dict.fromkeys(defaults)) if auto_detect else ():
        config = client / "steamapps/libraryfolders.vdf"
        try:
            if config.is_file():
                content = read_manifest_text(config, context.max_manifest_bytes)
                if content is None:
                    context.skip("oversized_manifest")
                else:
                    for raw in re.findall(r'"path"\s+"([^"\n]+)"', content):
                        root = Path(raw.replace("\\\\", "\\"))
                        if root.is_absolute() and root != root.parent:
                            libraries.add(root.parent if root.name.casefold() == "steamapps" else root)
                        else:
                            context.skip("invalid_location")
        except (OSError, UnicodeError, ValueError):
            context.warn("library_metadata_unavailable")
            LOGGER.warning("Steam library metadata unavailable")
    return tuple(sorted(libraries))


class SteamLibrary:
    store = "steam"

    def __init__(self, path, excluded=(), additional_paths=(), auto_detect=True, context=None):
        self.path = Path(path) if path is not None else None
        self.context = context or DiscoveryContext()
        self.excluded = excluded
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect

    def games(self):
        if self.context.is_cancelled():
            return
        if self.auto_detect and self.path is None:
            self.context.skip("unavailable_root")
        libraries = steam_library_roots(self.path, self.additional_paths, self.auto_detect, self.context)
        for library in libraries:
            if self.context.is_cancelled():
                return
            steamapps = library / "steamapps"
            try:
                if not steamapps.is_dir():
                    self.context.skip("unavailable_root")
                    continue
                manifests = sorted(steamapps.glob("appmanifest_*.acf"))
            except OSError:
                self.context.warn("unreadable_root")
                continue
            for manifest in manifests:
                if self.context.is_cancelled():
                    return
                try:
                    content = read_manifest_text(manifest, self.context.max_manifest_bytes)
                    if content is None:
                        self.context.skip("oversized_manifest")
                        continue
                    appid = re.search(r'"appid"\s+"([0-9]+)"', content)
                    name = re.search(r'"name"\s+"([^"]+)"', content)
                    folder = re.search(r'"installdir"\s+"([^"]+)"', content)
                    if not (appid and name and folder):
                        self.context.skip("invalid_manifest")
                        continue
                    if appid[1] in self.excluded or (is_linux(self.context.platform) and
                            re.fullmatch(r"(?:Steam Linux Runtime(?:[ -].*)?|Proton(?: Experimental| Hotfix| Next| [0-9][0-9.\- ]*)|Steamworks Common Redistributables)", name[1], re.I)):
                        self.context.skip("excluded_title")
                        continue
                    common = (steamapps / "common").resolve()
                    path = (common / folder[1]).resolve()
                    if path == common or not path.is_relative_to(common):
                        self.context.skip("unsafe_location")
                        continue
                    game = game_record(appid[1], name[1], path, "steam",
                                       source="steam_manifest", context=self.context)
                    if game:
                        yield game
                except (OSError, UnicodeError, ValueError, RuntimeError):
                    self.context.skip("unreadable_manifest")
                    continue


class EpicLibrary:
    store = "epic"

    def __init__(self, manifests=None, entries=None, additional_paths=(), auto_detect=True, context=None):
        self.context = context or DiscoveryContext()
        program_data = self.context.program_data_root()
        self.manifests = Path(manifests) if manifests is not None else (
            program_data / "Epic/EpicGamesLauncher/Data/Manifests" if program_data is not None else None
        )
        self.entries = entries
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect

    def manifest_games(self):
        try:
            if self.manifests is None or not self.manifests.is_dir():
                self.context.skip("unavailable_root")
                return
            manifests = sorted(self.manifests.glob("*.item"))
        except OSError:
            self.context.warn("unreadable_root")
            return
        for file in manifests:
            if self.context.is_cancelled():
                return
            try:
                with file.open("rb") as stream:
                    data = stream.read(self.context.max_manifest_bytes + 1)
                if len(data) > self.context.max_manifest_bytes:
                    self.context.skip("oversized_manifest")
                    continue
                item = json.loads(data.decode("utf-8-sig"))
                if not isinstance(item, dict):
                    self.context.skip("invalid_manifest")
                    continue
                if item.get("bIsIncompleteInstall") or item.get("bIsDLC"):
                    self.context.skip("incomplete_or_addon")
                    continue
                # DLC records often point to their parent application's directory.
                app = item.get("AppName")
                main = item.get("MainGameAppName")
                if not isinstance(app, str) or not app or (main and main != app):
                    self.context.skip("invalid_or_addon_identity")
                    continue
                # Skip non-launchable entries (e.g. prerequisites / add-ons).
                launch = item.get("LaunchExecutable")
                if not isinstance(launch, str) or not launch.strip():
                    self.context.skip("no_launch_executable")
                    continue
                # AppName is the launcher identifier, independent of drive or title.
                appid = epic_id(app)
                game = game_record(appid, item.get("DisplayName"), item.get("InstallLocation"), "epic",
                                   source="epic_manifest", context=self.context)
                if game:
                    yield game
            except (OSError, UnicodeError, ValueError, RuntimeError):
                self.context.skip("unreadable_manifest")
                continue


    def games(self):
        if self.auto_detect:
            yield from self.manifest_games()
            entries = epic_registry_entries(self.context) if self.entries is None else self.entries
            for key, values in entries:
                if not key.casefold().startswith("epicgames-"):
                    continue
                app = values.get("AppName") or key[len("EpicGames-"):]
                if not isinstance(app, str) or not app:
                    self.context.skip("invalid_identity")
                    continue
                game = game_record(epic_id(app), values.get("DisplayName"),
                                   values.get("InstallLocation"), "epic",
                                   source="uninstall_registry", confidence="inferred", context=self.context)
                if game:
                    yield game
        yield from custom_games("epic", self.additional_paths, self.context)


def epic_id(app):
    return "epic-" + hashlib.sha256(app.encode("utf-8")).hexdigest()[:32]


def registry_subkeys(path, fields, context=None):
    """Read selected fields only, using an injected reader or both Windows registry views."""
    if context is not None and context.registry_reader is not None:
        try:
            yield from context.read_registry(path, fields)
        except (OSError, TypeError, ValueError, RuntimeError):
            context.warn("registry_query_failed")
            return
        return
    try:
        import winreg
    except ImportError:
        return
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            access = winreg.KEY_READ | view
            try:
                with winreg.OpenKey(hive, path, 0, access) as root:
                    for index in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            name = winreg.EnumKey(root, index)
                            with winreg.OpenKey(root, name, 0, access) as key:
                                values = {}
                                for field in fields:
                                    try:
                                        values[field] = winreg.QueryValueEx(key, field)[0]
                                    except PermissionError:
                                        if context is not None:
                                            context.warn("registry_access_denied")
                                    except OSError:
                                        pass
                                yield name, values
                        except PermissionError:
                            if context is not None:
                                context.warn("registry_access_denied")
                            continue
                        except OSError:
                            continue
            except PermissionError:
                if context is not None:
                    context.warn("registry_access_denied")
                continue
            except OSError:
                continue


UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def epic_registry_entries(context=None):
    return registry_subkeys(UNINSTALL_KEY, ("AppName", "DisplayName", "InstallLocation"), context)


def default_steam_path(context=None):
    """Steam's registered path first; then standard locations on this PC."""
    context = context or DiscoveryContext()
    if is_linux(context.platform):
        roots = linux_steam_roots(context.environment)
        return roots[0] if roots else None
    try:
        import winreg
        for hive, field in ((winreg.HKEY_CURRENT_USER, "SteamPath"),
                            (winreg.HKEY_LOCAL_MACHINE, "InstallPath")):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(hive, r"Software\Valve\Steam", 0, winreg.KEY_READ | view) as key:
                        value = winreg.QueryValueEx(key, field)[0]
                        if isinstance(value, str) and Path(value).is_absolute() and Path(value).is_dir():
                            return Path(value)
                except (OSError, ValueError):
                    continue
    except ImportError:
        pass
    candidates = [root / "Steam" for root in context.program_files_roots()]
    return next((p for p in candidates if p.is_dir()),
                candidates[0] if candidates else None)


def is_helper_executable(name):
    stem = Path(name).stem.casefold()
    return (stem.startswith(("unins", "uninstall", "crash", "setup", "install", "vc_redist"))
            or stem in {"updater", "update", "unitycrashhandler64", "unitycrashhandler32",
                        "epicgameslauncher", "galaxyclient", "steam", "wallpaper64",
                        "ubisoftconnect", "ubisoftgamelauncher", "upc", "eadesktop",
                        "ealauncher", "eabackgroundservice", "battle.net", "battle.net launcher",
                        "gamingservices", "gamelaunchhelper", "xboxapp"})


def custom_games(store, paths, context=None):
    """Only explicitly selected folders, at most one level deep."""
    roots = context.roots_for(store, selected=paths) if context is not None else paths
    def skip(reason):
        if context is not None:
            context.skip(reason)
    for raw in roots:
        if context is not None and context.is_cancelled():
            return
        try:
            root = Path(raw).resolve(strict=True)
            if not root.is_dir() or root == root.parent:
                skip("invalid_location")
                continue
            folders = [root]
            if context is None or context.max_scan_depth > 0:
                folders.extend(p for p in sorted(root.iterdir()) if p.is_dir()
                               and not p.is_symlink() and p.resolve().parent == root)
        except PermissionError:
            if context is not None:
                context.warn("access_denied")
            skip("unavailable_root")
            continue
        except (OSError, ValueError, RuntimeError):
            skip("unavailable_root")
            continue
        for folder in folders:
            if context is not None and context.is_cancelled():
                return
            try:
                # A GOG offline installation may contain a stable numeric ID.
                game = None
                if store == "gog":
                    for info in sorted(folder.glob("goggame-*.info")):
                        try:
                            content = read_manifest_text(
                                info, context.max_manifest_bytes if context is not None else MAX_MANIFEST_BYTES)
                            if content is None:
                                skip("oversized_manifest")
                                continue
                            data = json.loads(content)
                            if not isinstance(data, dict):
                                skip("invalid_manifest")
                                continue
                            appid = "gog-" + str(data.get("gameId", ""))
                            game = game_record(appid, data.get("name"), folder, store,
                                               source="gog_manifest", context=context)
                            if game:
                                yield game
                                break
                        except (OSError, ValueError):
                            skip("unreadable_manifest")
                            continue
                    if game:
                        continue
                executables = [p for p in folder.iterdir()
                               if p.suffix.casefold() == ".exe" and p.is_file()
                               and not is_helper_executable(p.name)
                               and p.resolve().parent == folder]
                if len(executables) != 1:
                    skip("ambiguous_executable" if executables else "no_launch_executable")
                    continue
                appid = store + "-local-" + hashlib.sha256(
                    os.path.normcase(str(folder)).encode("utf-8")).hexdigest()[:32]
                game = game_record(appid, folder.name, folder, store,
                                   source="selected_folder", confidence="inferred", context=context)
                if game:
                    game["executable"] = executables[0].resolve()
                    yield game
            except (OSError, ValueError, RuntimeError):
                skip("unavailable_installation")
                continue


def gog_registry_entries(context=None):
    """GOG installer/Galaxy game registrations in both Windows registry views."""
    for key, values in registry_subkeys(
        r"SOFTWARE\GOG.com\Games", ("gameName", "path"), context
    ):
        if values.get("gameName") and values.get("path"):
            yield key, values["gameName"], values["path"]


class GogLibrary:
    store = "gog"

    def __init__(self, entries=None, additional_paths=(), auto_detect=True, uninstall_entries=None, context=None):
        self.context = context or DiscoveryContext()
        self.entries = entries
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect
        self.uninstall_entries = uninstall_entries

    def games(self):
        if not self.auto_detect:
            yield from custom_games("gog", self.additional_paths, self.context)
            return
        entries = gog_registry_entries(self.context) if self.entries is None else self.entries
        for game_id, name, path in entries:
            if not re.fullmatch(r"[0-9]{1,20}", str(game_id)):
                self.context.skip("invalid_identity")
                continue
            game = game_record("gog-" + str(game_id), name, path, "gog",
                               source="registry", context=self.context)
            if game:
                yield game

        entries = (registry_subkeys(UNINSTALL_KEY, ("GOGGameID", "DisplayName", "InstallLocation"), self.context)
                   if self.uninstall_entries is None else self.uninstall_entries)
        for _, values in entries:
            gameid = str(values.get("GOGGameID", ""))
            if not re.fullmatch(r"[0-9]{1,20}", gameid):
                continue
            game = game_record("gog-" + gameid, values.get("DisplayName"),
                               values.get("InstallLocation"), "gog",
                               source="uninstall_registry", confidence="inferred", context=self.context)
            if game:
                yield game
        yield from custom_games("gog", self.additional_paths, self.context)
