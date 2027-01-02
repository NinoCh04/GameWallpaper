"""Privacy, read-only snapshot and non-overwriting export regressions."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest
from unittest.mock import Mock

from support_diagnostics import recommendations, report_text, save_new_report, snapshot


def probe(config, detector, factory, **changes):
    options = dict(version="1.0.0", system="win32", session_active=False,
                   wallpaper_engine_running=lambda: False, lively_running=lambda: False,
                   picture_mode=lambda: True, recovery_pending=lambda: False)
    return snapshot(config, detector, factory, **{**options, **changes})


class SupportDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.config = {"wallpaper_backend": "native", "native_monitor": "PRIVATE_MONITOR",
                       "games": {"PRIVATE_ID": "C:/PRIVATE_PATH/photo.jpg", "gone": "private-file"},
                       "api_key": "PRIVATE_TOKEN", "game_libraries": {"steam": {"additional_paths": ["PRIVATE_FOLDER"]}}}
        self.detector = Mock(games=[{"appid": "PRIVATE_ID", "name": "PRIVATE_GAME", "path": "PRIVATE_PATH"}],
                             discovery_reports=[SimpleNamespace(
                                 store="steam", status="partial", automatic=True, accepted=1,
                                 duplicates=0, records_read=4, warnings={"PRIVATE_ERROR": 1},
                                 skipped={"PRIVATE_REASON": 2}, sources={"PRIVATE_SOURCE": 1}),
                                 SimpleNamespace(store="PRIVATE_ADAPTER", status="PRIVATE_STATUS",
                                                 accepted="PRIVATE_COUNT", automatic="PRIVATE_FLAG")])
        self.engine = Mock()
        self.engine.available_monitors.return_value = [SimpleNamespace(id="PRIVATE_MONITOR"),
                                                      SimpleNamespace(id="OTHER_ID")]
        self.factory = Mock(return_value=self.engine)

    def test_allowlisted_snapshot_does_not_change_config_or_export_identifiers(self):
        before = deepcopy(self.config)
        report = probe(self.config, self.detector, self.factory)
        text = report_text(report)
        self.assertNotIn("PRIVATE", text)
        self.assertNotIn("OTHER_ID", text)
        self.assertNotIn("private-file", text)
        self.assertNotIn("api_key", text)
        self.assertEqual(self.config, before)
        self.assertEqual(report["wallpaper"]["target_state"], "listed")
        self.assertEqual(report["wallpaper"]["enumerated_targets"], 2)
        self.assertEqual(report["library"]["detected_games"], 1)
        self.assertEqual(report["library"]["matched_associations"], 1)
        self.assertEqual(report["library"]["undetected_associations"], 1)
        self.assertEqual(report["library"]["adapters"][0]["warning_count"], 1)
        self.assertEqual(report["library"]["adapters"][0]["skipped_count"], 2)
        self.assertEqual(report["library"]["adapters"][1]["store"], "unknown")
        self.assertEqual(report["library"]["adapters"][1]["status"], "unknown")
        self.assertIsNone(report["library"]["adapters"][1]["accepted"])
        self.assertIn("libraries", recommendations(report))
        self.factory.assert_called_once_with("native")
        self.engine.available_monitors.assert_called_once()
        self.engine.get_wallpaper.assert_not_called()
        self.engine.set_wallpaper.assert_not_called()
        self.engine.restore_wallpaper.assert_not_called()
        self.detector.load_games.assert_not_called()
        self.detector.detect_games.assert_not_called()

    def test_probe_errors_and_malformed_values_are_not_exported(self):
        self.engine.available_monitors.side_effect = OSError("PRIVATE_ERROR")
        def broken():
            raise PermissionError("PRIVATE_PATH")
        report = probe(self.config, self.detector, self.factory, version="PRIVATE_VERSION",
                       system="PRIVATE_HOST", wallpaper_engine_running=broken, recovery_pending=broken)
        self.assertEqual(report["wallpaper"]["backend_state"], "created")
        self.assertEqual(report["wallpaper"]["target_state"], "not_verified")
        self.assertIsNone(report["wallpaper"]["enumerated_targets"])
        self.assertIsNone(report["wallpaper"]["wallpaper_engine_running"])
        self.assertEqual(report["app_version"], "unknown")
        self.assertEqual(report["platform"], "unknown")
        self.assertNotIn("PRIVATE", report_text(report))
        self.assertIn("verification", recommendations(report))
        self.assertIn("incomplete", recommendations(report))

    def test_target_and_backend_failures_are_distinguished(self):
        self.config["native_monitor"] = None
        report = probe(self.config, self.detector, self.factory)
        self.assertEqual(report["wallpaper"]["target_state"], "not_configured")
        self.assertIn("monitor", recommendations(report))
        self.config["native_monitor"] = "disconnected"
        report = probe(self.config, self.detector, self.factory)
        self.assertEqual(report["wallpaper"]["target_state"], "not_listed")
        self.factory.side_effect = FileNotFoundError("PRIVATE_PATH")
        report = probe(self.config, self.detector, self.factory)
        self.assertEqual(report["wallpaper"]["backend_state"], "unavailable")
        self.assertEqual(report["wallpaper"]["target_state"], "not_verified")
        self.assertIn("backend", recommendations(report))

    def test_backend_specific_recommendations_and_recovery(self):
        report = probe(self.config, self.detector, self.factory, wallpaper_engine_running=lambda: True,
                       lively_running=lambda: True, picture_mode=lambda: False,
                       recovery_pending=lambda: True)
        self.assertTrue({"native_close_we", "close_lively", "static_picture", "recovery"} <= set(recommendations(report)))
        self.config.update(wallpaper_backend="wallpaper_engine", monitor=0)
        self.engine.available_monitors.return_value = [0]
        report = probe(self.config, self.detector, self.factory, lively_running=lambda: True)
        self.assertEqual(report["wallpaper"]["target_state"], "listed")
        self.assertTrue({"start_we", "close_lively"} <= set(recommendations(report)))
        self.config.update(wallpaper_backend="lively", lively_monitor="PRIVATE_MONITOR")
        report = probe(self.config, self.detector, self.factory, wallpaper_engine_running=lambda: True)
        self.assertTrue({"start_lively", "lively_close_we"} <= set(recommendations(report)))

    def test_export_matches_snapshot_and_refuses_overwrite(self):
        report = probe(self.config, self.detector, self.factory)
        text = report_text(report)
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "report.json"
            save_new_report(filename, text)
            self.assertEqual(json.loads(filename.read_text()), report)
            self.assertEqual(filename.read_text(), text)
            with self.assertRaises(FileExistsError):
                save_new_report(filename, "different")
            self.assertEqual(filename.read_text(), text)
