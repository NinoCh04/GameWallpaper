import tempfile
import unittest
from pathlib import Path

from discovery_context import DiscoveryContext
from game_detector import GameDetector
from other_libraries import xbox_default_paths


class DiscoveryContextTests(unittest.TestCase):
    def test_environment_paths_are_injected_and_must_be_absolute(self):
        with tempfile.TemporaryDirectory() as temporary:
            apps = Path(temporary) / "Apps"
            context = DiscoveryContext(environment={
                "ProgramFiles": str(apps),
                "ProgramFiles(x86)": "relative/apps",
            })
            self.assertEqual(context.program_files_roots(), (apps,))
        self.assertIsNone(context.env_path("MISSING"))

    def test_selected_roots_are_deduplicated_without_dropping_offline_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = Path(temporary).resolve() / "SteamLibrary"
            offline = Path(temporary).resolve() / "OfflineLibrary"
            context = DiscoveryContext(selected_roots={
                "steam": [first, first, offline, "relative/SteamLibrary"],
            })
            roots = context.roots_for("steam", defaults=[first])
            self.assertEqual(roots, (first, offline))

    def test_volume_provider_is_injectable_and_failure_is_nonfatal(self):
        with tempfile.TemporaryDirectory() as temporary:
            roots = (Path(temporary) / "D", Path(temporary) / "E")
            context = DiscoveryContext(volume_roots_provider=lambda: roots)
            self.assertEqual(context.local_volume_roots(), roots)
        broken = DiscoveryContext(volume_roots_provider=lambda: (_ for _ in ()).throw(OSError()))
        self.assertEqual(broken.local_volume_roots(), ())

    def test_cancellation_and_scan_limits_are_normalized(self):
        context = DiscoveryContext(cancelled=lambda: True, max_manifest_bytes=0, max_scan_depth=-3)
        self.assertTrue(context.is_cancelled())
        self.assertEqual(context.max_manifest_bytes, 1)
        self.assertEqual(context.max_scan_depth, 0)

    def test_registry_reader_is_injectable(self):
        calls = []
        context = DiscoveryContext(registry_reader=lambda path, fields: calls.append((path, fields)) or [])
        self.assertEqual(context.read_registry("Software\\Games", ["Name"]), [])
        self.assertEqual(calls, [("Software\\Games", ("Name",))])

    def test_registry_adapter_uses_injected_reader(self):
        from game_libraries import registry_subkeys
        calls = []
        context = DiscoveryContext(registry_reader=lambda path, fields: calls.append((path, fields)) or [("game", {"Name": "Demo"})])
        self.assertEqual(list(registry_subkeys("Software\\Games", ("Name",), context)),
                         [("game", {"Name": "Demo"})])
        self.assertEqual(calls, [("Software\\Games", ("Name",))])

    def test_xbox_default_roots_use_injected_volumes(self):
        with tempfile.TemporaryDirectory() as temporary:
            drive = Path(temporary) / "volume"
            context = DiscoveryContext(volume_roots_provider=lambda: [drive])
            self.assertEqual(xbox_default_paths(context), [drive / "XboxGames"])

    def test_game_detector_shares_one_context_across_adapters(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = DiscoveryContext(environment={})
            detector = GameDetector(
                steam_path=Path(temporary),
                preferences={store: {"auto_detect": False} for store in
                             ("steam", "epic", "gog", "ubisoft", "ea", "bnet", "xbox")},
                context=context,
            )
            for library in detector.libraries[:-1]:
                self.assertIs(library.context, context)


if __name__ == "__main__":
    unittest.main()
