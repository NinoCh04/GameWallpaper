"""Xbox discovery fixtures: no installed packages, drives or credentials needed."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from discovery_context import DiscoveryContext
from other_libraries import XboxLibrary, xbox_default_paths
from xbox_metadata import gaming_root_paths, parse_package_output, registered_packages, query_windows_packages


def marker_bytes(*entries):
    return b"RGBX" + len(entries).to_bytes(4, "little") + ("\x00".join(entries) + "\x00").encode("utf-16-le")


class XboxMetadataTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.drive = self.root / "volume"
        self.drive.mkdir()

    def game(self, location, identity="Example.Title", name="Example Game"):
        location.mkdir(parents=True, exist_ok=True)
        (location / "MicrosoftGame.config").write_text(
            '<Game><Identity Name="' + identity + '" Publisher="CN=Example"/>'
            '<ExecutableList><Executable Name="game.exe" TargetDeviceFamily="PC"/>'
            '</ExecutableList><ShellVisuals DefaultDisplayName="' + name + '"/></Game>',
            encoding="utf-8",
        )
        return location

    def context(self, packages=(), reader=None, **kwargs):
        return DiscoveryContext(volume_roots_provider=lambda: [self.drive],
                                package_reader=reader or (lambda: packages), **kwargs)

    def test_renamed_library_and_conventional_fallback(self):
        renamed = self.drive / "Games" / "Game Pass"
        content = self.game(renamed / "Title" / "Content")
        classic = self.game(self.drive / "XboxGames" / "Other" / "Content",
                            identity="Other.Title", name="Other")
        (self.drive / ".GamingRoot").write_bytes(marker_bytes("Games\\Game Pass"))
        context = self.context()
        self.assertEqual(xbox_default_paths(context), [renamed, self.drive / "XboxGames"])
        games = list(XboxLibrary(context=context).games())
        self.assertEqual({game["path"] for game in games}, {content, classic})
        self.assertEqual(games[0]["executables"], (content / "game.exe",))

    def test_multiple_marker_paths_and_deduplication(self):
        first = self.drive / "Library one"
        second = self.drive / "Library two"
        first.mkdir()
        second.mkdir()
        (self.drive / ".GamingRoot").write_bytes(marker_bytes("Library one", "Library two", "Library one"))
        self.assertEqual(gaming_root_paths(self.drive), (first, second))

    def test_invalid_marker_paths_are_ignored(self):
        outside = self.root / "Outside"
        outside.mkdir()
        valid = self.drive / "Valid"
        valid.mkdir()
        (self.drive / ".GamingRoot").write_bytes(
            marker_bytes("..\\Outside", "C:\\Windows", "\\Windows", "\\\\server\\share",
                         "Valid:stream", ".", "Valid")
        )
        self.assertEqual(gaming_root_paths(self.drive), (valid,))

    def test_bad_marker_keeps_fallback(self):
        classic = self.game(self.drive / "XboxGames" / "Title" / "Content")
        marker = self.drive / ".GamingRoot"
        for raw in (b"BAD!" + marker_bytes("XboxGames")[4:], marker_bytes("XboxGames")[:-1],
                    b"RGBX" + (99).to_bytes(4, "little") + b"\x00\x00",
                    b"RGBX" + (2).to_bytes(4, "little") + marker_bytes("XboxGames")[8:],
                    b"X" * 17000):
            with self.subTest(raw=raw[:12]):
                marker.write_bytes(raw)
                self.assertEqual(gaming_root_paths(self.drive), ())
                self.assertEqual(list(XboxLibrary(context=self.context()).games())[0]["path"], classic)

    def test_marker_access_denied_is_nonfatal(self):
        with patch("xbox_metadata.Path.open", side_effect=PermissionError):
            self.assertEqual(xbox_default_paths(self.context()), [self.drive / "XboxGames"])

    def test_marker_cannot_follow_link_outside_volume(self):
        outside = self.root / "Outside"
        outside.mkdir()
        link = self.drive / "Linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        (self.drive / ".GamingRoot").write_bytes(marker_bytes("Linked"))
        self.assertEqual(gaming_root_paths(self.drive), ())

    def test_package_registration_requires_matching_gdk_identity(self):
        game = self.game(self.root / "Registered" / "Game")
        application = self.root / "Registered" / "Calculator"
        application.mkdir()
        impostor = self.game(self.root / "Registered" / "Mismatch", identity="Another.Title")
        child = self.game(application / "UnrelatedChild", identity="Child.Title")
        rows = [
            {"Name": "Example.Title", "Publisher": "CN=Example", "InstallLocation": str(game)},
            {"Name": "Calculator", "Publisher": "CN=Example", "InstallLocation": str(application)},
            {"Name": "Example.Title", "Publisher": "CN=Example", "InstallLocation": str(impostor)},
            {"Name": "Child.Title", "Publisher": "CN=Example", "InstallLocation": str(application)},
            {"Name": "Example.Title", "InstallLocation": str(game)},
            {"Name": "Missing", "Publisher": "CN=Example", "InstallLocation": "relative"},
            None,
        ]
        games = list(XboxLibrary(context=self.context(rows)).games())
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0]["path"], game)
        self.assertNotEqual(games[0]["path"], child)
        self.assertEqual(games[0]["appid"], list(XboxLibrary(auto_detect=False, additional_paths=[game]).games())[0]["appid"])

    def test_same_id_preserves_existing_filesystem_path(self):
        standard = self.game(self.drive / "XboxGames" / "Title" / "Content")
        registered = self.game(self.root / "Registered" / "Title")
        rows = [{"Name": "Example.Title", "Publisher": "CN=Example", "InstallLocation": str(registered)}]
        games = list(XboxLibrary(context=self.context(rows)).games())
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0]["path"], standard)

    def test_auto_disabled_explicit_paths_and_cancel_skip_package_query(self):
        reader = Mock(return_value=[])
        context = self.context(reader=reader)
        self.assertEqual(list(XboxLibrary(auto_detect=False, context=context).games()), [])
        self.assertEqual(list(XboxLibrary(standard_paths=[], context=context).games()), [])
        cancelled = self.context(reader=reader, cancelled=lambda: True)
        self.assertEqual(list(XboxLibrary(context=cancelled).games()), [])
        reader.assert_not_called()

    def test_package_errors_do_not_remove_filesystem_games(self):
        standard = self.game(self.drive / "XboxGames" / "Title" / "Content")
        reader = Mock(side_effect=subprocess.TimeoutExpired("powershell", 5))
        context = self.context(reader=reader)
        self.assertEqual(list(XboxLibrary(context=context).games())[0]["path"], standard)
        reader.assert_called_once_with()
        self.assertEqual(registered_packages(self.context(reader=Mock(side_effect=PermissionError))), ())

    def test_windows_query_is_fixed_current_user_and_timed_out(self):
        record = {"Name": "Game", "Publisher": "CN=Example", "InstallLocation": "D:/Games"}
        executable = self.root / "powershell.exe"
        with patch("xbox_metadata.subprocess.run", return_value=Mock(stdout=json.dumps(record).encode())) as run:
            self.assertEqual(query_windows_packages(executable), (record,))
            args, kwargs = run.call_args
            self.assertEqual(args[0][0], str(executable))
            self.assertIn("-NoProfile", args[0])
            self.assertIn("-NonInteractive", args[0])
            self.assertIn("Get-AppxPackage -PackageTypeFilter Main", args[0][-1])
            self.assertNotIn("-AllUsers", args[0][-1])
            self.assertEqual(kwargs["timeout"], 5)
            self.assertTrue(kwargs["check"])
            self.assertFalse(kwargs.get("shell", False))
        with patch("xbox_metadata.subprocess.run", side_effect=subprocess.TimeoutExpired("powershell", 5)):
            self.assertEqual(query_windows_packages(executable), ())

    def test_package_json_normalization_and_invalid_results(self):
        record = {"Name": "Game", "Publisher": "CN=Example", "InstallLocation": "D:/Games"}
        self.assertEqual(parse_package_output(json.dumps(record).encode()), (record,))
        self.assertEqual(parse_package_output(json.dumps([record, 42]).encode()), (record,))
        for raw in (b"", b"not-json", b"42", b"\xff", b" " * (2 * 1024 * 1024 + 1)):
            self.assertEqual(parse_package_output(raw), ())


if __name__ == "__main__":
    unittest.main()
