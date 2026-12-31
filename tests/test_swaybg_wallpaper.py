"""No renderer is started by these fixtures; exercise ownership and cleanup."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from PIL import Image
from swaybg_wallpaper import SwaybgWallpaper
from wallpaper_images import Monitor
from wallpaper_session import WallpaperSession


class SwaybgTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.first = self.root / "game.jpg"
        self.second = self.root / "next.png"
        Image.new("RGB", (4, 6), "red").save(self.first)
        Image.new("RGB", (4, 6), "green").save(self.second)
        self.outputs = {"HDMI-A-1": Monitor("HDMI-A-1", 0, 0, 1080, 1920),
                        "DP-3": Monitor("DP-3", 1080, 0, 3440, 1440)}
        self.process = Mock()
        self.process.poll.return_value = None
        self.popen = Mock(return_value=self.process)
        self.engine = SwaybgWallpaper("HDMI-A-1", screens=lambda: self.outputs,
                                      executable="/usr/bin/swaybg", popen=self.popen, wait=lambda _: None)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.engine._token is not None:
            self.engine.restore_wallpaper(self.engine._token)

    def test_select_one_output_and_restore_on_game_close(self):
        detector = Mock()
        game = {"appid": "1", "name": "Demo"}
        detector.detect_games.side_effect = [[game], [game], []]
        session = WallpaperSession(detector, self.engine, self.root)
        associations = {"1": str(self.first)}
        session.tick(associations)
        command = self.popen.call_args.args[0]
        self.assertEqual(command[3:6], ["/usr/bin/swaybg", "-o", "HDMI-A-1"])
        self.assertEqual(command[-2:], ["-m", "fill"])
        path = Path(command[-3])
        self.assertTrue(path.is_file())
        with Image.open(path) as image:
            self.assertEqual(image.format, "PNG")
        session.tick(associations)
        self.popen.assert_called_once()
        session.tick(associations)
        self.process.terminate.assert_called_once()
        self.assertFalse(path.exists())
        self.assertIsNone(session.original_wallpaper)

    def test_missing_output_does_not_start_renderer(self):
        self.engine.monitor = "DP-9"
        with self.assertRaises(OSError):
            self.engine.get_wallpaper()
        self.popen.assert_not_called()

    def test_failed_switch_preserves_running_renderer(self):
        token = self.engine.get_wallpaper()
        self.engine.set_wallpaper(self.first)
        previous_file = Path(self.popen.call_args.args[0][-3])
        failed = Mock()
        failed.poll.return_value = 1
        self.popen.return_value = failed
        with self.assertRaises(OSError):
            self.engine.set_wallpaper(self.second)
        self.assertIs(self.engine.process, self.process)
        self.process.terminate.assert_not_called()
        self.assertTrue(previous_file.exists())
        self.engine.restore_wallpaper(token)

    def test_switch_terminates_only_previous_owned_process(self):
        token = self.engine.get_wallpaper()
        self.engine.set_wallpaper(self.first)
        new = Mock()
        new.poll.return_value = None
        self.popen.return_value = new
        self.engine.set_wallpaper(self.second)
        self.process.terminate.assert_called_once()
        new.terminate.assert_not_called()
        self.engine.restore_wallpaper(token)
        new.terminate.assert_called_once()

    def test_removed_monitor_stops_owned_process(self):
        self.engine.get_wallpaper()
        self.engine.set_wallpaper(self.first)
        del self.outputs["HDMI-A-1"]
        self.assertFalse(self.engine.is_active())
        self.process.terminate.assert_called_once()
        self.assertIsNone(self.engine.process)

    def test_invalid_image_fails_before_renderer(self):
        self.engine.get_wallpaper()
        bad = self.root / "bad.png"
        bad.write_text("invalid")
        with self.assertRaises(ValueError):
            self.engine.set_wallpaper(bad)
        self.popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
