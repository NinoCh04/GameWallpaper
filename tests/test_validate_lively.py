import json
from pathlib import Path
import tempfile
import unittest

from scripts.validate_lively import data_roots, make_report


class LivelyProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.local = Path(self.temp.name)
        self.installer, self.store = [root for _, root in data_roots(self.local)]

    def setup_root(self, root, arrangement=0):
        root.mkdir(parents=True)
        (root / "Settings.json").write_text(json.dumps({"WallpaperArrangement": arrangement}))

    def layout(self, root, entries):
        (root / "WallpaperLayout.json").write_text(json.dumps(entries))

    def entry(self, identity, path):
        return {"LivelyScreen": {"DeviceId": identity, "Index": 1}, "LivelyInfoPath": str(path)}

    def report(self, monitors=("Monitor-A", "Monitor-B")):
        return make_report(self.local, monitors, True, "win32")

    def test_missing_installation_does_not_create_files(self):
        self.assertEqual(self.report()["data_roots"], [])
        self.assertEqual(list(self.local.iterdir()), [])

    def test_matches_by_identity_not_index_and_redacts_paths(self):
        self.setup_root(self.installer)
        project = self.installer / "Library" / "wallpapers" / "secret"
        project.mkdir(parents=True)
        (project / "LivelyInfo.json").write_text("{}")
        self.layout(self.installer, [self.entry("monitor-a", project), self.entry("disconnected", project)])
        result = self.report()
        data = result["data_roots"][0]
        self.assertEqual(data["matched_monitors"], 1)
        self.assertEqual(data["restorable_project_candidates"], 1)
        self.assertEqual(data["unmatched_entries"], 1)
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("monitor-a", json.dumps(result).lower())
        self.assertFalse(result["automatic_switching_enabled"])

    def test_store_virtual_path(self):
        self.setup_root(self.store)
        relative = Path("Library/wallpapers/example")
        project = self.store / relative
        project.mkdir(parents=True)
        (project / "LivelyInfo.json").write_text("{}")
        self.layout(self.store, [self.entry("Monitor-B", self.installer / relative)])
        self.assertEqual(self.report()["data_roots"][0]["restorable_project_candidates"], 1)

    def test_duplicate_identity_is_ambiguous(self):
        self.setup_root(self.installer, 1)
        self.layout(self.installer, [self.entry("Monitor-A", "x"), self.entry("monitor-a", "y")])
        data = self.report()["data_roots"][0]
        self.assertEqual(data["arrangement"], "span")
        self.assertEqual(data["ambiguous_entries"], 2)
        self.assertEqual(data["matched_monitors"], 0)

    def test_bad_metadata_and_two_roots(self):
        self.setup_root(self.installer, True)
        (self.installer / "WallpaperLayout.json").write_text("[")
        self.setup_root(self.store, "duplicate")
        data = self.report()["data_roots"]
        self.assertEqual(data[0]["arrangement"], "unknown")
        self.assertEqual(data[0]["layout"], "unreadable")
        self.assertEqual(data[1]["arrangement"], "duplicate")
        self.assertEqual(data[1]["layout"], "missing")


if __name__ == "__main__":
    unittest.main()
