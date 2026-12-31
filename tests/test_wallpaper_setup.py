"""Portable setup policy tests: no actual desktop service is started."""
import unittest
from unittest.mock import Mock, patch

from wallpaper_images import Monitor
from wallpaper_setup import BackendOption, candidates, suggested_monitor


class WallpaperSetupTests(unittest.TestCase):
    def setUp(self):
        self.portrait = Monitor("vertical", 0, 0, 1080, 1920)
        self.landscape = Monitor("main", 1080, 0, 3440, 1440)
        self.backends = {}

    def add(self, kind, monitors):
        engine = Mock()
        engine.setup_monitors.return_value = monitors
        self.backends[kind] = engine
        return engine

    def factory(self, kind):
        if kind not in self.backends:
            raise OSError("unavailable")
        return self.backends[kind]

    def test_linux_finds_swaybg_when_saved_awww_is_unavailable(self):
        engine = self.add("swaybg", [self.portrait, self.landscape])
        options = candidates(self.factory, linux=True, preferred="awww")
        self.assertEqual([o.kind for o in options], ["swaybg"])
        self.assertIsNone(suggested_monitor(options[0], {"wallpaper_backend": "awww", "linux_monitor": None}))
        engine.get_wallpaper.assert_not_called()
        engine.set_wallpaper.assert_not_called()

    def test_windows_uses_ready_external_backend_when_native_not_ready(self):
        self.add("native", [])
        engine = self.add("wallpaper_engine", [0, 1])
        options = candidates(self.factory, linux=False, preferred="native")
        self.assertEqual([o.kind for o in options], ["wallpaper_engine"])
        self.assertIsNone(suggested_monitor(options[0], {"wallpaper_backend": "native", "monitor": 1}))
        engine.set_wallpaper.assert_not_called()

    def test_single_monitor_preselected_and_saved_backend_preserved(self):
        self.add("swaybg", [self.portrait])
        self.add("awww", [self.portrait, self.landscape])
        options = candidates(self.factory, linux=True, preferred="awww")
        self.assertEqual([o.kind for o in options], ["awww", "swaybg"])
        config = {"wallpaper_backend": "awww", "linux_monitor": "main"}
        self.assertEqual(suggested_monitor(options[0], config), "main")
        self.assertEqual(suggested_monitor(options[1], config), "vertical")

    def test_no_choice_if_unavailable_or_disconnected(self):
        self.assertEqual(candidates(self.factory, linux=False, preferred="native"), ())
        option = BackendOption("native", (self.portrait, self.landscape))
        self.assertIsNone(suggested_monitor(option, {"wallpaper_backend": "native", "native_monitor": "removed"}))


if __name__ == "__main__":
    unittest.main()
