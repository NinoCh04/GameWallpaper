"""Additional local Windows store adapters. Never authenticate or launch software."""
import hashlib
import os
import re
from pathlib import Path, PureWindowsPath
from xml.etree import ElementTree

from discovery_context import DiscoveryContext
from xbox_metadata import gaming_root_paths, registered_packages

from game_libraries import (
    MAX_MANIFEST_BYTES, UNINSTALL_KEY, custom_games, game_record,
    registry_subkeys, is_helper_executable,
)


def hashed_id(store, value):
    return store + "-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


def existing_folders(paths, context=None):
    """Selected root and immediate children only. Stay within the resolved root."""
    seen = set()
    for raw in paths:
        if context is not None and context.is_cancelled():
            return
        try:
            root = Path(raw).resolve(strict=True)
            if not root.is_dir() or root == root.parent:
                if context is not None:
                    context.skip("invalid_location")
                continue
        except PermissionError:
            if context is not None:
                context.warn("access_denied")
                context.skip("unavailable_root")
            continue
        except (OSError, ValueError, RuntimeError):
            if context is not None:
                context.skip("unavailable_root")
            continue
        if root not in seen:
            seen.add(root)
            yield root
        if context is not None and context.max_scan_depth == 0:
            continue
        try:
            for child in sorted(root.iterdir()):
                if context is not None and context.is_cancelled():
                    return
                try:
                    path = child.resolve(strict=True)
                    if (not child.is_symlink() and path.parent == root and path.is_dir()
                            and path not in seen):
                        seen.add(path)
                        yield path
                except (OSError, ValueError, RuntimeError):
                    continue
        except OSError:
            if context is not None:
                context.warn("unreadable_root")
            continue


def program_folders(*names, context=None):
    context = context or DiscoveryContext()
    return [root / name for root in context.program_files_roots() for name in names]


def uninstall_records(context=None):
    return registry_subkeys(UNINSTALL_KEY, (
        "AppName", "GOGGameID", "DisplayName", "InstallLocation", "Publisher", "UninstallString",
    ), context)


def text_value(values, field):
    value = values.get(field)
    return value.strip() if isinstance(value, str) else ""


def folder_name(location):
    return Path(location).name if isinstance(location, (str, Path)) else ""


class UbisoftLibrary:
    store = "ubisoft"

    def __init__(self, additional_paths=(), auto_detect=True, entries=None, uninstall=None, context=None):
        self.context = context or DiscoveryContext()
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect
        self.entries = entries
        self.uninstall = uninstall

    def games(self):
        if self.auto_detect:
            names = {}
            rows = uninstall_records(self.context) if self.uninstall is None else self.uninstall
            for key, values in rows:
                match = re.fullmatch(r"Uplay Install ([0-9]{1,20})", key, re.IGNORECASE)
                if match:
                    names.setdefault(match[1], values)
            entries = (registry_subkeys(r"SOFTWARE\Ubisoft\Launcher\Installs", ("InstallDir",), self.context)
                       if self.entries is None else self.entries)
            seen = set()
            for gameid, values in entries:
                if not re.fullmatch(r"[0-9]{1,20}", gameid):
                    self.context.skip("invalid_identity")
                    continue
                location = values.get("InstallDir")
                name = text_value(names.get(gameid, {}), "DisplayName") or folder_name(location)
                game = game_record("ubisoft-" + gameid, name, location, "ubisoft",
                                   source="registry", context=self.context)
                if game:
                    seen.add(gameid)
                    yield game
            for gameid, values in names.items():
                if gameid not in seen:
                    game = game_record("ubisoft-" + gameid, values.get("DisplayName"),
                                       values.get("InstallLocation"), "ubisoft",
                                       source="uninstall_registry", confidence="inferred", context=self.context)
                    if game:
                        yield game
        yield from custom_games("ubisoft", self.additional_paths, self.context)


