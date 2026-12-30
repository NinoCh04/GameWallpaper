"""Detect running installed games from independent library adapters."""
from pathlib import Path
from contextlib import nullcontext

from discovery_context import DiscoveryContext
from discovery_diagnostics import DiscoveryReport

import psutil

from app_logging import LOGGER
from game_libraries import SteamLibrary, EpicLibrary, GogLibrary, default_steam_path, is_helper_executable, STORES
from app_config import normalize_library_settings, normalize_manual_games
from other_libraries import UbisoftLibrary, EALibrary, BattleNetLibrary, XboxLibrary, ManualLibrary, uninstall_records


class GameDetector:
    EXCLUDED_APP_IDS = {"431960", "228980", "231350"}

    def __init__(self, steam_path=None, libraries=None, preferences=None, manual_games=None, context=None):
        self.discovery_context = context or DiscoveryContext()
        self.steam_path = Path(steam_path) if steam_path is not None else default_steam_path(self.discovery_context)
        settings = normalize_library_settings(preferences)
        self._shared_registry_report = None
        if libraries is not None:
            self.libraries = tuple(libraries)
        else:
            # Enumerate uninstall metadata once per refresh, not once per launcher.
            uninstall = []
            if any(settings[store]["auto_detect"] for store in ("epic", "gog", "ubisoft", "ea", "bnet")):
                self._shared_registry_report = DiscoveryReport("shared_uninstall_registry", True)
                with self.discovery_context.reporting(self._shared_registry_report):
                    try:
                        if not self.discovery_context.is_cancelled():
                            uninstall = list(uninstall_records(self.discovery_context))
                            self._shared_registry_report.records_read = len(uninstall)
                    except (OSError, ValueError, RuntimeError, TypeError, KeyError):
                        self._shared_registry_report.status = "failed"
                        self._shared_registry_report.warn("registry_query_failed")
                if self._shared_registry_report.status == "ok" and self._shared_registry_report.warnings:
                    self._shared_registry_report.status = "partial"
                self._shared_registry_report.log_summary(LOGGER)
            self.libraries = (
                SteamLibrary(self.steam_path, self.EXCLUDED_APP_IDS, context=self.discovery_context, **settings["steam"]),
                EpicLibrary(entries=uninstall, context=self.discovery_context, **settings["epic"]),
                GogLibrary(uninstall_entries=uninstall, context=self.discovery_context, **settings["gog"]),
                UbisoftLibrary(uninstall=uninstall, context=self.discovery_context, **settings["ubisoft"]),
                EALibrary(uninstall=uninstall, context=self.discovery_context, **settings["ea"]),
                BattleNetLibrary(uninstall=uninstall, context=self.discovery_context, **settings["bnet"]),
                XboxLibrary(context=self.discovery_context, **settings["xbox"]),
                ManualLibrary(normalize_manual_games(manual_games), context=self.discovery_context),
            )
        self.games = self.load_games()

    def load_games(self):
        games = {}
        paths = set()
        reports = []
        if self._shared_registry_report is not None:
            reports.append(self._shared_registry_report)
        for library in self.libraries:
            store = getattr(type(library), "store", "unknown")
            if not isinstance(store, str) or store not in STORES:
                store = "unknown"
            automatic = getattr(library, "auto_detect", None)
            report = DiscoveryReport(store, automatic if isinstance(automatic, bool) else None)
            context = getattr(library, "context", None)
            scope = context.reporting(report) if isinstance(context, DiscoveryContext) else nullcontext()
            with scope:
                try:
                    cancelled = isinstance(context, DiscoveryContext) and context.is_cancelled()
                    for game in (() if cancelled else library.games()):
                        if isinstance(context, DiscoveryContext) and context.is_cancelled():
                            break
                        key = (game["store"], game.get("executable") if game["store"] == "manual" else game["path"])
                        if key in paths or game["appid"] in games:
                            report.duplicates += 1
                            continue
                        games[game["appid"]] = game
                        paths.add(key)
                        report.accept(game)
                except (OSError, ValueError, RuntimeError, TypeError, KeyError):
                    report.status = "failed"
                    report.warn("adapter_failed")
                    LOGGER.warning("Game library unavailable: %s", store)
            if report.status == "ok" and report.warnings:
                report.status = "partial"
            reports.append(report)
            report.log_summary(LOGGER)
        self.discovery_reports = tuple(reports)
        return list(games.values())

    def detect_games(self):
        detected = {}
        # Exact executable entries can coexist with directory-based store records.
        # For nested directories use only the deepest match; equally specific
        # cross-store records remain available to the session's association logic.
        games = sorted(self.games, key=lambda g: (-len(g["path"].parts), g["appid"]))
        for process in psutil.process_iter(["name", "exe"]):
            try:
                executable = process.info["exe"]
                if not executable:
                    continue
                path = Path(executable).resolve()
                helper = is_helper_executable(path.name)
                deepest = None
                for game in games:
                    if helper and game["store"] != "manual":
                        continue
                    if "executable" in game or "executables" in game:
                        candidates = game.get("executables", (game.get("executable"),))
                        if path in candidates:
                            detected[game["appid"]] = game
                    elif path.is_relative_to(game["path"]):
                        depth = len(game["path"].parts)
                        if deepest is None or depth == deepest:
                            deepest = depth
                            detected[game["appid"]] = game
            except (psutil.Error, OSError, ValueError, RuntimeError):
                continue
        return list(detected.values())
