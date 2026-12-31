"""Read-only local launcher metadata for native Linux and Flatpak installations.

No launcher execution, login, credential read or broad Wine-prefix crawl.
Only registered Wine prefixes may supply bounded uninstall metadata.
Only explicitly installed records and supported executable evidence are accepted.
"""
from contextlib import closing
import hashlib
import json
from itertools import islice
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import xml.etree.ElementTree as ET

from wine_registry import uninstall_entries, ubisoft_install_entries, windows_path

from game_libraries import epic_id, game_record, is_helper_executable, read_manifest_text
from platform_support import executable_path_allowed

MAX_RECORDS = 4096
MAX_DB_BYTES = 64 * 1024 * 1024
SAFE_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,255}")
BROAD_FOLDERS = {"games", "heroic", "lutris", "bottles", "prefixes", "prefix",
                 "pfx", "drive_c", "program files", "program files (x86)",
                 "common", "steamapps", "downloads", "desktop", "home", "windows"}
RUNTIME_PROGRAMS = {"wine", "wine64", "wine-preloader", "wine64-preloader",
                    "wineserver", "explorer", "services", "winedevice", "rpcss",
                    "svchost", "plugplay", "rundll32", "regedit", "cmd", "msiexec",
                    "goggalaxy", "heroic", "lutris", "bottles", "amazon games",
                    "amazongames", "ubisoftconnectinstaller", "uplay"}


def mapping(value):
    return value if isinstance(value, dict) else {}


def sequence(value):
    return value[:MAX_RECORDS] if isinstance(value, list) else ()


def string(value):
    return value.strip() if isinstance(value, str) and len(value) <= 4096 and "\x00" not in value else ""


def identity(value):
    if type(value) is int:
        value = str(value)
    return string(value)


def opaque_id(store, *parts):
    encoded = json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode()
    return store + "-" + hashlib.sha256(encoded).hexdigest()[:32]


def json_file(path, context):
    try:
        if not path.is_file():
            return None
        raw = read_manifest_text(path, context.max_manifest_bytes)
        if raw is None:
            context.skip("oversized_manifest")
            return None
        return json.loads(raw)
    except (OSError, UnicodeError, ValueError, RecursionError):
        context.warn("unreadable_manifest")
        return None


def yaml_file(path, context):
    """Bound YAML recursion/nodes, reject aliases and Python/custom tags."""
    try:
        if not path.is_file():
            return None
        raw = read_manifest_text(path, context.max_manifest_bytes)
        if raw is None:
            context.skip("oversized_manifest")
            return None
        import yaml
    except ImportError:
        context.warn("yaml_dependency_unavailable")
        return None
    except (OSError, UnicodeError, ValueError):
        context.warn("unreadable_manifest")
        return None

    class BoundedLoader(yaml.SafeLoader):
        depth = 0
        nodes = 0

        def compose_node(self, parent, index):
            if self.check_event(yaml.AliasEvent) or self.depth >= 32 or self.nodes >= 20000:
                raise yaml.YAMLError("Unsupported YAML complexity")
            self.nodes += 1
            self.depth += 1
            try:
                return super().compose_node(parent, index)
            finally:
                self.depth -= 1

    try:
        return yaml.load(raw, Loader=BoundedLoader)
    except (yaml.YAMLError, ValueError, TypeError, RecursionError):
        context.warn("unreadable_manifest")
        return None


def absolute_path(raw, context):
    raw = string(raw)
    if not raw:
        return None
    if raw.startswith("~/"):
        home = context.env_path("HOME")
        if home is None:
            return None
        raw = str(home / raw[2:])
    path = Path(raw)
    try:
        return path.resolve() if path.is_absolute() else None
    except (OSError, RuntimeError, ValueError):
        return None


def allowed_executable(path, context):
    try:
        return (path is not None and executable_path_allowed(path, context.platform, existing=True)
                and not is_helper_executable(path.name) and path.stem.casefold() not in RUNTIME_PROGRAMS
                and not any(part.casefold() in {"windows", "system32", "syswow64"} for part in path.parts))
    except (OSError, ValueError):
        return False