def valid_ea_folder(folder):
    try:
        return (Path(folder) / "__Installer" / "installerdata.xml").is_file()
    except (OSError, ValueError, TypeError):
        return False


def ea_metadata_games(paths, context=None):
    roots = context.roots_for("ea", selected=paths) if context is not None else paths
    for folder in existing_folders(roots, context):
        if valid_ea_folder(folder):
            game = game_record(hashed_id("ea-local", os.path.normcase(str(folder))),
                               folder.name, folder, "ea",
                               source="ea_installer", confidence="inferred", context=context)
            if game:
                yield game


class EALibrary:
    store = "ea"

    def __init__(self, additional_paths=(), auto_detect=True, entries=None, uninstall=None,
                 standard_paths=None, context=None):
        self.context = context or DiscoveryContext()
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect
        self.entries = entries
        self.uninstall = uninstall
        self.standard_paths = standard_paths

    def games(self):
        if self.auto_detect:
            entries = self.entries
            if entries is None:
                entries = (entry for key in (r"SOFTWARE\EA Games", r"SOFTWARE\Origin Games",
                                             r"SOFTWARE\Electronic Arts\EA Games")
                           for entry in registry_subkeys(key, ("Install Dir", "DisplayName"), self.context))
            for key, values in entries:
                location = values.get("Install Dir")
                name = text_value(values, "DisplayName") or key
                # EA-specific registry keys plus the installer marker distinguish games from clients.
                if not valid_ea_folder(location):
                    self.context.skip("missing_game_marker")
                    continue
                game = game_record(hashed_id("ea", key.casefold()), name, location, "ea",
                                   source="registry", context=self.context)
                if game:
                    yield game
            rows = uninstall_records(self.context) if self.uninstall is None else self.uninstall
            for key, values in rows:
                publisher = text_value(values, "Publisher").casefold()
                location = values.get("InstallLocation")
                if not (publisher.startswith("electronic arts") or publisher in {"ea", "ea games"}):
                    continue
                if not valid_ea_folder(location):
                    self.context.skip("missing_game_marker")
                    continue
                game = game_record(hashed_id("ea", key.casefold()), values.get("DisplayName"),
                                   location, "ea", source="uninstall_registry", confidence="inferred", context=self.context)
                if game:
                    yield game
            paths = program_folders("EA Games", "Origin Games", context=self.context) if self.standard_paths is None else self.standard_paths
            yield from ea_metadata_games(paths, self.context)
        yield from ea_metadata_games(self.additional_paths, self.context)
        yield from custom_games("ea", self.additional_paths, self.context)


def has_blizzard_build(folder):
    try:
        return (Path(folder) / ".build.info").is_file()
    except (OSError, TypeError, ValueError):
        return False


class BattleNetLibrary:
    store = "bnet"

    def __init__(self, additional_paths=(), auto_detect=True, uninstall=None, standard_paths=None, context=None):
        self.context = context or DiscoveryContext()
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect
        self.uninstall = uninstall
        self.standard_paths = standard_paths

    def games(self):
        roots = list(self.context.roots_for("bnet", selected=self.additional_paths))
        if self.auto_detect:
            rows = uninstall_records(self.context) if self.uninstall is None else self.uninstall
            for key, values in rows:
                name = text_value(values, "DisplayName")
                if name.casefold() in {"battle.net", "battle.net app", "battle.net desktop app",
                                       "blizzard app", "blizzard battle.net"}:
                    continue
                location = values.get("InstallLocation")
                publisher = text_value(values, "Publisher").casefold()
                command = text_value(values, "UninstallString")
                # Also support Activision titles registered with the Blizzard uninstaller.
                uid = re.search(r'(?:^|\s)--uid(?:=|\s+)"?([A-Za-z0-9_.-]+)', command, re.I)
                blizzard = "blizzard" in publisher or "blizzard uninstaller" in command.casefold()
                if not blizzard:
                    continue
                if not has_blizzard_build(location):
                    self.context.skip("missing_game_marker")
                    continue
                identifier = uid[1].casefold() if uid else key.casefold()
                game = game_record(hashed_id("bnet", identifier), name, location, "bnet",
                                   source="uninstall_registry", confidence="inferred", context=self.context)
                if game:
                    yield game
            if self.standard_paths is None:
                roots.extend(program_folders("Battle.net Games", context=self.context))
                roots.extend(self.context.program_files_roots())
            else:
                roots.extend(self.standard_paths)
        for folder in existing_folders(roots, self.context):
            if folder.name.casefold() in {"battle.net", "battle.net app", "battle.net desktop app", "blizzard app"}:
                continue
            if has_blizzard_build(folder):
                game = game_record(hashed_id("bnet-local", os.path.normcase(str(folder))),
                                   folder.name, folder, "bnet",
                                   source="blizzard_build", confidence="inferred", context=self.context)
                if game:
                    yield game
        yield from custom_games("bnet", self.additional_paths, self.context)


