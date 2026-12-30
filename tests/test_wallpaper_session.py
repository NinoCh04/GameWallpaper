import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from wallpaper_session import WallpaperSession


class WallpaperSessionTests(unittest.TestCase):
    def setUp(self):
        from i18n import set_language, get_language
        self.addCleanup(set_language, get_language())
        set_language("it")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.original = self.root / "original.pkg"
        self.ck3 = self.root / "ck3.png"
        self.hades = self.root / "hades.jpg"
        for path in (self.original, self.ck3, self.hades):
            path.touch()
        self.detector = Mock()
        self.engine = Mock()
        self.engine.get_wallpaper.return_value = str(self.original)
        self.engine.supports_wallpaper.return_value = True
        self.engine.restore_wallpaper.side_effect = lambda path: self.engine.set_wallpaper(path)
        self.session = WallpaperSession(self.detector, self.engine, self.root)
        self.games = {"1": self.ck3.name, "2": str(self.hades)}
        self.game1 = {"appid": "1", "name": "CK3"}
        self.game2 = {"appid": "2", "name": "Hades"}

    def tick(self, *games):
        self.detector.detect_games.return_value = list(games)
        return self.session.tick(self.games)

    def test_apply_once_and_restore(self):
        self.tick(self.game1)
        self.tick(self.game1)
        self.assertTrue(Path(self.engine.set_wallpaper.call_args.args[0]).samefile(self.ck3))
        self.tick()
        self.engine.set_wallpaper.assert_called_with(str(self.original))
        self.assertIsNone(self.session.original_wallpaper)

    def test_no_backend_still_detects_games(self):
        self.session.engine = None
        self.assertIn("Motore", self.tick(self.game1))
        self.assertEqual(self.session.last_running, [self.game1])
        self.engine.set_wallpaper.assert_not_called()

    def test_unsupported_wallpaper_leaves_association_intact(self):
        self.engine.supports_wallpaper.return_value = False
        self.assertIn("CK3", self.tick(self.game1))
        self.engine.get_wallpaper.assert_not_called()
        self.engine.set_wallpaper.assert_not_called()
        self.assertEqual(self.games["1"], self.ck3.name)

    def test_missing_wallpaper_reports_game(self):
        self.ck3.unlink()
        self.assertIn("CK3", self.tick(self.game1))
        self.engine.set_wallpaper.assert_not_called()

    def test_unavailable_original_does_not_change_wallpaper(self):
        self.engine.get_wallpaper.return_value = None
        self.assertIn("Impossibile", self.tick(self.game1))
        self.engine.set_wallpaper.assert_not_called()

    def test_switch_preserves_original_and_prefers_active_game(self):
        self.tick(self.game2)
        self.tick(self.game1, self.game2)
        self.assertTrue(Path(self.engine.set_wallpaper.call_args.args[0]).samefile(self.hades))
        self.tick(self.game1)
        self.assertTrue(Path(self.engine.set_wallpaper.call_args.args[0]).samefile(self.ck3))
        self.tick()
        self.engine.set_wallpaper.assert_called_with(str(self.original))
        self.engine.get_wallpaper.assert_called_once()

    def test_changed_association_is_applied(self):
        self.tick(self.game1)
        self.games["1"] = self.hades.name
        self.tick(self.game1)
        self.assertTrue(Path(self.engine.set_wallpaper.call_args.args[0]).samefile(self.hades))
        self.engine.get_wallpaper.assert_called_once()

    def test_failed_restore_keeps_original_for_retry(self):
        self.tick(self.game1)
        self.engine.set_wallpaper.side_effect = OSError("failed")
        with self.assertRaises(OSError):
            self.tick()
        self.assertEqual(self.session.original_wallpaper, str(self.original))
        self.engine.set_wallpaper.side_effect = None
        self.tick()
        self.assertIsNone(self.session.original_wallpaper)

    def test_failed_apply_keeps_original_for_restore(self):
        self.engine.set_wallpaper.side_effect = OSError("failed")
        with self.assertRaises(OSError):
            self.tick(self.game1)
        self.engine.set_wallpaper.side_effect = None
        self.tick()
        self.engine.set_wallpaper.assert_called_with(str(self.original))
        self.assertIsNone(self.session.original_wallpaper)


if __name__ == "__main__":
    unittest.main()