def executable(raw, context, *, root=None, prefix=None):
    """Resolve one literal executable, not a command, shell expansion or arbitrary drive."""
    raw = string(raw)
    if not raw:
        return None
    path = None
    if re.match(r"^[A-Za-z]:[\\/]", raw):
        win = PureWindowsPath(raw)
        if ".." in win.parts or win.suffix.casefold() != ".exe":
            return None
        if win.drive.casefold() == "c:" and prefix is not None:
            drive = prefix / "drive_c"
            if not drive.is_dir() and (prefix / "pfx/drive_c").is_dir():
                drive = prefix / "pfx/drive_c"
            path = drive.joinpath(*win.parts[1:])
        elif win.drive.casefold() == "z:":
            path = Path("/").joinpath(*win.parts[1:])
        else:
            return None
    else:
        path = absolute_path(raw, context)
        if path is None and root is not None:
            relative = Path(raw.replace("\\", "/"))
            if relative.is_absolute() or ".." in relative.parts or ":" in raw:
                return None
            path = root / relative
    if path is None:
        return None
    try:
        path = path.resolve()
        return path if allowed_executable(path, context) else None
    except (OSError, RuntimeError, ValueError):
        return None


def dedicated_root(path, context):
    """Guard directory-based matching; never monitor a whole library or Wine prefix."""
    if path is None or path == path.parent or path.name.casefold() in BROAD_FOLDERS:
        return False
    home = context.env_path("HOME")
    if home is not None and home.resolve().is_relative_to(path):
        return False
    if len(path.parts) < 3 or not path.is_dir():
        return False
    if any((path / marker).exists() for marker in ("drive_c", "pfx/drive_c", "steamapps", "bottle.yml")):
        return False
    return True


def exact_record(appid, name, path, store, source, context):
    if not allowed_executable(path, context):
        context.skip("no_launch_executable")
        return None
    game = game_record(appid, name, path.parent, store, source=source, context=context)
    if game:
        game["executable"] = path
    return game


class MetadataLibrary:
    def __init__(self, *, context, auto_detect=True, additional_paths=()):
        self.context = context
        self.auto_detect = auto_detect
        self.additional_paths = additional_paths

    def roots(self, defaults):
        return self.context.roots_for(self.store, defaults=defaults if self.auto_detect else (),
                                      selected=self.additional_paths)

    def home(self):
        return self.context.env_path("HOME")


class HeroicStore(MetadataLibrary):
    """One report per store, preserving the existing Epic and GOG identities."""
    def heroic_roots(self):
        home = self.home()
        if home is None:
            return ()
        return (self.context.env_path("XDG_CONFIG_HOME", home / ".config") / "heroic",
                home / ".var/app/com.heroicgameslauncher.hgl/config/heroic")

    def manifest_record(self, appid, title, install, launch, source):
        root = absolute_path(install, self.context)
        # Heroic can import a single local executable instead of a directory.
        if root is not None and root.is_file():
            path = executable(launch or install, self.context)
            if path == root:
                return exact_record(appid, title, path, self.store, source, self.context)
            self.context.skip("invalid_or_unavailable_installation")
            return None
        if not dedicated_root(root, self.context):
            self.context.skip("invalid_or_unavailable_installation")
            return None
        game = game_record(appid, title, root, self.store, source=source, context=self.context)
        if game is None:
            return None
        # A known executable is preferred. Some store manifests legitimately
        # omit it or name a bootstrap; only the declared game directory is a
        # permissible fallback, never the prefix or shared library.
        path = executable(launch, self.context, root=root)
        if path is not None and path.is_relative_to(root):
            game["executable"] = path
            game["runtime_root"] = root
        elif string(launch) and (
            is_helper_executable(Path(string(launch).replace("\\", "/")).name) or
            Path(string(launch).replace("\\", "/")).stem.casefold() in RUNTIME_PROGRAMS):
            self.context.skip("helper_executable")
            return None
        return game

    def rows(self, root):
        raise NotImplementedError

    def games(self):
        for root in self.roots(self.heroic_roots()):
            if self.context.is_cancelled():
                return
            yield from self.rows(root)