def xbox_default_paths(context=None):
    """Probe only local fixed/removable volumes, not shares or optical drives."""
    context = context or DiscoveryContext()
    roots = []
    for root in context.local_volume_roots():
        if context.is_cancelled():
            break
        roots.extend(gaming_root_paths(root, context))
        roots.append(root / "XboxGames")
    return list(dict.fromkeys(roots))


def read_game_xml(path, max_bytes=MAX_MANIFEST_BYTES, context=None):
    """Bounded XML parser; reject DTDs/entities (including UTF-16 input)."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(max_bytes + 1)
        if len(raw) > max_bytes:
            return None
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
        if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
            return None
        return ElementTree.fromstring(text)
    except PermissionError:
        if context is not None:
            context.warn("access_denied")
        return None
    except (OSError, UnicodeError, ValueError, ElementTree.ParseError):
        return None


def relative_executable(root, raw):
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        return None
    windows = PureWindowsPath(raw)
    if windows.drive or windows.root or ":" in raw or ".." in windows.parts or windows.suffix.casefold() != ".exe":
        return None
    try:
        path = (root / Path(*windows.parts)).resolve()
        return path if path.is_relative_to(root) else None
    except (OSError, ValueError, RuntimeError):
        return None


def xbox_game(folder, context, registration=None):
    """Read the exact GDK manifest; package registration alone is insufficient."""
    reason = "no_gdk_manifest"
    for content in (folder / "Content", folder):
        if context.is_cancelled():
            return None
        try:
            content = content.resolve()
            if not content.is_relative_to(folder):
                reason = "unsafe_location"
                continue
            manifest = content / "MicrosoftGame.config"
            if manifest.resolve(strict=True).parent != content:
                reason = "unsafe_location"
                continue
        except PermissionError:
            context.warn("access_denied")
            reason = "unreadable_manifest"
            continue
        except (OSError, ValueError, RuntimeError):
            continue
        config = read_game_xml(manifest, context.max_manifest_bytes, context=context)
        if config is None or config.tag != "Game":
            reason = "invalid_or_unreadable_manifest"
            continue
        identity = config.find("Identity")
        if identity is None or not identity.get("Name"):
            reason = "invalid_identity"
            continue
        if registration is not None and (
            identity.get("Name").casefold() != text_value(registration, "Name").casefold()
            or identity.get("Publisher", "").casefold() != text_value(registration, "Publisher").casefold()
        ):
            reason = "package_identity_mismatch"
            continue
        executables = []
        for item in config.findall("ExecutableList/Executable"):
            if item.get("IsDevOnly", "").casefold() in ("true", "1"):
                continue
            target = item.get("TargetDeviceFamily", "").casefold()
            if target and target not in ("pc", "desktop", "windows.desktop"):
                continue
            path = relative_executable(content, item.get("Name"))
            if path is not None and not is_helper_executable(path.name):
                executables.append(path)
        if not executables:
            reason = "no_launch_executable"
            continue
        visuals = config.find("ShellVisuals")
        name = visuals.get("DefaultDisplayName", "") if visuals is not None else ""
        if not name or name.casefold().startswith(("ms-resource:", "ms-resource://")):
            name = folder.parent.name if folder.name.casefold() == "content" else folder.name
        appid = hashed_id("xbox", identity.get("Name").casefold() + "|" +
                          identity.get("Publisher", "").casefold())
        game = game_record(appid, name, content, "xbox",
                           source="xbox_appx" if registration is not None else "xbox_gdk",
                           context=context)
        if game:
            # GDK executable names can be visible even when the file is encrypted.
            game["executables"] = tuple(executables)
            return game
        return None  # game_record already recorded the precise validation failure.
    context.skip(reason)
    return None


class XboxLibrary:
    store = "xbox"

    def __init__(self, additional_paths=(), auto_detect=True, standard_paths=None, context=None):
        self.context = context or DiscoveryContext()
        self.additional_paths = additional_paths
        self.auto_detect = auto_detect
        self.standard_paths = standard_paths

    def games(self):
        if self.context.is_cancelled():
            return
        roots = self.context.roots_for("xbox", selected=self.additional_paths)
        if self.auto_detect:
            defaults = xbox_default_paths(self.context) if self.standard_paths is None else self.standard_paths
            roots = self.context.roots_for("xbox", defaults=roots, selected=defaults)
        seen = set()
        # Prefer existing filesystem matches so previously detected installations
        # keep their content path and display name when also registered as AppX.
        for folder in existing_folders(roots, self.context):
            if self.context.is_cancelled():
                return
            game = xbox_game(folder, self.context)
            if game:
                if game["appid"] in seen:
                    self.context.duplicate()
                else:
                    seen.add(game["appid"])
                    yield game

        # Explicit standard_paths override automatic sources (also useful for
        # deterministic tests). Registered locations are inspected directly,
        # never listed recursively or treated as games without a GDK manifest.
        if not self.auto_detect or self.standard_paths is not None:
            return
        for registration in registered_packages(self.context):
            if self.context.is_cancelled():
                return
            if not isinstance(registration, dict):
                self.context.skip("invalid_package_registration")
                continue
            if not text_value(registration, "Name") or not text_value(registration, "Publisher"):
                self.context.skip("invalid_package_registration")
                continue
            location = text_value(registration, "InstallLocation")
            try:
                folder = Path(location)
                if not folder.is_absolute() or folder.drive.startswith("\\"):
                    self.context.skip("invalid_location")
                    continue
                folder = folder.resolve(strict=True)
                if folder == folder.parent or not folder.is_dir():
                    self.context.skip("invalid_location")
                    continue
            except PermissionError:
                self.context.warn("access_denied")
                self.context.skip("unavailable_installation")
                continue
            except (OSError, ValueError, RuntimeError):
                self.context.skip("unavailable_installation")
                continue
            game = xbox_game(folder, self.context, registration)
            if game:
                if game["appid"] in seen:
                    self.context.duplicate()
                else:
                    seen.add(game["appid"])
                    yield game


class ManualLibrary:
    store = "manual"

    def __init__(self, entries=(), context=None):
        self.context = context or DiscoveryContext()
        self.entries = entries

    def games(self):
        for entry in self.entries:
            try:
                raw = Path(entry["executable"])
                if not raw.is_absolute() or raw.suffix.casefold() != ".exe" or not raw.is_file():
                    self.context.skip("unavailable_executable")
                    continue
                path = raw.resolve(strict=True)
                game = game_record(hashed_id("manual", os.path.normcase(str(path))),
                                   entry["name"], path.parent, "manual", source="manual_executable",
                                   confidence="manual", context=self.context)
                if game:
                    game["executable"] = path
                    yield game
            except (OSError, TypeError, KeyError, ValueError, RuntimeError):
                self.context.skip("invalid_manual_registration")
                continue
