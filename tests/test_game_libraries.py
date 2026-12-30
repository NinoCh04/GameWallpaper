import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch

from game_detector import GameDetector
from game_libraries import SteamLibrary, EpicLibrary, GogLibrary, valid_game_id, gog_registry_entries, epic_registry_entries, epic_id, custom_games, UNINSTALL_KEY, DISCOVERY_STORES
from wallpaper_session import WallpaperSession


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifests = self.root / "manifests"
        self.manifests.mkdir()
        self.epic_game = self.root / "epic" / "Game"
        self.epic_game.mkdir(parents=True)
        self.epic = EpicLibrary(self.manifests, entries=[])

    def manifest(self, file, **overrides):
        data = {"AppName": "stable-id", "DisplayName": "Example Epic",
                "InstallLocation": str(self.epic_game), "LaunchExecutable": "game.exe"}
        (self.manifests / file).write_text(json.dumps({**data, **overrides}), encoding="utf-8-sig")

    def test_epic_ignores_invalid_dlc_incomplete_and_missing_installations(self):
        self.manifest("valid.item")
        self.manifest("dlc.item", AppName="dlc", MainGameAppName="stable-id")
        self.manifest("partial.item", AppName="partial", bIsIncompleteInstall=True)
        self.manifest("missing.item", AppName="missing", InstallLocation=str(self.root / "missing"))
        self.manifest("relative.item", AppName="relative", InstallLocation=".")
        self.manifest("nonlaunchable.item", AppName="nonlaunchable", LaunchExecutable="")
        self.manifest("badpath.item", AppName="badpath", InstallLocation=["invalid"])
        (self.manifests / "invalid.item").write_text("{")
        games = list(self.epic.games())
        self.assertEqual(len(games), 1)
        self.assertTrue(valid_game_id(games[0]["appid"]))
        self.assertEqual(games[0]["store"], "epic")
        self.assertTrue(games[0]["appid"].startswith("epic-"))
        self.assertEqual(games[0]["path"], self.epic_game.resolve())
        old = games[0]["appid"]
        moved = self.root / "moved"
        moved.mkdir()
        self.manifest("valid.item", DisplayName="Renamed", InstallLocation=str(moved))
        self.assertEqual(list(self.epic.games())[0]["appid"], old)

    def test_gog_dedup_and_numeric_id_collision_with_steam(self):
        steam = self.root / "Steam"
        apps = steam / "steamapps"
        (apps / "common" / "Demo").mkdir(parents=True)
        (apps / "appmanifest_42.acf").write_text('"appid" "42" "name" "Demo" "installdir" "Demo"')
        (apps / "appmanifest_431960.acf").write_text('"appid" "431960" "name" "WE" "installdir" "Demo"')
        gog_path = self.root / "GOG game"
        gog_path.mkdir()
        registry = [("42", "GOG demo", str(gog_path)), ("42", "Duplicate", str(gog_path)),
                    ("../42", "Invalid", str(gog_path)), ("43", "Gone", str(self.root / "gone"))]
        self.manifest("valid.item")
        detector = GameDetector(steam, [SteamLibrary(steam, GameDetector.EXCLUDED_APP_IDS),
                                       self.epic, GogLibrary(registry, uninstall_entries=[])])
        self.assertEqual(len(detector.games), 3)
        self.assertEqual({g["store"] for g in detector.games}, {"steam", "epic", "gog"})
        self.assertIn("42", {g["appid"] for g in detector.games})
        self.assertIn("gog-42", {g["appid"] for g in detector.games})

    def test_gog_registry_reads_both_views_and_continues_after_missing_key(self):
        registry = Mock()
        registry.HKEY_LOCAL_MACHINE = 1
        registry.HKEY_CURRENT_USER = 2
        registry.KEY_READ = 4
        registry.KEY_WOW64_32KEY = 8
        registry.KEY_WOW64_64KEY = 16
        registry_root, registry_key = MagicMock(), MagicMock()
        registry_root.__enter__.return_value = registry_root
        registry_key.__enter__.return_value = registry_key

        def open_key(parent, name, reserved, access):
            if parent == registry.HKEY_LOCAL_MACHINE and access == 12:
                return registry_root
            if parent is registry_root:
                if name == "42":
                    return registry_key
                raise FileNotFoundError()
            raise FileNotFoundError()

        registry.OpenKey.side_effect = open_key
        registry.QueryInfoKey.return_value = (2, 0, 0)
        registry.EnumKey.side_effect = ["broken", "42"]
        registry.QueryValueEx.side_effect = [("GOG title", 1), (str(self.epic_game), 1)]
        with patch.dict("sys.modules", {"winreg": registry}):
            self.assertEqual(list(gog_registry_entries()), [("42", "GOG title", str(self.epic_game))])
        for hive in (1, 2):
            for view in (12, 20):
                registry.OpenKey.assert_any_call(hive, r"SOFTWARE\GOG.com\Games", 0, view)

    def test_process_matching_no_launchers_or_similar_prefixes(self):
        self.manifest("valid.item")
        gog_path = self.root / "GOG game"
        gog_path.mkdir()
        detector = GameDetector(self.root / "no-steam",
                                [self.epic, GogLibrary([("42", "GOG demo", str(gog_path))], uninstall_entries=[])])
        def proc(path):
            return Mock(info={"exe": str(path) if path else None})
        with patch("game_detector.psutil.process_iter", return_value=[
            proc(self.epic_game / "bin" / "game.exe"),
            proc(self.epic_game / "game.exe"),
            proc(gog_path / "game.exe"),
            proc(self.root / "EpicGamesLauncher.exe"), proc(None),
        ]):
            self.assertEqual({g["store"] for g in detector.detect_games()}, {"epic", "gog"})
        with patch("game_detector.psutil.process_iter", return_value=[
            proc(self.epic_game.with_name("GameOther") / "game.exe"),
            proc(gog_path / "unins000.exe"),
        ]):
            self.assertEqual(detector.detect_games(), [])

    def test_native_or_engine_session_applies_and_restores_gog_wallpaper(self):
        gog_path = self.root / "game"
        gog_path.mkdir()
        detector = GameDetector(libraries=[GogLibrary([("42", "GOG demo", str(gog_path))], uninstall_entries=[])])
        original = self.root / "original.jpg"
        assigned = self.root / "assigned.jpg"
        original.touch()
        assigned.touch()
        engine = Mock()
        engine.get_wallpaper.return_value = str(original)
        engine.supports_wallpaper.return_value = True
        session = WallpaperSession(detector, engine, self.root)
        with patch("game_detector.psutil.process_iter", return_value=[Mock(info={"exe": str(gog_path / "game.exe")})]):
            session.tick({"gog-42": str(assigned), "42": str(original)})
            engine.set_wallpaper.assert_called_once_with(assigned.resolve())
        with patch("game_detector.psutil.process_iter", return_value=[]):
            session.tick({"gog-42": str(assigned)})
            engine.restore_wallpaper.assert_called_once_with(str(original))

    def test_one_unavailable_adapter_does_not_block_others(self):
        self.manifest("valid.item")
        broken = Mock()
        broken.games.side_effect = PermissionError()
        detector = GameDetector(libraries=[broken, self.epic])
        self.assertEqual(len(detector.games), 1)

    def test_game_ids_safe_for_cache_filenames(self):
        for value in ("../42", "epic-../file", "gog-42/other", "１２３", "gog-"):
            self.assertFalse(valid_game_id(value))
        self.assertTrue(valid_game_id("gog-42"))

    def test_epic_registry_only_and_manifest_preferred(self):
        values = {"DisplayName": "Firestone – Idle Clicker Online RPG",
                  "InstallLocation": str(self.epic_game)}
        fallback = EpicLibrary(self.manifests, entries=[
            ("Unrelated", values), ("EpicGames-Firestone", values),
            ("EpicGames-Firestone", values),
            ("EpicGames-Missing", {**values, "InstallLocation": str(self.root / "missing")})
        ])
        detector = GameDetector(libraries=[fallback])
        self.assertEqual(len(detector.games), 1)
        self.assertEqual(detector.games[0]["appid"], epic_id("Firestone"))
        self.manifest("valid.item")
        self.assertEqual(len(detector.load_games()), 1)
        self.assertEqual(detector.load_games()[0]["appid"], epic_id("stable-id"))

    def test_uninstall_registry_exact_path_and_views(self):
        registry = Mock()
        registry.HKEY_CURRENT_USER = 1
        registry.HKEY_LOCAL_MACHINE = 2
        registry.KEY_READ = 4
        registry.KEY_WOW64_32KEY = 8
        registry.KEY_WOW64_64KEY = 16
        parent, child = MagicMock(), MagicMock()
        parent.__enter__.return_value = parent
        child.__enter__.return_value = child
        def open_key(hive, name, reserved, access):
            if hive == 1 and name == UNINSTALL_KEY and access == 12:
                return parent
            if hive is parent and name == "EpicGames-Firestone":
                return child
            raise FileNotFoundError()
        registry.OpenKey.side_effect = open_key
        registry.QueryInfoKey.return_value = (1, 0, 0)
        registry.EnumKey.return_value = "EpicGames-Firestone"
        def query(key, field):
            data = {"DisplayName": "Firestone", "InstallLocation": str(self.epic_game)}
            if field not in data:
                raise FileNotFoundError()
            return data[field], 1
        registry.QueryValueEx.side_effect = query
        with patch.dict("sys.modules", {"winreg": registry}):
            entries = list(epic_registry_entries())
        self.assertEqual(UNINSTALL_KEY, r"Software\Microsoft\Windows\CurrentVersion\Uninstall")
        self.assertEqual(entries[0][0], "EpicGames-Firestone")
        self.assertEqual(entries[0][1]["DisplayName"], "Firestone")
        for hive in (1, 2):
            for view in (12, 20):
                registry.OpenKey.assert_any_call(hive, UNINSTALL_KEY, 0, view)

    def test_custom_path_conservative_and_exact_process_match(self):
        root = self.root / "custom"
        one = root / "One"
        two = root / "Two"
        deep = root / "Nested" / "Game"
        for folder in (one, two, deep):
            folder.mkdir(parents=True)
            (folder / "main.exe").touch()
        (one / "unins000.exe").touch()
        (two / "second.exe").touch()
        adapter = EpicLibrary(self.manifests, additional_paths=[str(root)], auto_detect=False)
        detector = GameDetector(libraries=[adapter])
        self.assertEqual(len(detector.games), 1)
        game = detector.games[0]
        self.assertTrue(valid_game_id(game["appid"]))
        self.assertEqual(game["path"], one.resolve())
        self.assertEqual(detector.load_games()[0]["appid"], game["appid"])
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"exe": str(one / "another.exe")})]):
            self.assertEqual(detector.detect_games(), [])
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"exe": str(one / "main.exe")})]):
            self.assertEqual(detector.detect_games(), [game])

    def test_gog_offline_metadata_and_registry_numeric_id(self):
        (self.epic_game / "goggame-42.info").write_text(json.dumps({"gameId": "42", "name": "Offline game"}))
        adapter = GogLibrary(entries=[], uninstall_entries=[], additional_paths=[str(self.epic_game)])
        self.assertEqual(list(adapter.games())[0]["appid"], "gog-42")
        adapter = GogLibrary(entries=[], uninstall_entries=[("anything", {
            "GOGGameID": 42, "DisplayName": "GOG game", "InstallLocation": str(self.epic_game)})],
            additional_paths=[str(self.epic_game)])
        detector = GameDetector(libraries=[adapter])
        self.assertEqual(len(detector.games), 1)
        self.assertEqual(detector.games[0]["appid"], "gog-42")

    def test_steam_additional_root_when_auto_disabled(self):
        steam = self.root / "Steam"
        apps = steam / "steamapps"
        (apps / "common" / "Demo").mkdir(parents=True)
        (apps / "appmanifest_42.acf").write_text('"appid" "42" "name" "Demo" "installdir" "Demo"')
        detector = GameDetector(steam_path=self.root / "absent", preferences={
            **{store: {"auto_detect": False} for store in DISCOVERY_STORES},
            "steam": {"auto_detect": False, "additional_paths": [str(apps)]}
        })
        self.assertEqual([g["appid"] for g in detector.games], ["42"])
