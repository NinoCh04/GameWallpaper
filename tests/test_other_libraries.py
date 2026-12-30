"""Local fixtures only: never depend on launchers installed on the test PC."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app_config import normalize_manual_games, load_config, write_config
from game_detector import GameDetector
from game_libraries import DISCOVERY_STORES, EpicLibrary, valid_game_id
from other_libraries import (
    UbisoftLibrary, EALibrary, BattleNetLibrary, XboxLibrary, ManualLibrary,
    read_game_xml, relative_executable,
)
from wallpaper_session import WallpaperSession


class AdditionalLibrariesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def folder(self, name):
        path = self.root / name
        path.mkdir(parents=True, exist_ok=True)
        return path.resolve()

    def test_ubisoft_registry_display_name_and_delegated_epic(self):
        game = self.folder("Brawlhalla")
        rows = [("Uplay Install 123", {"DisplayName": "Brawlhalla"})]
        ubisoft = UbisoftLibrary(entries=[("123", {"InstallDir": str(game)}),
                                           ("../bad", {"InstallDir": str(game)})],
                                 uninstall=rows)
        manifests = self.folder("manifests")
        epic = EpicLibrary(manifests, entries=[("EpicGames-Brawlhalla", {
            "DisplayName": "Brawlhalla", "InstallLocation": str(game)})])
        detector = GameDetector(libraries=[epic, ubisoft])
        self.assertEqual(len(detector.games), 2)
        self.assertEqual(detector.games[1]["appid"], "ubisoft-123")
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"exe": str(game / "Brawlhalla.exe")})]):
            self.assertEqual({g["store"] for g in detector.detect_games()}, {"epic", "ubisoft"})
            # The shared installation must work even when only Ubisoft has a wallpaper assigned.
            original = self.root / "original.jpg"
            assigned = self.root / "assigned.jpg"
            original.touch()
            assigned.touch()
            engine = Mock()
            engine.supports_wallpaper.return_value = True
            engine.get_wallpaper.return_value = str(original)
            session = WallpaperSession(detector, engine, self.root)
            session.tick({"ubisoft-123": str(assigned)})
            engine.set_wallpaper.assert_called_once_with(assigned.resolve())

    def test_ubisoft_uninstall_fallback_and_auto_off(self):
        root = self.folder("Installed")
        rows = [("Uplay Install 42", {"DisplayName": "Title", "InstallLocation": str(root)})]
        self.assertEqual(list(UbisoftLibrary(entries=[], uninstall=rows).games())[0]["appid"], "ubisoft-42")
        self.assertEqual(list(UbisoftLibrary(entries=[], uninstall=rows, auto_detect=False).games()), [])

    def test_ea_registry_metadata_and_paths_exclude_client(self):
        root = self.folder("EA Games")
        game = root / "Game"
        (game / "__Installer").mkdir(parents=True)
        (game / "__Installer" / "installerdata.xml").write_text("<game/>")
        client = self.folder("EA Desktop")
        adapter = EALibrary(entries=[("Game", {"Install Dir": str(game)}),
                                     ("EA Desktop", {"Install Dir": str(client)})],
                            uninstall=[("EA Desktop", {"Publisher": "Electronic Arts",
                                                        "DisplayName": "EA Desktop",
                                                        "InstallLocation": str(client)})],
                            standard_paths=[root], additional_paths=[str(root)])
        detector = GameDetector(libraries=[adapter])
        self.assertEqual(len(detector.games), 1)
        self.assertEqual(detector.games[0]["store"], "ea")
        self.assertTrue(valid_game_id(detector.games[0]["appid"]))
        offline = EALibrary(entries=[], uninstall=[], auto_detect=False, additional_paths=[str(root)])
        self.assertEqual(len(list(offline.games())), 1)

    def test_battlenet_registry_and_build_marker(self):
        game = self.folder("Overwatch")
        (game / ".build.info").touch()
        activision = self.folder("Call of Duty")
        (activision / ".build.info").touch()
        client = self.folder("Battle.net")
        (client / ".build.info").touch()
        wrong = self.folder("Not a game")
        rows = [
            ("Overwatch", {"DisplayName": "Overwatch", "Publisher": "Blizzard Entertainment",
                           "InstallLocation": str(game), "UninstallString": "Blizzard Uninstaller.exe --uid=Pro"}),
            ("COD", {"DisplayName": "Call of Duty", "Publisher": "Activision",
                     "InstallLocation": str(activision), "UninstallString": "Blizzard Uninstaller.exe --uid COD"}),
            ("Battle.net", {"DisplayName": "Battle.net", "Publisher": "Blizzard Entertainment",
                            "InstallLocation": str(client)}),
            ("wrong", {"DisplayName": "wrong", "Publisher": "Blizzard Entertainment",
                       "InstallLocation": str(wrong)}),
        ]
        detector = GameDetector(libraries=[BattleNetLibrary(uninstall=rows, standard_paths=[])])
        self.assertEqual({g["name"] for g in detector.games}, {"Overwatch", "Call of Duty"})
        self.assertTrue(all(valid_game_id(g["appid"]) for g in detector.games))

    def xbox_config(self, root, name="Xbox Demo", executable="bin\\demo.exe", extra=""):
        content = root / "Content"
        content.mkdir(parents=True, exist_ok=True)
        (content / "MicrosoftGame.config").write_text(
            '<Game configVersion="1"><Identity Name="Example.Title" Publisher="CN=Example"/>'
            '<ExecutableList><Executable Name="' + executable + '" TargetDeviceFamily="PC" Id="Game"/>'
            + extra + '</ExecutableList><ShellVisuals DefaultDisplayName="' + name + '"/></Game>',
            encoding="utf-8")
        return content

    def test_xbox_gdk_multi_drive_and_exact_executable(self):
        library = self.folder("drive D/XboxGames")
        content = self.xbox_config(library / "Title")
        (content / "bin").mkdir()
        (content / "bin/demo.exe").touch()
        other = self.folder("drive E/XboxGames/Other")
        (other / "app.exe").touch()
        detector = GameDetector(libraries=[XboxLibrary(standard_paths=[library, other.parent])])
        self.assertEqual(len(detector.games), 1)
        game = detector.games[0]
        self.assertEqual(game["name"], "Xbox Demo")
        self.assertTrue(valid_game_id(game["appid"]))
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"exe": str(content / "different.exe")})]):
            self.assertEqual(detector.detect_games(), [])
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"exe": str(content / "bin/demo.exe")})]):
            self.assertEqual(detector.detect_games(), [game])
        self.assertEqual(list(XboxLibrary(auto_detect=False, standard_paths=[library]).games()), [])
        self.assertEqual(list(XboxLibrary(auto_detect=False, additional_paths=[str(library)]).games())[0]["appid"],
                         game["appid"])

    def test_xbox_rejects_bad_xml_and_escaping_paths(self):
        bad = self.folder("bad")
        content = self.xbox_config(bad, executable="..\\escape.exe",
                                   extra='<Executable Name="dev.exe" IsDevOnly="true"/>')
        self.assertEqual(list(XboxLibrary(auto_detect=False, additional_paths=[str(bad)]).games()), [])
        self.assertIsNone(relative_executable(content.resolve(), "C:\\outside.exe"))
        self.assertIsNone(relative_executable(content.resolve(), "x.exe:evil.exe"))
        file = content / "MicrosoftGame.config"
        file.write_text('<!DOCTYPE Game [<!ENTITY x "x">]><Game>&x;</Game>', encoding="utf-16")
        self.assertIsNone(read_game_xml(file))

    def test_manual_games_multiple_exes_same_directory_exact_match_and_persistence(self):
        folder = self.folder("Independent")
        one = folder / "first.exe"
        two = folder / "second.exe"
        for path in (one, two):
            path.touch()
        entries = [{"name": "First", "executable": str(one)},
                   {"name": "Second", "executable": str(two)},
                   {"name": "Duplicate", "executable": str(two)},
                   {"name": "Invalid", "executable": "relative.exe"}]
        path = self.root / "config.json"
        config = load_config(path)
        config["manual_games"] = entries
        write_config(path, config)
        restored = load_config(path)
        self.assertEqual(len(restored["manual_games"]), 2)
        self.assertEqual(set(restored["game_libraries"]), set(DISCOVERY_STORES))
        detector = GameDetector(libraries=[ManualLibrary(restored["manual_games"])])
        self.assertEqual(len(detector.games), 2)
        self.assertTrue(all(valid_game_id(g["appid"]) for g in detector.games))
        with patch("game_detector.psutil.process_iter", return_value=[Mock(info={"exe": str(two)})]):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["Second"])
        one.unlink()
        self.assertEqual(len(normalize_manual_games(restored["manual_games"])), 2)
        self.assertEqual(len(detector.load_games()), 1)

    def test_automatic_uninstall_query_single_and_default_adapters(self):
        preferences = {store: {"auto_detect": False} for store in DISCOVERY_STORES}
        with patch("game_detector.uninstall_records", return_value=[]) as query:
            detector = GameDetector(self.root, preferences=preferences)
            query.assert_not_called()
            self.assertEqual(len(detector.libraries), 8)
            self.assertEqual(detector.games, [])
        preferences["ubisoft"]["auto_detect"] = True
        with patch("game_detector.uninstall_records", return_value=[]) as query, \
                patch("other_libraries.registry_subkeys", return_value=[]):
            GameDetector(self.root, preferences=preferences)
            query.assert_called_once()
