"""Portable fixtures for local, path-free discovery reports and provenance."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app_logging import LOGGER
from discovery_context import DiscoveryContext
from game_detector import GameDetector
from game_libraries import SteamLibrary, EpicLibrary, GogLibrary
from other_libraries import UbisoftLibrary, EALibrary, BattleNetLibrary, XboxLibrary, ManualLibrary


class DiscoveryDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.context = DiscoveryContext(environment={}, volume_roots_provider=lambda: [], package_reader=lambda: [])

    def folder(self, name):
        path = self.root / name
        path.mkdir(parents=True, exist_ok=True)
        return path.resolve()

    def epic_fixture(self):
        game = self.folder("Private game name")
        manifests = self.folder("Private manifests")
        item = {
            "AppName": "Private-app", "DisplayName": "Private game name",
            "InstallLocation": str(game), "LaunchExecutable": "game.exe",
        }
        (manifests / "valid.item").write_text(json.dumps(item), encoding="utf-8")
        (manifests / "broken.item").write_text("{bad", encoding="utf-8")
        (manifests / "addon.item").write_text(json.dumps({**item, "bIsDLC": True}), encoding="utf-8")
        (manifests / "offline.item").write_text(json.dumps({
            **item, "AppName": "offline", "InstallLocation": str(self.root / "Missing")
        }), encoding="utf-8")
        rows = [("EpicGames-Private-app", item)]
        return EpicLibrary(manifests, entries=rows, context=self.context)

    def test_epic_counts_sources_duplicates_and_reasons_without_private_data(self):
        adapter = self.epic_fixture()
        with self.assertLogs(LOGGER, "INFO") as logs:
            detector = GameDetector(libraries=[adapter])
        report, = detector.discovery_reports
        self.assertEqual(report.store, "epic")
        self.assertEqual(report.accepted, 1)
        self.assertEqual(report.duplicates, 1)
        self.assertEqual(report.sources, {"epic_manifest": 1})
        self.assertEqual(report.skipped, {
            "unreadable_manifest": 1, "incomplete_or_addon": 1, "unavailable_installation": 1,
        })
        self.assertEqual(report.status, "ok")
        game, = detector.games
        self.assertEqual(game["source"], "epic_manifest")
        self.assertEqual(game["confidence"], "authoritative")
        log = "\n".join(logs.output)
        self.assertIn("accepted=1 duplicates=1", log)
        self.assertNotIn(str(self.root), log)
        self.assertNotIn("Private", log)

    def test_other_adapters_report_provenance(self):
        steam = self.folder("Steam")
        self.folder("Steam/steamapps/common/Example")
        (steam / "steamapps/appmanifest_42.acf").write_text(
            '"appid" "42" "name" "Steam game" "installdir" "Example"', encoding="utf-8")
        gog = self.folder("GOG")
        ubi = self.folder("Ubisoft")
        ea = self.folder("EA")
        (ea / "__Installer").mkdir()
        (ea / "__Installer/installerdata.xml").touch()
        bnet = self.folder("Blizzard")
        (bnet / ".build.info").touch()
        xbox = self.folder("Xbox")
        (xbox / "MicrosoftGame.config").write_text(
            '<Game><Identity Name="Example" Publisher="CN=Example"/>'
            '<ExecutableList><Executable Name="game.exe"/></ExecutableList></Game>', encoding="utf-8")
        manual = self.folder("Manual") / "game.exe"
        manual.touch()
        libraries = [
            SteamLibrary(steam, context=self.context),
            GogLibrary(entries=[("77", "GOG game", str(gog))], uninstall_entries=[], context=self.context),
            UbisoftLibrary(entries=[("8", {"InstallDir": str(ubi)})], uninstall=[], context=self.context),
            EALibrary(entries=[("EA", {"Install Dir": str(ea)})], uninstall=[], standard_paths=[], context=self.context),
            BattleNetLibrary(auto_detect=False, additional_paths=[bnet], context=self.context),
            XboxLibrary(auto_detect=False, additional_paths=[xbox], context=self.context),
            ManualLibrary([{"name": "Manual", "executable": str(manual)}], context=self.context),
        ]
        detector = GameDetector(libraries=libraries)
        expected = {
            "steam": "steam_manifest", "gog": "registry", "ubisoft": "registry",
            "ea": "registry", "bnet": "blizzard_build", "xbox": "xbox_gdk", "manual": "manual_executable",
        }
        self.assertEqual({game["store"]: game["source"] for game in detector.games}, expected)
        self.assertEqual({r.store: dict(r.sources) for r in detector.discovery_reports},
                         {store: {source: 1} for store, source in expected.items()})
        self.assertEqual(next(g for g in detector.games if g["store"] == "bnet")["confidence"], "inferred")
        self.assertEqual(next(g for g in detector.games if g["store"] == "manual")["confidence"], "manual")

    def test_refresh_resets_reports_and_restores_context(self):
        adapter = self.epic_fixture()
        detector = GameDetector(libraries=[adapter])
        old, = detector.discovery_reports
        (adapter.manifests / "broken.item").unlink()
        detector.load_games()
        current, = detector.discovery_reports
        self.assertIsNot(old, current)
        self.assertEqual(old.skipped["unreadable_manifest"], 1)
        self.assertEqual(current.skipped["unreadable_manifest"], 0)
        self.assertEqual(current.accepted, 1)
        self.context.warn("should_not_leak")
        self.assertNotIn("should_not_leak", current.warnings)

    def test_adapter_failure_isolated_and_logs_redacted(self):
        broken = Mock()
        broken.games.side_effect = PermissionError(str(self.root / "secret"))
        with self.assertLogs(LOGGER, "INFO") as logs:
            detector = GameDetector(libraries=[broken, self.epic_fixture()])
        failed, working = detector.discovery_reports
        self.assertEqual(failed.status, "failed")
        self.assertEqual(failed.warnings, {"adapter_failed": 1})
        self.assertEqual(working.accepted, 1)
        self.assertNotIn("secret", "\n".join(logs.output))

    def test_xbox_package_timeout_partial_not_empty_failure(self):
        drive = self.folder("Disk")
        xbox = self.folder("Disk/XboxGames/Example/Content")
        (xbox / "MicrosoftGame.config").write_text(
            '<Game><Identity Name="Example" Publisher="CN=Example"/>'
            '<ExecutableList><Executable Name="game.exe"/></ExecutableList></Game>', encoding="utf-8")
        context = DiscoveryContext(volume_roots_provider=lambda: [drive],
                                   package_reader=Mock(side_effect=subprocess.TimeoutExpired("powershell", 5)))
        detector = GameDetector(libraries=[XboxLibrary(context=context)])
        report, = detector.discovery_reports
        self.assertEqual(report.status, "partial")
        self.assertEqual(report.sources, {"xbox_gdk": 1})
        self.assertEqual(report.warnings, {"package_query_timeout": 1})

    def test_appx_mismatch_and_ordinary_application_are_filtered(self):
        xbox = self.folder("Registered")
        (xbox / "MicrosoftGame.config").write_text(
            '<Game><Identity Name="Example" Publisher="CN=Example"/>'
            '<ExecutableList><Executable Name="game.exe"/></ExecutableList></Game>', encoding="utf-8")
        application = self.folder("Ordinary App")
        rows = [
            {"Name": "Wrong", "Publisher": "CN=Example", "InstallLocation": str(xbox)},
            {"Name": "Ordinary", "Publisher": "CN=Example", "InstallLocation": str(application)},
            {"Name": "Example", "Publisher": "CN=Example", "InstallLocation": str(xbox)},
        ]
        context = DiscoveryContext(volume_roots_provider=lambda: [], package_reader=lambda: rows)
        detector = GameDetector(libraries=[XboxLibrary(context=context)])
        report, = detector.discovery_reports
        self.assertEqual(report.sources, {"xbox_appx": 1})
        self.assertEqual(report.skipped, {"package_identity_mismatch": 1, "no_gdk_manifest": 1})
        self.assertEqual(report.status, "ok")

    def test_missing_and_failed_registry_reads_distinguished(self):
        def read_registry(path, fields):
            raise PermissionError("private registry details")
        context = DiscoveryContext(registry_reader=read_registry)
        detector = GameDetector(libraries=[GogLibrary(context=context, uninstall_entries=[])])
        report, = detector.discovery_reports
        self.assertEqual(report.status, "partial")
        self.assertEqual(report.warnings, {"registry_query_failed": 1})

    def test_shared_uninstall_query_has_separate_report(self):
        from game_libraries import DISCOVERY_STORES
        preferences = {store: {"auto_detect": store == "epic"} for store in DISCOVERY_STORES}
        rows = [("unrelated", {"DisplayName": "Private record"})]
        with patch("game_detector.uninstall_records", return_value=rows) as query:
            detector = GameDetector(steam_path=self.root, preferences=preferences, context=self.context)
        query.assert_called_once_with(self.context)
        shared = detector.discovery_reports[0]
        self.assertEqual(shared.store, "shared_uninstall_registry")
        self.assertEqual(shared.records_read, 1)
        self.assertEqual(shared.accepted, 0)
        self.assertEqual(len(detector.discovery_reports), 9)

    def test_xbox_cancellation_reports_without_querying_packages(self):
        reader = Mock(return_value=[])
        context = DiscoveryContext(cancelled=lambda: True, package_reader=reader)
        detector = GameDetector(libraries=[XboxLibrary(context=context)])
        report, = detector.discovery_reports
        self.assertEqual(report.status, "cancelled")
        reader.assert_not_called()

    def test_auto_disabled_still_reports_selected_root(self):
        root = self.folder("Selected")
        (root / "game.exe").touch()
        adapter = EpicLibrary(auto_detect=False, additional_paths=[root], context=self.context)
        detector = GameDetector(libraries=[adapter])
        report, = detector.discovery_reports
        self.assertFalse(report.automatic)
        self.assertEqual(report.sources, {"selected_folder": 1})
        self.assertEqual(detector.games[0]["confidence"], "inferred")


if __name__ == "__main__":
    unittest.main()
