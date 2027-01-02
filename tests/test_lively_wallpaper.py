import json
from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from lively_wallpaper import LivelyWallpaper, LivelyPending
from windows_wallpaper import Monitor
from wallpaper_session import WallpaperSession


class LivelyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.local = Path(self.temp.name).resolve()
        self.root = self.local / "Lively Wallpaper"
        self.library = self.root / "Library"
        self.install = self.library / "wallpapers"
        self.install.mkdir(parents=True)
        self.a = self.entry("A-original")
        self.b = self.entry("B-original")
        self.original = {"monitor-a": self.a, "monitor-b": self.b}
        self.projects = self.original.copy()
        self.indices = {"monitor-a": 1, "monitor-b": 2}
        self.monitors = [Monitor("monitor-a", 0, 0, 1920, 1080), Monitor("monitor-b", 1920, 0, 1080, 1920)]
        self.write_layout()
        self.settings()
        self.image = self.local / "game.png"
        Image.new("RGB", (10, 10), "red").save(self.image)
        self.calls = []
        self.now = 0
        self.proc = (self.local / "Lively.exe", 42, 12.0)
        self.engine = LivelyWallpaper("monitor-b", self.local, local=self.local,
            process=lambda: self.proc, api_factory=self.api, indices=lambda: self.indices.copy(),
            command=self.command, competing=lambda: False, clock=lambda: self.now)

    def entry(self, name):
        project = self.install / name
        project.mkdir()
        (project / "index.html").write_text("<html></html>")
        (project / "LivelyInfo.json").write_text(json.dumps({"FileName":"index.html","Type":1,"IsAbsolutePath":False}))
        return project

    def settings(self, mode=0):
        (self.root / "Settings.json").write_text(json.dumps({"WallpaperArrangement":mode,"WallpaperDir":str(self.library)}))

    def write_layout(self):
        (self.root / "WallpaperLayout.json").write_text(json.dumps([
            {"LivelyScreen":{"DeviceId":identity,"Index":self.indices[identity]}, "LivelyInfoPath":str(project)}
            for identity, project in self.projects.items() if identity in self.indices]))

    @contextmanager
    def api(self):
        class API:
            def monitors(inner):
                return self.monitors
        yield API()

    def command(self, executable, project, index):
        self.calls.append((project, index))

    def complete(self):
        project, index = self.calls[-1]
        identity = next(key for key, value in self.indices.items() if index == value)
        self.projects[identity] = project
        self.write_layout()

    def test_setup_excludes_pending_recovery_without_command(self):
        self.assertEqual(len(self.engine.setup_monitors()), 2)
        self.engine.recovery.write_text("{}")
        self.assertEqual(self.engine.setup_monitors(), [])
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.engine.original)

    def test_apply_confirm_restore_preserves_other_display(self):
        self.assertEqual(len(self.engine.available_monitors()), 2)
        original = self.engine.get_wallpaper()
        with self.assertRaises(OSError):
            self.engine.set_wallpaper(self.image)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][1], 2)
        with self.assertRaises(OSError):
            self.engine.set_wallpaper(self.image)
        self.assertEqual(len(self.calls), 1)
        self.complete()
        self.engine.set_wallpaper(self.image)
        self.assertEqual(self.projects["monitor-a"], self.a)
        with self.assertRaises(OSError):
            self.engine.restore_wallpaper(original)
        self.complete()
        self.engine.restore_wallpaper(original)
        self.assertEqual(self.projects, self.original)
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(self.engine.recovery.exists())

    def test_external_change_does_not_restore_over_new_wallpaper(self):
        original = self.engine.get_wallpaper()
        with self.assertRaises(OSError):
            self.engine.set_wallpaper(self.image)
        self.complete()
        self.engine.set_wallpaper(self.image)
        self.projects["monitor-b"] = self.entry("external")
        self.write_layout()
        self.engine.restore_wallpaper(original)
        self.assertEqual(len(self.calls), 1)

    def test_shared_modes_and_stale_indices_refused(self):
        self.settings(1)
        with self.assertRaises(OSError):
            self.engine.get_wallpaper()
        self.settings()
        self.indices = {"monitor-a":2,"monitor-b":1}
        with self.assertRaises(OSError):
            self.engine.get_wallpaper()
        self.assertFalse(self.calls)

    def test_missing_original_refused(self):
        del self.projects["monitor-b"]
        self.write_layout()
        with self.assertRaises(OSError):
            self.engine.get_wallpaper()
        self.assertEqual(len(self.engine.available_monitors()), 1)
        self.assertFalse(self.calls)

    def test_timeout_does_not_repeat_command(self):
        self.engine.get_wallpaper()
        with self.assertRaises(OSError):
            self.engine.set_wallpaper(self.image)
        self.now = 30
        for _ in range(2):
            with self.assertRaises(OSError):
                self.engine.set_wallpaper(self.image)
        self.assertEqual(len(self.calls), 1)

    def test_restart_and_other_monitor_change_refused(self):
        self.engine.get_wallpaper()
        self.proc = (self.proc[0], 43, 13.0)
        with self.assertRaises(OSError):
            self.engine.set_wallpaper(self.image)
        self.assertFalse(self.calls)

    def test_config_preserves_separate_identity(self):
        from app_config import default_config, read_config, write_config
        path = self.local / "game-config.json"
        config = {**default_config(), "wallpaper_backend":"lively", "lively_monitor":"monitor-b",
                  "monitor":7, "native_monitor":"monitor-a"}
        write_config(path, config)
        self.assertEqual(read_config(path), config)

    def test_quick_game_exit_waits_for_apply_then_restores(self):
        class Detector:
            active = [{"appid":"1","name":"Demo"}]
            def detect_games(inner):
                return inner.active
        detector = Detector()
        session = WallpaperSession(detector, self.engine, self.local)
        mapping = {"1": str(self.image)}
        with self.assertRaises(LivelyPending):
            session.tick(mapping)
        self.assertTrue(self.engine.recovery.is_file())
        detector.active = []
        with self.assertRaises(LivelyPending):
            session.tick(mapping)
        self.assertEqual(len(self.calls), 1)
        self.complete()
        with self.assertRaises(LivelyPending):
            session.tick(mapping)
        self.complete()
        session.tick(mapping)
        self.assertIsNone(session.original_wallpaper)
        self.assertEqual(self.projects, self.original)

    def test_interrupted_session_requires_manual_recovery(self):
        self.engine.get_wallpaper()
        with self.assertRaises(LivelyPending):
            self.engine.set_wallpaper(self.image)
        self.complete()
        self.assertTrue(self.engine.recovery.is_file())
        fresh = LivelyWallpaper("monitor-b", self.local, local=self.local,
            process=lambda: self.proc, api_factory=self.api, indices=lambda: self.indices.copy(),
            command=self.command, competing=lambda: False)
        with self.assertRaises(OSError):
            fresh.get_wallpaper()
        self.assertEqual(len(self.calls), 1)
