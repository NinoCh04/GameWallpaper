import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from wallpaper_setup import BackendOption, candidates, suggested_monitor


class WallpaperSetupTests(unittest.TestCase):
    def test_only_ready_backends_and_preferred_order(self):
        native = Mock()
        native.setup_monitors.return_value = [SimpleNamespace(id="display")]
        lively = Mock()
        lively.setup_monitors.return_value = []
        we = Mock()
        we.setup_monitors.return_value = [0, 3]
        engines = {"native": native, "lively": lively, "wallpaper_engine": we}
        factory = Mock(side_effect=lambda kind: engines[kind])
        options = candidates(factory, "wallpaper_engine")
        self.assertEqual([o.kind for o in options], ["wallpaper_engine", "native"])
        self.assertEqual([call.args[0] for call in factory.call_args_list],
                         ["wallpaper_engine", "native", "lively"])
        for engine in engines.values():
            engine.get_wallpaper.assert_not_called()
            engine.set_wallpaper.assert_not_called()
            engine.restore_wallpaper.assert_not_called()

    def test_unavailable_backend_does_not_prevent_other_options(self):
        engine = Mock()
        engine.setup_monitors.return_value = [0]
        def factory(kind):
            if kind == "wallpaper_engine":
                return engine
            raise OSError("not ready")
        self.assertEqual(candidates(factory, "native"), (BackendOption("wallpaper_engine", (0,)),))

    def test_multi_monitor_does_not_infer_default_wallpaper_engine_index(self):
        config = {"wallpaper_backend": "native", "monitor": 1, "native_monitor": None}
        option = BackendOption("wallpaper_engine", (0, 1))
        self.assertIsNone(suggested_monitor(option, config))
        self.assertEqual(suggested_monitor(BackendOption("wallpaper_engine", (0,)), config), 0)
        config["wallpaper_backend"] = "wallpaper_engine"
        self.assertEqual(suggested_monitor(option, config), 1)
        config["monitor"] = 9
        self.assertIsNone(suggested_monitor(option, config))
