"""Validate the read-only CLI without inspecting the host's real libraries."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app_config import default_config, write_config
from discovery_diagnostics import DiscoveryReport
from scripts.validate_discovery import load_validation_settings, main, make_report


class ValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = default_config()
        self.config["games"] = {"42": "private wallpaper.jpg", "43": "offline wallpaper.jpg"}
        game = {"appid": "42", "name": "Private game", "path": self.root / "private install", "store": "steam",
                "source": "steam_manifest"}
        report = DiscoveryReport("steam", True)
        report.accept(game)
        report.skip("unavailable_root")
        self.detector = Mock(games=[game], discovery_reports=(report,))
        self.detector.detect_games.return_value = [game]

    def test_shareable_report_omits_titles_paths_ids_and_uses_plain_counts(self):
        summary = make_report(self.detector, self.config, "saved_config", 12)
        encoded = json.dumps(summary)
        self.assertNotIn("Private game", encoded)
        self.assertNotIn("private install", encoded)
        self.assertNotIn("private wallpaper", encoded)
        self.assertNotIn('"42"', encoded)
        self.assertEqual(summary["wallpaper_associations"],
                         {"configured": 2, "matched": 1, "not_currently_detected": 1})
        self.assertEqual(summary["adapters"][0]["sources"], {"steam_manifest": 1})
        self.assertEqual(summary["adapters"][0]["skipped"], {"unavailable_root": 1})
        self.detector.detect_games.assert_not_called()

    def test_opt_in_running_and_titles_are_local_review_data(self):
        summary = make_report(self.detector, self.config, "saved_config", 12, show_games=True, running=True)
        self.assertEqual(summary["games"][0]["name"], "Private game")
        self.assertTrue(summary["games"][0]["has_wallpaper_association"])
        self.assertEqual(summary["running_games_detected"], 1)
        self.assertEqual(summary["running_games"][0]["appid"], "42")
        self.assertNotIn("private install", json.dumps(summary))
        self.detector.detect_games.assert_called_once_with()

    def test_existing_settings_not_modified_and_missing_defaults_create_no_files(self):
        path = self.root / "config.json"
        write_config(path, self.config)
        original = path.read_bytes()
        config, source = load_validation_settings(path)
        self.assertEqual(source, "saved_config")
        self.assertEqual(config["games"], self.config["games"])
        self.assertEqual(path.read_bytes(), original)
        absent = self.root / "absent"
        with patch("scripts.validate_discovery.state_directory", return_value=absent):
            config, source = load_validation_settings()
        self.assertEqual(source, "defaults_no_saved_config")
        self.assertFalse(absent.exists())
        self.assertEqual(config["games"], {})

    def test_main_prints_json_and_handles_missing_explicit_file(self):
        output = io.StringIO()
        with patch("scripts.validate_discovery.GameDetector", return_value=self.detector) as factory, \
                patch("sys.stdout", output):
            self.assertEqual(main(["--defaults", "--running"]), 0)
        self.assertEqual(json.loads(output.getvalue())["running_games_detected"], 1)
        factory.assert_called_once()
        with patch("scripts.validate_discovery.GameDetector") as factory, patch("sys.stderr", io.StringIO()):
            self.assertEqual(main(["--config", str(self.root / "missing.json")]), 2)
        factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
