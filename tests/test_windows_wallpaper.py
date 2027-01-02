"""Pure test double and Windows-only read-only COM smoke test."""
from contextlib import contextmanager
import tempfile
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

from PIL import Image

from windows_wallpaper import DesktopWallpaperAPI, Monitor, WindowsWallpaper, check_hresult


class FakeDesktop:
    def __init__(self, original, other):
        self.images = {"portrait": str(original), "landscape": str(other)}
        self.connected = [
            Monitor("portrait", 3440, 0, 1080, 1920),
            Monitor("landscape", 0, 0, 3440, 1440),
        ]
        self.calls = []
        self.slideshow = 0
        self.fit = 4
        self.fail = False

    @contextmanager
    def open(self):
        yield self

    def monitors(self):
        return self.connected[:]

    def get_wallpaper(self, monitor):
        return self.images[monitor]

    def set_wallpaper(self, monitor, path):
        if self.fail:
            raise OSError("test failure")
        self.calls.append((monitor, str(path)))
        self.images[monitor] = str(path)

    def status(self):
        return self.slideshow

    def position(self):
        return self.fit


class NativeWallpaperTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.original = self.make_image("original.png", "red")
        self.other = self.make_image("other.png", "blue")
        self.game = self.make_image("game.png", "green")
        self.api = FakeDesktop(self.original, self.other)
        self.picture = Mock(return_value=True)
        self.running = Mock(return_value=False)
        self.backend = WindowsWallpaper("portrait", self.root, self.api.open,
                                          self.picture, self.running)

    def make_image(self, name, color):
        path = self.root / name
        Image.new("RGB", (16, 24), color).save(path)
        return path.resolve()

    def test_setup_readiness_never_copies_or_changes_wallpaper(self):
        self.backend.lively_is_running = lambda: False
        self.assertEqual([m.id for m in self.backend.setup_monitors()], ["portrait", "landscape"])
        self.api.images["portrait"] = str(self.root / "missing.png")
        self.assertEqual([m.id for m in self.backend.setup_monitors()], ["landscape"])
        self.api.slideshow = 2
        self.assertEqual(self.backend.setup_monitors(), [])
        self.api.slideshow = 0
        self.running.return_value = True
        self.assertEqual(self.backend.setup_monitors(), [])
        self.running.return_value = False
        self.backend.lively_is_running = lambda: True
        self.assertEqual(self.backend.setup_monitors(), [])
        self.assertEqual(self.api.calls, [])
        self.assertFalse(self.backend.state_dir.exists())
        self.assertIsNone(self.backend.original)

    def test_only_selected_monitor_changes_and_restores(self):
        original = self.backend.get_wallpaper()
        self.assertEqual(original, str(self.original))
        self.backend.set_wallpaper(self.game)
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.calls, [("portrait", str(self.game)),
                                          ("portrait", str(self.original))])
        self.assertEqual(self.api.images["landscape"], str(self.other))
        self.assertFalse(list(self.backend.state_dir.glob("original-*")))

    def test_no_target_or_disconnected_monitor_never_applies(self):
        for target in (None, "", "missing"):
            with self.subTest(target=target):
                self.backend.monitor = target
                with self.assertRaises(OSError):
                    self.backend.get_wallpaper()
        self.assertEqual(self.api.calls, [])

    def test_blocks_slideshow_span_spotlight_and_wallpaper_engine(self):
        for slide, position, picture, running in (
            (2, 4, True, False), (4, 4, True, False),
            (0, 5, True, False), (0, 4, False, False),
            (0, 4, True, True),
        ):
            with self.subTest(slide=slide, position=position, picture=picture, engine=running):
                self.api.slideshow, self.api.fit = slide, position
                self.picture.return_value, self.running.return_value = picture, running
                with self.assertRaises(OSError):
                    self.backend.get_wallpaper()
        self.assertEqual(self.api.calls, [])

    def test_missing_original_is_not_replaced(self):
        self.api.images["portrait"] = ""
        self.assertIsNone(self.backend.get_wallpaper())
        with self.assertRaises(OSError):
            self.backend.set_wallpaper(self.game)
        self.assertEqual(self.api.calls, [])

    def test_animated_and_corrupt_asset_are_not_applied(self):
        original = self.backend.get_wallpaper()
        self.assertFalse(self.backend.supports_wallpaper("scene.pkg"))
        self.assertFalse(self.backend.supports_wallpaper("video.mp4"))
        invalid = self.root / "bad.png"
        invalid.write_text("invalid")
        with self.assertRaises(ValueError):
            self.backend.set_wallpaper(invalid)
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.calls, [])

    def test_native_webp_conversion_retained(self):
        webp = self.make_image("image.webp", "yellow")
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(webp)
        converted = Path(self.api.images["portrait"])
        self.assertEqual(converted.suffix, ".png")
        with Image.open(converted) as image:
            self.assertEqual(image.size, (16, 24))
        self.backend.restore_wallpaper(original)

    def test_backup_if_windows_overwrites_original_cache(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.game)
        self.make_image("original.png", "black")
        self.backend.restore_wallpaper(original)
        restored = Path(self.api.images["portrait"])
        self.assertNotEqual(restored, self.original)
        with Image.open(restored) as image:
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
        self.assertTrue(restored.is_file())

    def test_external_change_is_not_overwritten(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.game)
        self.api.images["portrait"] = str(self.other)
        with self.assertRaises(OSError):
            self.backend.set_wallpaper(self.original)
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.calls, [("portrait", str(self.game))])
        self.assertEqual(self.api.images["portrait"], str(self.other))

    def test_external_change_at_same_path_is_not_overwritten(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.game)
        self.make_image("game.png", "purple")
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.calls, [("portrait", str(self.game))])
        self.assertEqual(self.api.images["portrait"], str(self.game))

    def test_failed_first_apply_can_be_retried(self):
        original = self.backend.get_wallpaper()
        self.api.fail = True
        with self.assertRaises(OSError):
            self.backend.set_wallpaper(self.game)
        self.api.fail = False
        self.backend.set_wallpaper(self.game)
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.images["portrait"], str(self.original))

    def test_monitor_disconnect_keeps_original_for_retry(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.game)
        monitor = self.api.connected.pop(0)
        with self.assertRaises(OSError):
            self.backend.restore_wallpaper(original)
        self.assertTrue(self.backend.backup.is_file())
        self.api.connected.append(monitor)
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.images["portrait"], str(self.original))

    def test_failed_apply_and_restore_are_retryable(self):
        original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.game)
        self.api.fail = True
        with self.assertRaises(OSError):
            self.backend.restore_wallpaper(original)
        self.assertTrue(self.backend.backup.is_file())
        self.api.fail = False
        self.backend.restore_wallpaper(original)
        self.assertEqual(self.api.images["portrait"], str(self.original))

    def test_hresult_signed_and_s_false(self):
        check_hresult(1, "test")
        with self.assertRaisesRegex(OSError, "80070005"):
            check_hresult(0x80070005, "test")

    @unittest.skipUnless(sys.platform == "win32", "read-only Windows COM integration")
    def test_real_com_read_only(self):
        # Headless CI can have no attached display. The COM class and count
        # must still be callable; never modify a user's actual desktop in CI.
        with DesktopWallpaperAPI.open() as api:
            monitors = api.monitors()
            if not monitors:
                self.skipTest("No attached Windows desktop monitor")
            self.assertEqual(len({m.id for m in monitors}), len(monitors))
            for monitor in monitors:
                self.assertTrue(monitor.id and monitor.width > 0 and monitor.height > 0)
                self.assertIsInstance(api.get_wallpaper(monitor.id), str)
            self.assertIsInstance(api.status(), int)
            self.assertIn(api.position(), range(6))