class LinuxEpicLibrary(HeroicStore):
    store = "epic"

    def heroic_roots(self):
        home = self.home()
        extra = (self.context.env_path("XDG_CONFIG_HOME", home / ".config") / "legendary",) if home else ()
        return (*super().heroic_roots(), *extra)

    def rows(self, root):
        files = (root / "legendaryConfig/legendary/installed.json",
                 root / "legendaryConfig/legendary/manifests/installed.json",
                 root / "installed.json")
        for file in files:
            records = mapping(json_file(file, self.context))
            for key, raw in islice(records.items(), MAX_RECORDS):
                if self.context.is_cancelled():
                    return
                item = mapping(raw)
                app = identity(item.get("app_name", key))
                if not app or item.get("is_dlc") or item.get("is_incomplete") or item.get("is_installed") is False:
                    self.context.skip("incomplete_or_addon")
                    continue
                game = self.manifest_record(epic_id(app), item.get("title"), item.get("install_path"),
                                            item.get("executable"), "legendary_manifest")
                if game:
                    yield game


class LinuxGogLibrary(HeroicStore):
    store = "gog"

    def rows(self, root):
        installed = mapping(json_file(root / "gog_store/installed.json", self.context))
        catalog = mapping(json_file(root / "store_cache/gog_library.json", self.context))
        titles = {identity(g.get("app_name")): string(g.get("title"))
                  for g in sequence(catalog.get("games")) if isinstance(g, dict)}
        for raw in sequence(installed.get("installed")):
            if self.context.is_cancelled():
                return
            item = mapping(raw)
            app = identity(item.get("appName"))
            if (not re.fullmatch(r"[0-9]{1,20}", app) or item.get("is_dlc")
                    or item.get("is_incomplete") or item.get("is_installed") is False):
                self.context.skip("invalid_or_addon_identity")
                continue
            path = absolute_path(item.get("install_path"), self.context)
            name = string(item.get("title")) or titles.get(app) or (path.name if path else "")
            game = self.manifest_record("gog-" + app, name, item.get("install_path"),
                                        item.get("executable"), "heroic_gog_manifest")
            if game:
                yield game


class LinuxAmazonLibrary(HeroicStore):
    store = "amazon"

    def rows(self, root):
        nile = root / "nile_config/nile"
        catalog = sequence(json_file(nile / "library.json", self.context))
        titles = {identity(g.get("id")): string(mapping(g.get("product")).get("title"))
                  for g in catalog if isinstance(g, dict)}
        for raw in sequence(json_file(nile / "installed.json", self.context)):
            if self.context.is_cancelled():
                return
            item = mapping(raw)
            app = identity(item.get("id"))
            if not app or item.get("is_dlc") or item.get("is_incomplete") or item.get("is_installed") is False:
                self.context.skip("invalid_or_addon_identity")
                continue
            path = absolute_path(item.get("path"), self.context)
            name = string(item.get("title")) or titles.get(app) or (path.name if path else "")
            game = self.manifest_record(opaque_id(self.store, app), name, item.get("path"),
                                        item.get("executable"), "heroic_amazon_manifest")
            if game:
                yield game


def lutris_rows(database, context):
    """Use a bounded, read-only SQLite query; never import launcher code."""
    try:
        if not database.is_file():
            return
        if database.stat().st_size > MAX_DB_BYTES:
            context.skip("oversized_database")
            return
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)) as conn:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA trusted_schema=OFF")
            steps = 0

            def progress():
                nonlocal steps
                steps += 1
                return int(steps > 200 or context.is_cancelled())

            conn.set_progress_handler(progress, 1000)
            if conn.execute("SELECT type FROM sqlite_master WHERE name='games'").fetchone() != ("table",):
                context.warn("unsupported_database_schema")
                return
            conn.row_factory = sqlite3.Row
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(games)")}
            required = {"id", "name", "runner", "installed", "directory"}
            if not required <= columns:
                context.warn("unsupported_database_schema")
                return
            fields = ["id", "name", "runner", "directory", "executable", "configpath", "slug"]
            select = ", ".join(field if field in columns else f"NULL AS {field}" for field in fields)
            rows = conn.execute(f"SELECT {select} FROM games WHERE installed=1 ORDER BY id LIMIT {MAX_RECORDS}")
            for row in rows:
                if context.is_cancelled():
                    return
                yield dict(row)
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        context.warn("unreadable_database")


