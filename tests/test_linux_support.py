"""Portable fixtures for Linux discovery and the opt-in Wayland backend."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from app_config import default_config, state_directory, normalize_manual_games
from discovery_context import DiscoveryContext
from game_detector import GameDetector
from linux_processes import process_executables
from linux_wallpaper import AwwwWallpaper, parse_outputs
from platform_support import linux_steam_roots
from wallpaper_images import Monitor
from wallpaper_session import WallpaperSession


class LinuxDiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def install(self, root, appid, title):
        steamapps = root / "steamapps"
        game = steamapps / "common" / title
        game.mkdir(parents=True)
        (steamapps / f"appmanifest_{appid}.acf").write_text(
            f'"AppState" {{ "appid" "{appid}" "name" "{title}" "installdir" "{title}" }}')
        return game

    def test_native_flatpak_external_libraries_and_runtime_exclusion(self):
        native = self.root / ".local/share/Steam"
        flatpak = self.root / ".var/app/com.valvesoftware.Steam/data/Steam"
        disk = self.root / "external"
        first = self.install(native, "123", "Native Game")
        self.install(flatpak, "456", "Flatpak Game")
        self.install(disk, "789", "External Game")
        self.install(native, "987", "Proton Experimental")
        (flatpak / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders" {{ "1" {{ "path" "{disk}" }} }}')
        context = DiscoveryContext(platform="linux", environment={"HOME": str(self.root)})
        with patch("game_detector.uninstall_records") as registry:
            detector = GameDetector(context=context)
            registry.assert_not_called()
        self.assertEqual({game["appid"] for game in detector.games}, {"123", "456", "789"})
        self.assertEqual([report.store for report in detector.discovery_reports], ["steam", "epic", "gog", "amazon", "ea", "ubisoft", "bnet", "lutris", "bottles", "manual"])
        executable = first / "game"
        executable.touch()
        with patch("game_detector.psutil.process_iter", return_value=[Mock(info={"exe": str(executable)})]):
            self.assertEqual([game["appid"] for game in detector.detect_games()], ["123"])

    def test_xdg_default_and_manual_path(self):
        with patch("app_config.is_linux", return_value=True), patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root), "XDG_CURRENT_DESKTOP": ""}):
            self.assertEqual(state_directory(), self.root / "gamewallpaper")
            self.assertEqual(default_config()["wallpaper_backend"], "swaybg")
            self.assertIsNone(default_config()["linux_monitor"])
        path = self.root / "native"
        path.touch()
        self.assertEqual(len(normalize_manual_games([{"name": "Native", "executable": str(path)}], "linux")), 1)
        self.assertEqual(normalize_manual_games([{"name": "Native", "executable": str(path)}], "win32"), [])

    def test_proton_path_and_helper_do_not_guess_by_appid(self):
        game = self.root / "Game.exe"
        game.touch()
        loader = self.root / "wine64-preloader"
        process = Mock(info={"name": "Game.exe"})
        process.cmdline.return_value = [str(game)]
        self.assertEqual(process_executables(process, str(loader)), (game,))
        process.cmdline.return_value = ["wine64"]
        process.memory_maps.return_value = [Mock(perms="r-xp", path=str(game))]
        self.assertEqual(process_executables(process, str(loader)), (game,))
        process.info["name"] = "Helper.exe"
        self.assertEqual(process_executables(process, str(loader)), ())
        process.environ.assert_not_called()


    def test_virtual_drive_matches_mapped_game_with_renamed_process(self):
        library = self.root / ".local/share/Steam"
        folder = self.install(library, "123", "Fishing Game")
        executable = folder / "Nested Folder" / "Game.exe"
        executable.parent.mkdir()
        executable.touch()
        helper = folder / "UnityCrashHandler64.exe"
        helper.touch()
        other = self.root / "other" / "Game.exe"
        other.parent.mkdir()
        other.touch()
        loader = self.root / "wine64-preloader"
        def wine(name, arg, *paths):
            p = Mock(info={"name": name, "exe": str(loader)})
            p.cmdline.return_value = [arg]
            p.memory_maps.return_value = [Mock(perms="r--p", path=str(path)) for path in paths]
            return p
        process = wine("Unity Main Thre", r"S:\steamapps\common\Fishing Game\Nested Folder\Game.exe",
                       executable, other)
        crash = wine("UnityCrashHandl", r"S:\steamapps\common\Fishing Game\UnityCrashHandler64.exe", helper)
        # Multiple memory regions for the same file are not multiple candidates.
        process.memory_maps.return_value.append(Mock(perms="r-xp", path=str(executable)))
        self.assertEqual(process_executables(process, str(loader)), (executable,))
        detector = GameDetector(context=DiscoveryContext(platform="linux", environment={"HOME": str(self.root)}))
        with patch("game_detector.psutil.process_iter", return_value=[process, crash]):
            self.assertEqual([game["appid"] for game in detector.detect_games()], ["123"])
        with patch("game_detector.psutil.process_iter", return_value=[crash]):
            self.assertEqual(detector.detect_games(), [])
        process.environ.assert_not_called()

    def test_virtual_drive_ambiguous_suffix_is_not_accepted(self):
        first = self.root / "a" / "Game" / "Main.exe"
        second = self.root / "b" / "Game" / "Main.exe"
        for path in (first, second):
            path.parent.mkdir(parents=True)
            path.touch()
        process = Mock(info={"name": "Renamed"})
        process.cmdline.return_value = [r"D:\Game\Main.exe"]
        process.memory_maps.return_value = [Mock(perms="r-xp", path=str(path)) for path in (first, second)]
        self.assertEqual(process_executables(process, str(self.root / "wine-preloader")), ())
        process.cmdline.return_value = [r"D:\Other\Main.exe"]
        self.assertEqual(process_executables(process, str(self.root / "wine-preloader")), ())
        process.cmdline.return_value = [r"D:\Main.exe"]
        process.memory_maps.return_value = [Mock(perms="r--p", path=str(first))]
        self.assertEqual(process_executables(process, str(self.root / "wine-preloader")), ())


class AwwwTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.images = {}
        for name, color in (("original", "blue"), ("other", "green"), ("game", "red"), ("next", "black")):
            path = self.root / f"{name}.png"
            Image.new("RGB", (4, 4), color).save(path)
            self.images[name] = str(path)
        self.visible = {"HDMI-A-1": self.images["original"], "DP-3": self.images["other"]}
        self.commands = []
        self.failure = None
        self.backend = AwwwWallpaper("HDMI-A-1", self.root, executable="awww", runner=self.run_cli,
                                     screens=lambda: {"HDMI-A-1": Monitor("HDMI-A-1", 0, 0, 1080, 1920),
                                                      "DP-3": Monitor("DP-3", 1080, 0, 3440, 1440)})
    def run_cli(self, command):
        self.commands.append(command)
        if command[1] == "query":
            return json.dumps({"": [{"name": name, "width": 1920, "height": 1080,
                                     "displaying": {"image": path}} for name, path in self.visible.items()]})
        self.assertEqual(command[1:6], ["img", "--outputs", "HDMI-A-1", "--transition-type", "none"])
        if self.failure == command[-1]:
            raise OSError("test failure")
        self.visible["HDMI-A-1"] = command[-1]
        return ""

    def test_selection_and_restore(self):
        monitors = self.backend.available_monitors()
        self.assertEqual((monitors[0].width, monitors[0].height), (1080, 1920))
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        self.assertEqual(self.visible["HDMI-A-1"], self.images["game"])
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.visible, {"HDMI-A-1": original, "DP-3": self.images["other"]})

    def test_external_change_not_overridden(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        self.visible["HDMI-A-1"] = self.images["other"]
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.visible["HDMI-A-1"], self.images["other"])

    def test_failed_second_switch_can_restore_first(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        self.failure = self.images["next"]
        with self.assertRaises(OSError):
            self.backend.set_wallpaper(self.images["next"])
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.visible["HDMI-A-1"], original)

    def test_deleted_original_uses_backup(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        Path(original).unlink()
        self.backend.restore_wallpaper(original)
        backup = Path(self.visible["HDMI-A-1"])
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.parent, self.root / "awww-wallpaper")

    def restarted(self):
        return AwwwWallpaper("HDMI-A-1", self.root, executable="awww", runner=self.run_cli,
                             screens=self.backend.screens)

    def test_crash_recovery_and_original_backup(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        Path(original).unlink()
        restarted = self.restarted()
        restarted.recover_interrupted()
        self.assertTrue(Path(self.visible["HDMI-A-1"]).is_file())
        self.assertEqual(Path(self.visible["HDMI-A-1"]).parent, self.root / "awww-wallpaper")
        self.assertEqual(self.visible["DP-3"], self.images["other"])
        self.assertFalse(restarted.recovery.exists())

    def test_crash_during_second_apply_recovers_previous(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        self.failure = self.images["next"]
        with self.assertRaises(OSError):
            self.backend.set_wallpaper(self.images["next"])
        self.restarted().recover_interrupted()
        self.assertEqual(self.visible["HDMI-A-1"], original)

    def test_crash_recovery_does_not_override_external_wallpaper(self):
        self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        self.visible["HDMI-A-1"] = self.images["other"]
        self.restarted().recover_interrupted()
        self.assertEqual(self.visible["HDMI-A-1"], self.images["other"])

    def test_crash_recovery_missing_backup_or_geometry_mismatch(self):
        self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.images["game"])
        journal = self.backend.recovery
        data = json.loads(journal.read_text())
        data["geometry"] = [800, 600]
        journal.write_text(json.dumps(data))
        with self.assertRaises(OSError):
            self.restarted().recover_interrupted()
        data["geometry"] = [1920, 1080]
        journal.write_text(json.dumps(data))
        self.backend.backup.unlink()
        with self.assertRaises(OSError):
            self.restarted().recover_interrupted()
        self.assertEqual(self.visible["HDMI-A-1"], self.images["game"])
        self.assertTrue(journal.exists())

    def test_no_selection_or_unknown_original_no_mutation(self):
        self.backend.monitor = None
        with self.assertRaises(OSError):
            self.backend.get_wallpaper()
        self.backend.monitor = "HDMI-A-1"
        self.visible["HDMI-A-1"] = "unknown"
        self.assertIsNone(self.backend.get_wallpaper())
        self.assertTrue(all(c[1] == "query" for c in self.commands))

    def test_invalid_query_never_guesses(self):
        for raw in ("[]", "{}", '{"x":[],"y":[]}', '{"":[{"name":"--all","width":1,"height":1,"displaying":{}}]}'):
            with self.subTest(raw=raw), self.assertRaises(OSError):
                parse_outputs(raw)

    def test_game_session_restore(self):
        game = {"appid": "1", "name": "Demo"}
        detector = Mock()
        detector.detect_games.side_effect = [[game], []]
        session = WallpaperSession(detector, self.backend, self.root)
        associations = {"1": self.images["game"]}
        session.tick(associations)
        self.assertEqual(self.visible["HDMI-A-1"], self.images["game"])
        session.tick(associations)
        self.assertEqual(self.visible["HDMI-A-1"], self.images["original"])


if __name__ == "__main__":
    unittest.main()
