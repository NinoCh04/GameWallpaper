import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wallpaper_engine import WallpaperEngine, find_wallpaper_engine
from discovery_context import DiscoveryContext


class WallpaperEngineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.steam = self.root / "Steam"
        (self.steam / "steamapps").mkdir(parents=True)
        self.context = DiscoveryContext(environment={})

    def installation(self, library, folder="wallpaper_engine", manifest=True, appid="431960"):
        apps = library / "steamapps"
        executable = apps / "common" / folder / "wallpaper64.exe"
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.touch()
        if manifest:
            (apps / "appmanifest_431960.acf").write_text(
                f'"AppState" {{ "appid" "{appid}" "installdir" "{folder}" }}',
                encoding="utf-8")
        return executable.resolve()

    def test_detects_registered_steam_on_nonstandard_drive(self):
        expected = self.installation(self.steam)
        with patch("wallpaper_engine.default_steam_path", return_value=self.steam):
            engine = WallpaperEngine(monitor=2, context=self.context)
        self.assertEqual(engine.executable, expected)
        self.assertEqual(engine.monitor, 2)

    def test_detects_secondary_steam_library_from_vdf(self):
        library = self.root / "Other drive" / "SteamLibrary"
        expected = self.installation(library, "WallpaperEngineCustom")
        escaped = str(library).replace("\\", "\\\\")
        (self.steam / "steamapps/libraryfolders.vdf").write_text(
            f'"libraryfolders" {{ "1" {{ "path" "{escaped}" }} }}', encoding="utf-8")
        self.assertEqual(find_wallpaper_engine(self.steam, context=self.context), expected)

    def test_explicit_steamapps_folder(self):
        library = self.root / "Additional"
        expected = self.installation(library)
        self.assertEqual(find_wallpaper_engine(self.steam, [library / "steamapps"], self.context), expected)

    def test_unambiguous_conventional_fallback(self):
        expected = self.installation(self.steam, manifest=False)
        self.assertEqual(find_wallpaper_engine(self.steam, context=self.context), expected)

    def test_manifest_wins_over_stale_fallback(self):
        self.installation(self.steam, manifest=False)
        library = self.root / "Other"
        expected = self.installation(library)
        self.assertEqual(find_wallpaper_engine(self.steam, [library], self.context), expected)

    def test_ambiguous_installs_are_not_selected(self):
        self.installation(self.steam)
        library = self.root / "Other"
        self.installation(library)
        with self.assertRaisesRegex(OSError, "Multiple"):
            find_wallpaper_engine(self.steam, [library], self.context)

    def test_invalid_manifest_is_not_used(self):
        self.installation(self.steam, appid="123")
        with self.assertRaises(FileNotFoundError):
            find_wallpaper_engine(self.steam, context=self.context)

    def test_manifest_traversal_is_rejected(self):
        expected = self.installation(self.steam)
        manifest = self.steam / "steamapps/appmanifest_431960.acf"
        manifest.write_text('"appid" "431960" "installdir" "../common/wallpaper_engine"')
        self.assertTrue(expected.is_file())
        with self.assertRaises(FileNotFoundError):
            find_wallpaper_engine(self.steam, context=self.context)

    def test_missing_installation_is_nonfatal_to_caller(self):
        with self.assertRaises(FileNotFoundError):
            find_wallpaper_engine(self.steam, context=self.context)

    def test_setup_requires_running_player_and_restorable_file(self):
        engine = WallpaperEngine.__new__(WallpaperEngine)
        engine.executable = self.root / "wallpaper64.exe"
        engine.monitor = 1
        original = self.root / "original.jpg"
        original.touch()
        selected = {"Monitor0": {"file": str(original)},
                    "Monitor1": {"file": str(self.root / "missing.jpg")},
                    "Monitor2": {}, "Monitor3": None}
        with patch.object(engine, "_selected_wallpapers", return_value=selected), \
                patch("wallpaper_engine.lively_running", return_value=False), \
                patch("wallpaper_engine.wallpaper_engine_running", return_value=True) as running, \
                patch("wallpaper_engine.subprocess.run") as command:
            self.assertEqual(engine.setup_monitors(), [0])
            running.return_value = False
            with self.assertRaises(OSError):
                engine.setup_monitors()
            command.assert_not_called()

    def test_monitor_indices_from_actual_wallpaper_engine_config(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "config.json").write_text(json.dumps({
                "user": {"general": {"wallpaperconfig": {"selectedwallpapers": {
                    "Monitor2": {"file": "two.jpg"}, "Monitor0": {"file": "zero.jpg"}, "other": {}
                }}}}
            }))
            engine = WallpaperEngine.__new__(WallpaperEngine)
            engine.executable = root / "wallpaper64.exe"
            engine.monitor = 2
            with patch("wallpaper_engine.getpass.getuser", return_value="user"), \
                    patch("wallpaper_engine.lively_running", return_value=False), \
                    patch("wallpaper_engine.wallpaper_engine_running", return_value=True):
                self.assertEqual(engine.available_monitors(), [0, 2])
                self.assertEqual(engine.get_wallpaper(), "two.jpg")

    def test_closed_player_never_launches_or_restores(self):
        self.installation(self.steam)
        engine = WallpaperEngine(steam_path=self.steam, context=self.context)
        image = self.root / "wallpaper.jpg"
        image.touch()
        with patch("wallpaper_engine.lively_running", return_value=False), \
                patch("wallpaper_engine.wallpaper_engine_running", return_value=False) as running, \
                patch("wallpaper_engine.subprocess.run") as command:
            for operation in (lambda: engine.set_wallpaper(image),
                              lambda: engine.restore_wallpaper(image), engine.get_wallpaper):
                with self.assertRaises(OSError):
                    operation()
            command.assert_not_called()
            running.assert_called_with(include_ui=False)

    def test_running_player_receives_selected_monitor_command(self):
        self.installation(self.steam)
        engine = WallpaperEngine(monitor=2, steam_path=self.steam, context=self.context)
        image = self.root / "wallpaper.jpg"
        image.touch()
        with patch("wallpaper_engine.lively_running", return_value=False), \
                patch("wallpaper_engine.wallpaper_engine_running", return_value=True), \
                patch("wallpaper_engine.subprocess.run") as command:
            engine.set_wallpaper(image)
            args = command.call_args.args[0]
            self.assertEqual(args[1:], ["-control", "openWallpaper", "-monitor", "2", "-file", str(image.resolve())])

    def test_lively_prevents_wallpaper_engine_command(self):
        self.installation(self.steam)
        engine = WallpaperEngine(steam_path=self.steam, context=self.context)
        with patch("wallpaper_engine.lively_running", return_value=True), \
                patch("wallpaper_engine.subprocess.run") as command:
            with self.assertRaises(OSError):
                engine.set_wallpaper(self.root / "wallpaper.jpg")
            command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