def lutris_defaults(context):
    home = context.env_path("HOME")
    if not home:
        return []
    return [context.env_path("XDG_DATA_HOME", home / ".local/share") / "lutris",
            home / ".var/app/net.lutris.Lutris/data/lutris"]


def lutris_installations(root, context):
    home = context.env_path("HOME")
    defaults = lutris_defaults(context)
    configs = [root / "games"]
    if home and root == defaults[0]:
        configs.insert(0, context.env_path("XDG_CONFIG_HOME", home / ".config") / "lutris/games")
    if home and root == defaults[1]:
        configs.insert(0, home / ".var/app/net.lutris.Lutris/config/lutris/games")
    for item in lutris_rows(root / "pga.db", context):
        if item["runner"] not in ("wine", "linux"):
            context.skip("unsupported_runner")
            continue
        config_id = identity(item["configpath"])
        directory = absolute_path(item["directory"], context)
        options = {}
        if SAFE_COMPONENT.fullmatch(config_id):
            file = next((folder / (config_id + ".yml") for folder in configs
                         if (folder / (config_id + ".yml")).is_file()), None)
            if file:
                options = mapping(mapping(yaml_file(file, context)).get("game"))
        prefix = absolute_path(options.get("prefix"), context) or directory
        yield item, config_id, directory, options, prefix


class LutrisLibrary(MetadataLibrary):
    store = "lutris"

    def games(self):
        for root in self.roots(lutris_defaults(self.context)):
            if self.context.is_cancelled():
                return
            for item, config_id, directory, options, prefix in lutris_installations(root, self.context):
                launch = options.get("exe") or options.get("executable") or item["executable"]
                path = executable(launch, self.context, root=directory, prefix=prefix)
                game_id = identity(item["id"])
                if not game_id:
                    self.context.skip("invalid_identity")
                    continue
                game = exact_record(opaque_id(self.store, game_id, config_id or identity(item["slug"])),
                                    item["name"], path, self.store, "lutris_database", self.context)
                if game:
                    slug = identity(item["slug"])
                    if SAFE_COMPONENT.fullmatch(slug):
                        game["local_artwork"] = tuple(root / folder / (slug + ext)
                            for folder in ("coverart", "banners") for ext in (".jpg", ".png"))
                    yield game


class WinePrefixLibrary(MetadataLibrary):
    """Discover registered Wine prefixes without crawling user directories."""

    def __init__(self, *, context, auto_detect=True, additional_paths=(), lutris_paths=()):
        super().__init__(context=context, auto_detect=auto_detect, additional_paths=additional_paths)
        self.lutris_paths = lutris_paths

    def prefixes(self):
        candidates = list(self.roots(()))
        if self.auto_detect:
            roots = self.context.roots_for("lutris", defaults=lutris_defaults(self.context),
                                           selected=self.lutris_paths)
            for root in roots:
                for item, _, _, _, prefix in lutris_installations(root, self.context):
                    if item["runner"] == "wine" and prefix is not None:
                        candidates.append(prefix)
        seen = set()
        for candidate in candidates:
            if self.context.is_cancelled():
                return
            parents = [parent.parent for parent in candidate.parents if parent.name.casefold() == "drive_c"]
            for path in (candidate, candidate / "pfx", *parents):
                try:
                    path = path.resolve()
                    if path not in seen and (path / "drive_c").is_dir() and (path / "system.reg").is_file():
                        seen.add(path)
                        yield path
                        break
                except (OSError, RuntimeError, ValueError):
                    continue

