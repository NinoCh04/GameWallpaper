import json
import tempfile
import unittest
from pathlib import Path

from app_config import load_config, remove_association, resume_artwork, set_association, write_config, restore_previous_artwork


def assert_same_path(testcase, actual, expected):
    """Compare filesystem identity without depending on Windows 8.3 path aliases."""
    actual, expected = Path(actual), Path(expected)
    if actual.exists() and expected.exists():
        testcase.assertTrue(actual.samefile(expected))
    else:
        # resolve(strict=False) canonicalizes existing parent components and
        # normalizes Windows 8.3 aliases even when the final file is absent.
        testcase.assertEqual(actual.resolve(), expected.resolve())


class AppConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.legacy = self.root / "source" / "config.json"
        self.path = self.root / "AppData" / "config.json"
        self.legacy.parent.mkdir()

    def test_migration_preserves_absolute_and_relative_wallpaper_paths(self):
        old = {"monitor": 1, "check_interval": 2, "games": {"10": "wallpapers/test.jpg", "20": str(self.root / "other.jpg")},
               "upscale_model": "realesrgan-x4plus", "steam_api_key": "do-not-copy"}
        original = json.dumps(old)
        self.legacy.write_text(original)
        config = load_config(self.path, [self.legacy])
        assert_same_path(self, config["games"]["10"], self.legacy.parent / "wallpapers/test.jpg")
        assert_same_path(self, config["games"]["20"], self.root / "other.jpg")
        self.assertNotIn("upscale_model", config)
        self.assertEqual(config["fit_mode"], "fill")
        self.assertNotIn("steam_api_key", config)
        self.assertEqual(self.legacy.read_text(), original)
        self.assertEqual(load_config(self.path), config)

    def test_library_preferences_roundtrip_and_invalid_entries(self):
        config = load_config(self.path)
        self.assertTrue(config["game_libraries"]["epic"]["auto_detect"])
        offline = str(self.root / "not-connected")
        config["game_libraries"] = {
            "epic": {"auto_detect": False, "additional_paths": [offline, offline, "relative", None]},
            "gog": {"auto_detect": "no", "additional_paths": "bad"},
            "unknown": {"auto_detect": False}
        }
        write_config(self.path, config)
        restored = load_config(self.path)
        self.assertEqual(restored["game_libraries"]["epic"],
                         {"auto_detect": False, "additional_paths": [offline]})
        self.assertEqual(restored["game_libraries"]["gog"],
                         {"auto_detect": True, "additional_paths": []})
        self.assertNotIn("unknown", restored["game_libraries"])

    def test_backend_defaults_and_legacy_selection_are_independent(self):
        self.legacy.write_text(json.dumps({"monitor": 7, "games": {"10": "old.jpg"}}))
        migrated = load_config(self.path, [self.legacy])
        self.assertEqual(migrated["wallpaper_backend"], "wallpaper_engine")
        self.assertEqual(migrated["monitor"], 7)
        self.assertIsNone(migrated["native_monitor"])
        migrated.update(wallpaper_backend="native", native_monitor="device-path")
        write_config(self.path, migrated)
        self.assertEqual(load_config(self.path), migrated)
        self.path.unlink()
        self.assertEqual(load_config(self.path)["wallpaper_backend"], "native")

    def test_invalid_backend_or_monitor_never_overwrites_config(self):
        config = load_config(self.path)
        for values in ({"wallpaper_backend": "invalid"}, {"native_monitor": 1},
                       {"native_monitor": ""}, {"native_monitor": "bad\x00id"}):
            with self.subTest(values=values):
                write_config(self.path, {**config, **values})
                before = self.path.read_bytes()
                with self.assertRaises(ValueError):
                    load_config(self.path)
                self.assertEqual(self.path.read_bytes(), before)

    def test_existing_user_configuration_wins_over_checkout(self):
        config = load_config(self.path)
        config["monitor"] = 2
        write_config(self.path, config)
        self.legacy.write_text('{"monitor":1,"games":{}}')
        self.assertEqual(load_config(self.path, [self.legacy])["monitor"], 2)

    def test_fit_mode_persists_and_invalid_values_default_to_fill(self):
        config = load_config(self.path)
        self.assertEqual(config["fit_mode"], "fill")
        config["fit_mode"] = "contain"
        write_config(self.path, config)
        self.assertEqual(load_config(self.path)["fit_mode"], "contain")
        config["fit_mode"] = "flux"
        write_config(self.path, config)
        self.assertEqual(load_config(self.path)["fit_mode"], "fill")
        config["fit_mode"] = "invalid"
        write_config(self.path, config)
        self.assertEqual(load_config(self.path)["fit_mode"], "fill")

    def test_removed_ai_settings_preserve_associations_and_history(self):
        config = load_config(self.path)
        config.update({"fit_mode": "flux", "ocr_mode": "strict", "upscale_artwork": True,
                       "upscale_model": "auto", "games": {"10": "old-flux.jpg"},
                       "previous_artwork": {"10": "previous.jpg"}, "artwork_disabled": ["10"]})
        write_config(self.path, config)
        migrated = load_config(self.path)
        self.assertEqual(migrated["fit_mode"], "fill")
        for key in ("ocr_mode", "upscale_artwork", "upscale_model"):
            self.assertNotIn(key, migrated)
        for key in ("games", "previous_artwork", "artwork_disabled"):
            self.assertEqual(migrated[key], config[key])

    def test_corrupt_config_never_overwritten(self):
        self.path.parent.mkdir()
        self.path.write_text("invalid json")
        with self.assertRaises(ValueError):
            load_config(self.path)
        self.assertEqual(self.path.read_text(), "invalid json")

    def test_previous_artwork_persists_and_restore_pauses_automation(self):
        first, second = self.root / "first.jpg", self.root / "second.jpg"
        first.touch()
        second.touch()
        initial = set_association(load_config(self.path), "10", first)
        changed = set_association(initial, "10", second)
        write_config(self.path, changed)
        restored = restore_previous_artwork(load_config(self.path), "10")
        assert_same_path(self, restored["games"]["10"], first)
        assert_same_path(self, restored["previous_artwork"]["10"], second)
        self.assertIn("10", restored["artwork_disabled"])
        self.assertTrue(first.is_file() and second.is_file())
        first.unlink()
        self.assertIsNone(restore_previous_artwork(changed, "10"))

    def test_remove_preserves_image_and_pauses_automation(self):
        image = self.root / "custom.jpg"
        image.touch()
        initial = set_association(load_config(self.path), "10", image)
        removed = remove_association(initial, "10")
        assert_same_path(self, initial["games"]["10"], image)
        self.assertNotIn("10", removed["games"])
        self.assertIn("10", removed["artwork_disabled"])
        self.assertTrue(image.is_file())
        self.assertNotIn("10", resume_artwork(removed, "10")["artwork_disabled"])
        self.assertNotIn("10", set_association(removed, "10", image)["artwork_disabled"])

    def test_animation_preference_is_optional_and_persisted(self):
        config = load_config(self.path)
        self.assertIs(config["ui_animations"], True)
        config["ui_animations"] = False
        write_config(self.path, config)
        self.assertIs(load_config(self.path)["ui_animations"], False)
        config["ui_animations"] = "invalid"
        write_config(self.path, config)
        self.assertIs(load_config(self.path)["ui_animations"], True)


if __name__ == "__main__":
    unittest.main()
