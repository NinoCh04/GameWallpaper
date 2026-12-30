"""Portable integration fixtures for real-world launcher location variants."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from PIL import Image

from app_config import load_config, write_config
from discovery_context import DiscoveryContext
from game_artwork import GameArtworkManager
from game_detector import GameDetector
from game_libraries import DISCOVERY_STORES, EpicLibrary, SteamLibrary, default_steam_path
from other_libraries import EALibrary
from steam_artwork import source_candidates
from workshop import library_paths, find_installed_wallpaper


class DiscoveryPortabilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def folder(self, relative):
        path = self.root / relative
        path.mkdir(parents=True, exist_ok=True)
        return path.resolve()

    def steam_game(self, library, appid="42", name="Game"):
        common = library / "steamapps" / "common" / name
        common.mkdir(parents=True, exist_ok=True)
        (library / "steamapps" / f"appmanifest_{appid}.acf").write_text(
            f'"appid" "{appid}" "name" "{name}" "installdir" "{name}"', encoding="utf-8")
        return common

    def test_relocated_system_volume_with_missing_program_paths(self):
        volume = self.folder("Alternate system volume")
        steam = self.folder("Alternate system volume/Program Files (x86)/Steam")
        game = self.steam_game(steam)
        manifests = self.folder("Alternate system volume/ProgramData/Epic/EpicGamesLauncher/Data/Manifests")
        epic_game = self.folder("Games on another volume/Epic")
        (manifests / "demo.item").write_text(json.dumps({
            "AppName": "demo", "DisplayName": "Epic demo",
            "InstallLocation": str(epic_game), "LaunchExecutable": "game.exe",
        }), encoding="utf-8")
        context = DiscoveryContext(environment={"SystemDrive": str(volume)}, registry_reader=lambda *args: [])
        with patch.dict("sys.modules", {"winreg": None}):
            self.assertEqual(default_steam_path(context), steam)
            settings = {store: {"auto_detect": store in ("steam", "epic")} for store in DISCOVERY_STORES}
            detector = GameDetector(preferences=settings, context=context)
        self.assertEqual({game["store"]: game["path"] for game in detector.games},
                         {"steam": game, "epic": epic_game})

    @unittest.skipUnless(os.name == "nt", "Windows drive-letter semantics")
    def test_windows_drive_letter_fallback_never_assumes_c(self):
        context = DiscoveryContext(environment={"SystemDrive": "D:"})
        self.assertEqual(context.program_data_root(), Path("D:/ProgramData"))
        self.assertEqual(context.program_files_roots(),
                         (Path("D:/Program Files (x86)"), Path("D:/Program Files")))

    def test_registered_steam_location_precedes_environment_fallback(self):
        registered = self.folder("User profile/Customized client")
        program = self.folder("Program Files")
        fallback = self.folder("Program Files/Steam")
        registry = Mock(HKEY_CURRENT_USER=1, HKEY_LOCAL_MACHINE=2, KEY_READ=4,
                        KEY_WOW64_32KEY=8, KEY_WOW64_64KEY=16)
        key = MagicMock()
        key.__enter__.return_value = key
        def open_key(hive, path, reserved, flags):
            if hive == 1 and flags == 20:
                return key
            raise FileNotFoundError()
        registry.OpenKey.side_effect = open_key
        registry.QueryValueEx.return_value = (str(registered), 1)
        context = DiscoveryContext(environment={"ProgramFiles": str(program)})
        with patch.dict("sys.modules", {"winreg": registry}):
            self.assertEqual(default_steam_path(context), registered)
        self.assertNotEqual(registered, fallback)
        registry.QueryValueEx.assert_called_once_with(key, "SteamPath")

    def test_multiple_steam_libraries_and_relative_vdf_path_ignored(self):
        primary = self.folder("Steam")
        second = self.folder("Other disk/SteamLibrary")
        offline = self.root / "Disconnected"
        first_game = self.steam_game(primary, "42", "First")
        second_game = self.steam_game(second, "43", "Second")
        escaped = str(second).replace("\\", "\\\\")
        (primary / "steamapps/libraryfolders.vdf").write_text(
            f'"libraryfolders" {{ "1" {{ "path" "{escaped}" }} "2" {{ "path" "relative" }} }}',
            encoding="utf-8")
        detector = GameDetector(steam_path=primary, libraries=[
            SteamLibrary(primary, additional_paths=[second, offline], context=DiscoveryContext(environment={}))
        ])
        self.assertEqual({g["path"] for g in detector.games}, {first_game, second_game})
        self.assertEqual(detector.discovery_reports[0].skipped["invalid_location"], 1)
        self.assertEqual(detector.discovery_reports[0].skipped["unavailable_root"], 1)

    def test_offline_root_persists_and_association_survives_reconnect(self):
        offline = self.root / "Portable disk" / "SteamLibrary"
        config_path = self.root / "config.json"
        config = load_config(config_path)
        config["game_libraries"] = {store: {"auto_detect": False, "additional_paths": []}
                                    for store in DISCOVERY_STORES}
        config["game_libraries"]["steam"]["additional_paths"] = [str(offline)]
        config["games"]["42"] = "wallpaper.jpg"
        write_config(config_path, config)
        restored = load_config(config_path)
        with patch.dict("sys.modules", {"winreg": None}):
            detector = GameDetector(preferences=restored["game_libraries"], context=DiscoveryContext(environment={}))
            self.assertEqual(detector.games, [])
            self.assertEqual(restored["game_libraries"]["steam"]["additional_paths"], [str(offline)])
            game = self.steam_game(offline)
            refreshed = GameDetector(preferences=restored["game_libraries"], context=DiscoveryContext(environment={}))
        self.assertEqual(refreshed.games[0]["path"], game)
        self.assertEqual(restored["games"]["42"], "wallpaper.jpg")

    def test_no_client_root_does_not_break_other_stores_or_local_artwork(self):
        context = DiscoveryContext(environment={}, registry_reader=lambda *args: [])
        root = self.folder("Independent Epic folder")
        (root / "game.exe").touch()
        with patch.dict("sys.modules", {"winreg": None}):
            self.assertIsNone(default_steam_path(context))
        self.assertIsNone(EpicLibrary(context=context).manifests)
        self.assertEqual(list(SteamLibrary(None, context=context).games()), [])
        games = list(EpicLibrary(context=context, auto_detect=False, additional_paths=[root]).games())
        self.assertEqual(len(games), 1)
        self.assertIsNone(GameArtworkManager(None, self.root / "cache").steam_path)
        cover = self.root / "cover.png"
        Image.new("RGB", (400, 600)).save(cover)
        self.assertEqual(source_candidates(None, "42", cover), [cover])
        self.assertEqual(library_paths(None), [])
        self.assertIsNone(find_installed_wallpaper(None, "42"))

    def test_steam_manifest_limit_does_not_discard_valid_games(self):
        steam = self.folder("Steam")
        self.steam_game(steam, "42")
        (steam / "steamapps/appmanifest_43.acf").write_bytes(b"x" * 257)
        (steam / "steamapps/libraryfolders.vdf").write_bytes(b"x" * 257)
        context = DiscoveryContext(max_manifest_bytes=256)
        detector = GameDetector(steam_path=steam, libraries=[SteamLibrary(steam, context=context)])
        self.assertEqual([game["appid"] for game in detector.games], ["42"])
        self.assertEqual(detector.discovery_reports[0].skipped["oversized_manifest"], 2)

    def test_zero_scan_depth_only_checks_selected_folder_for_generic_and_ea(self):
        root = self.folder("Library")
        child = self.folder("Library/Child")
        (child / "game.exe").touch()
        (child / "__Installer").mkdir()
        (child / "__Installer/installerdata.xml").touch()
        shallow = DiscoveryContext(max_scan_depth=0)
        normal = DiscoveryContext(max_scan_depth=1)
        self.assertEqual(list(EpicLibrary(auto_detect=False, additional_paths=[root], context=shallow).games()), [])
        self.assertEqual(len(list(EpicLibrary(auto_detect=False, additional_paths=[root], context=normal).games())), 1)
        self.assertEqual(list(EALibrary(auto_detect=False, additional_paths=[root], context=shallow).games()), [])
        self.assertTrue(list(EALibrary(auto_detect=False, additional_paths=[root], context=normal).games()))


if __name__ == "__main__":
    unittest.main()