class LinuxEALibrary(WinePrefixLibrary):
    """EA games installed in known Wine prefixes, not all Wine applications."""
    store = "ea"

    def games(self):
        for prefix in self.prefixes():
            for key, values in uninstall_entries(prefix, self.context):
                publisher = values.get("publisher", "").casefold()
                uninstall = values.get("uninstallstring", "").casefold().replace("/", "\\")
                if not (publisher.startswith("electronic arts") or publisher in {"ea", "ea games"} or
                        "\\eainstaller\\" in uninstall):
                    continue
                root = windows_path(prefix, values.get("installlocation"))
                if not dedicated_root(root, self.context):
                    continue
                manifest = root / "__Installer/installerdata.xml"
                try:
                    if not manifest.is_file() or not manifest.resolve().is_relative_to(root):
                        continue
                    raw = read_manifest_text(manifest, self.context.max_manifest_bytes)
                    if raw is None or "<!doctype" in raw.casefold() or "<!entity" in raw.casefold() or "\x00" in raw:
                        continue
                    xml = ET.fromstring(raw)
                    ids = [node.text.strip() for node in xml.findall("./contentIDs/contentID")
                           if node.text and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", node.text.strip())]
                    if xml.tag != "game" or not ids:
                        continue
                except (OSError, UnicodeError, ET.ParseError, ValueError, RuntimeError):
                    self.context.warn("unreadable_manifest")
                    continue
                icon = values.get("displayicon", "").strip()
                icon = re.sub(r",\s*-?\d+$", "", icon).strip('"')
                path = windows_path(prefix, icon)
                if (not allowed_executable(path, self.context) or not path.is_relative_to(root)
                        or path.suffix.casefold() != ".exe"):
                    # With no usable registered executable, only accept one unambiguous
                    # top-level game executable; never scan a whole prefix.
                    try:
                        choices = [p.resolve() for p in islice(root.iterdir(), MAX_RECORDS)
                                   if p.suffix.casefold() == ".exe" and allowed_executable(p, self.context)
                                   and p.resolve().is_relative_to(root)]
                    except (OSError, RuntimeError, ValueError):
                        choices = []
                    path = choices[0] if len(choices) == 1 else None
                if path is None:
                    self.context.skip("no_launch_executable")
                    continue
                name = values.get("displayname") or xml.findtext("./metadata/localeInfo/title") or root.name
                # Registry identity is stable across relocation and shared with Windows uninstall IDs.
                appid = "ea-" + hashlib.sha256(key.casefold().encode()).hexdigest()[:32]
                game = game_record(appid, name, root, self.store, source="wine_ea_installer", context=self.context)
                if game:
                    game["executable"] = path
                    game["runtime_root"] = root
                    yield game


class LinuxUbisoftLibrary(WinePrefixLibrary):
    """Match installed Ubisoft IDs to their local uninstall and game metadata."""
    store = "ubisoft"

    def game_executables(self, root):
        # Bounded conventional game directories, not a recursive prefix scan.
        choices = set()
        for relative in (".", "bin", "bin64", "Binaries/Win64", "Binaries/Win32"):
            if self.context.is_cancelled():
                return ()
            try:
                folder = (root / relative).resolve()
                if not folder.is_relative_to(root) or not folder.is_dir():
                    continue
                entries = list(islice(folder.iterdir(), MAX_RECORDS + 1))
                if len(entries) > MAX_RECORDS:
                    continue
                for entry in entries:
                    if entry.suffix.casefold() != ".exe":
                        continue
                    path = entry.resolve()
                    if path.is_relative_to(root) and allowed_executable(path, self.context):
                        choices.add(path)
            except (OSError, RuntimeError, ValueError):
                continue
        return tuple(sorted(choices)) if len(choices) <= 128 else ()

    def games(self):
        for prefix in self.prefixes():
            installs = {}
            for game_id, values in ubisoft_install_entries(prefix, self.context):
                installs.setdefault(game_id, set()).add(windows_path(prefix, values.get("installdir")))
            for key, values in uninstall_entries(prefix, self.context):
                if self.context.is_cancelled():
                    return
                match = re.fullmatch(r"Uplay Install ([0-9]{1,20})", key, re.I)
                if not match:
                    continue
                game_id = match[1]
                root = windows_path(prefix, values.get("installlocation"))
                if not dedicated_root(root, self.context) or installs.get(game_id) != {root}:
                    self.context.skip("invalid_or_unavailable_installation")
                    continue
                marker = root / "uplay_install.manifest"
                try:
                    if (not marker.is_file() or not marker.resolve().is_relative_to(root)
                            or not marker.stat().st_size):
                        self.context.skip("missing_install_manifest")
                        continue
                except (OSError, RuntimeError, ValueError):
                    continue
                paths = self.game_executables(root)
                if not paths:
                    self.context.skip("no_launch_executable")
                    continue
                name = values.get("displayname") or root.name
                game = game_record("ubisoft-" + game_id, name, root, self.store,
                                   source="wine_ubisoft_registry", context=self.context)
                if not game:
                    continue
                if len(paths) == 1:
                    game["executable"] = paths[0]
                else:
                    game["executables"] = paths
                game["runtime_root"] = root
                # A launcher-owned registered ICO is an icon, not wallpaper art.
                raw_icon = re.sub(r",\s*-?\d+$", "", values.get("displayicon", "").strip()).strip('"')
                icon = windows_path(prefix, raw_icon)
                if (icon is not None and icon.suffix.casefold() == ".ico"
                        and icon.parent.name.casefold() == "data"
                        and icon.parent.parent.name.casefold() == "ubisoft game launcher"
                        and icon.is_relative_to(prefix.resolve()) and icon.is_file()):
                    game["local_icons"] = (icon,)
                yield game


BNET_CLIENT_NAMES = {"battle.net", "battle.net app", "battle.net desktop app",
                     "blizzard app", "blizzard battle.net", "blizzard battle.net app"}


def bnet_helper(path):
    stem = Path(path).stem.casefold()
    return (stem in {"agent", "blizzard agent", "blizzard error", "blizzarderror",
                     "blizzardbrowser", "blizzard uninstaller", "battle.net helper",
                     "crashmailer", "crashreporter"}
            or stem.endswith(("switcher", " launcher"))
            or any(part.casefold() in {"support", "support64", "redist", "_redist"}
                   for part in Path(path).parts))


def bnet_build(root, context):
    """Validate the bounded pipe-delimited CASC install marker, without reading assets."""
    try:
        marker = root / ".build.info"
        if not marker.is_file() or not marker.resolve().is_relative_to(root):
            return None
        raw = read_manifest_text(marker, context.max_manifest_bytes)
        if raw is None or "\x00" in raw:
            return None
        rows = raw.lstrip("\ufeff").splitlines()
        if not 2 <= len(rows) <= 1024:
            return None
        columns = [field.split("!", 1)[0].strip().casefold() for field in rows[0].split("|")]
        if len(set(columns)) != len(columns) or not {"active", "build key"} <= set(columns):
            return None
        active, build = columns.index("active"), columns.index("build key")
        product = columns.index("product") if "product" in columns else None
        products = set()
        for row in rows[1:]:
            fields = row.split("|")
            if (len(fields) != len(columns) or fields[active].strip() != "1"
                    or not re.fullmatch(r"[a-fA-F0-9]{32}", fields[build].strip())):
                continue
            code = fields[product].strip().casefold() if product is not None else ""
            if code and not SAFE_COMPONENT.fullmatch(code):
                continue
            products.add(code)
        return products or None
    except (OSError, UnicodeError, ValueError, RuntimeError):
        return None


class LinuxBattleNetLibrary(WinePrefixLibrary):
    """Battle.net installations inferred from Wine uninstall rows and CASC markers."""
    store = "bnet"

    def game_executables(self, root):
        # Conventional runtime folders, including versioned/flavor layouts.
        # Deliberately do not recurse through CASC data, caches or entire prefixes.
        folders = [root]
        for folder in (root, root / "Versions"):
            try:
                resolved = folder.resolve()
                if not resolved.is_relative_to(root) or not resolved.is_dir():
                    continue
                entries = list(islice(resolved.iterdir(), MAX_RECORDS + 1))
                if len(entries) > MAX_RECORDS:
                    continue
                for entry in entries:
                    if (entry.is_dir() and entry.resolve().is_relative_to(root)
                            and re.fullmatch(r"(?:_[a-z0-9_]+_|base[0-9]+)", entry.name, re.I)):
                        folders.append(entry)
            except (OSError, RuntimeError, ValueError):
                continue
        choices = set()
        budget = 16384
        for base in folders[:128]:
            for relative in (".", "bin", "bin64", "x64", "x86", "Binaries/Win64", "Binaries/Win32"):
                if self.context.is_cancelled():
                    return ()
                try:
                    folder = (base / relative).resolve()
                    if not folder.is_relative_to(root) or not folder.is_dir():
                        continue
                    entries = list(islice(folder.iterdir(), MAX_RECORDS + 1))
                    budget -= len(entries)
                    if budget < 0:
                        return tuple(sorted(choices))
                    if len(entries) > MAX_RECORDS:
                        continue
                    for entry in entries:
                        if entry.suffix.casefold() != ".exe" or bnet_helper(entry.relative_to(root)):
                            continue
                        path = entry.resolve()
                        if (path.is_relative_to(root) and not bnet_helper(path.relative_to(root))
                                and allowed_executable(path, self.context)):
                            choices.add(path)
                            if len(choices) > 128:
                                return ()
                except (OSError, RuntimeError, ValueError):
                    continue
        return tuple(sorted(choices))

    def record(self, root, name, identifier, source, icon=None, registered=False):
        if not dedicated_root(root, self.context) or root.name.casefold() in BNET_CLIENT_NAMES:
            return None
        products = bnet_build(root, self.context)
        if products is None:
            self.context.skip("invalid_or_missing_build_marker")
            return None
        if not registered and len(products) != 1:
            self.context.skip("ambiguous_game_identity")
            return None
        paths = self.game_executables(root)
        # Some games place their actual executable outside the conventional
        # folders. A literal registered EXE within the confirmed root also counts.
        if (icon is not None and icon.suffix.casefold() == ".exe" and icon.is_relative_to(root)
                and not bnet_helper(icon.relative_to(root)) and allowed_executable(icon, self.context)):
            paths = tuple(sorted(set(paths) | {icon}))
        if not paths:
            self.context.skip("no_launch_executable")
            return None
        store_id = "bnet" if registered else "bnet-local"
        appid = store_id + "-" + hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:32]
        game = game_record(appid, name, root, self.store, source=source,
                           confidence="inferred", context=self.context)
        if game:
            if len(paths) == 1:
                game["executable"] = paths[0]
            else:
                game["executables"] = paths
            game["runtime_root"] = root
            if (icon is not None and icon.is_relative_to(root)
                    and icon.suffix.casefold() == ".ico" and icon.is_file()):
                game["local_icons"] = (icon,)
        return game

    def folder_candidates(self, roots):
        """Check only the supplied roots and their immediate children."""
        seen = set()
        for raw in roots:
            if self.context.is_cancelled():
                return
            try:
                root = raw.resolve()
                if not root.is_dir():
                    continue
                entries = list(islice(root.iterdir(), MAX_RECORDS + 1))
                for path in [root] + (entries if len(entries) <= MAX_RECORDS else []):
                    if path.is_symlink() or not path.is_dir():
                        continue
                    folder = path.resolve()
                    if folder.is_relative_to(root) and folder not in seen:
                        seen.add(folder)
                        if (folder / ".build.info").is_file():
                            yield folder
            except (OSError, RuntimeError, ValueError):
                continue

    def games(self):
        claimed = set()
        for prefix in self.prefixes():
            rows = {}
            has_client = False
            for key, values in uninstall_entries(prefix, self.context):
                if self.context.is_cancelled():
                    return
                publisher = values.get("publisher", "").casefold()
                command = values.get("uninstallstring", "")
                if not ("blizzard" in publisher or "blizzard uninstaller" in command.casefold()):
                    continue
                name = values.get("displayname", "").strip()
                if name.casefold() in BNET_CLIENT_NAMES or key.casefold() in BNET_CLIENT_NAMES:
                    has_client = True
                    continue
                root = windows_path(prefix, values.get("installlocation"))
                if not dedicated_root(root, self.context) or not name:
                    continue
                has_client = True
                uid = re.search(r'(?:^|\s)--uid(?:=|\s+)"?([A-Za-z0-9_.-]{1,128})(?=["\s]|$)',
                                command, re.I)
                identifier = uid[1].casefold() if uid else key.casefold()
                icon_raw = re.sub(r",\s*-?\d+$", "", values.get("displayicon", "").strip()).strip('"')
                icon = windows_path(prefix, icon_raw)
                rows.setdefault(root, {})[identifier] = (name, icon)
            for root, entries in rows.items():
                # Do not let a directory fallback override conflicting registrations.
                claimed.add(root)
                if len(entries) != 1:
                    self.context.skip("ambiguous_game_identity")
                    continue
                identifier, (name, icon) = next(iter(entries.items()))
                game = self.record(root, name, identifier, "wine_bnet_registry", icon, registered=True)
                if game:
                    yield game
            standard = []
            for program_files in ("Program Files", "Program Files (x86)"):
                parent = windows_path(prefix, "C:/" + program_files)
                if parent is not None:
                    standard.extend((parent, parent / "Battle.net Games"))
                    if any((parent / "Battle.net" / name).is_file()
                           for name in ("Battle.net.exe", "Battle.net Launcher.exe")):
                        has_client = True
            if has_client:
                roots = standard + [prefix / "drive_c/Games", prefix / "drive_c/Battle.net Games"]
                for root in self.folder_candidates(roots):
                    if root not in claimed:
                        claimed.add(root)
                        game = self.record(root, root.name, str(root), "blizzard_build")
                        if game:
                            yield game
        # Explicit game/parent paths allow custom or external installs even
        # when no Wine uninstall registration survived.
        for root in self.folder_candidates(self.roots(())):
            if root not in claimed:
                claimed.add(root)
                game = self.record(root, root.name, str(root), "blizzard_build")
                if game:
                    yield game


class BottlesLibrary(MetadataLibrary):
    store = "bottles"

    def games(self):
        home = self.home()
        defaults = []
        if home:
            defaults = [self.context.env_path("XDG_DATA_HOME", home / ".local/share") / "bottles/bottles",
                        home / ".var/app/com.usebottles.bottles/data/bottles/bottles"]
        for root in self.roots(defaults):
            if self.context.is_cancelled():
                return
            # Explicit paths may point to a single bottle or its parent.
            try:
                if (root / "bottle.yml").is_file():
                    folders = (root,)
                elif root.is_dir():
                    folders = tuple(p for p in islice(root.iterdir(), MAX_RECORDS)
                                    if p.is_dir() and not p.is_symlink())
                else:
                    continue
            except OSError:
                self.context.warn("unreadable_root")
                continue
            for folder in folders:
                if self.context.is_cancelled():
                    return
                bottle = mapping(yaml_file(folder / "bottle.yml", self.context))
                # Bottles is not exclusively a game launcher. Only explicitly
                # registered programs in Gaming bottles are candidates.
                if string(bottle.get("Environment")).casefold() != "gaming":
                    continue
                for key, raw in islice(mapping(bottle.get("External_Programs")).items(), MAX_RECORDS):
                    if self.context.is_cancelled():
                        return
                    item = mapping(raw)
                    program = identity(item.get("id", key))
                    if not program:
                        continue
                    path = executable(item.get("path"), self.context, prefix=folder)
                    game = exact_record(opaque_id(self.store, folder.name, program), item.get("name"),
                                        path, self.store, "bottles_program", self.context)
                    if game:
                        yield game
