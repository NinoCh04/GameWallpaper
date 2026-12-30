import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from chatgpt_web import DownloadTracker, fit_candidate, load_candidate, wallpaper_prompt, web_provider


class ChatGPTWebTests(unittest.TestCase):
    def setUp(self):
        from i18n import set_language, get_language
        self.addCleanup(set_language, get_language())
        set_language("it")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def image_file(self, name="wallpaper.png", size=(90, 160), color="blue"):
        path = self.folder / name
        Image.new("RGB", size, color).save(path)
        return path

    def test_only_supported_web_providers(self):
        self.assertEqual(web_provider("chatgpt")[0], "ChatGPT")
        self.assertEqual(web_provider("gemini"), ("Gemini", "https://gemini.google.com/app"))
        with self.assertRaises(ValueError):
            web_provider("claude")
        with self.assertRaises(ValueError):
            web_provider("https://example.com")

    def test_prompt_uses_monitor_ratio_and_original_credits(self):
        prompt = wallpaper_prompt("Demo", (1080, 1920))
        self.assertIn("Demo", prompt)
        self.assertIn("9:16", prompt)
        self.assertIn("1080 × 1920", prompt)
        self.assertIn("crediti originali", prompt)
        self.assertIn("3:4", wallpaper_prompt("Demo", (768, 1024)))
        with self.assertRaises(ValueError):
            wallpaper_prompt("Demo", (0, 0))

    def test_tracker_only_new_stable_images(self):
        old = self.image_file("old.png")
        tracker = DownloadTracker(self.folder)
        new = self.image_file("new.png")
        (self.folder / "some.png.crdownload").write_bytes(b"partial")
        (self.folder / "file.txt").write_text("nothing")
        self.assertEqual(tracker.poll(), [])
        self.assertEqual(tracker.poll(), [new])
        self.assertNotIn(old, tracker.poll())

    def test_tracker_waits_after_file_changes_and_removes_deleted(self):
        tracker = DownloadTracker(self.folder)
        path = self.folder / "download.png"
        path.write_bytes(b"partial")
        self.assertEqual(tracker.poll(), [])
        self.image_file(path.name, color="red")
        self.assertEqual(tracker.poll(), [])
        self.assertEqual(tracker.poll(), [path])
        path.unlink()
        self.assertEqual(tracker.poll(), [])

    def test_tracker_accepts_overwritten_file_and_ignores_subfolder(self):
        old = self.image_file()
        tracker = DownloadTracker(self.folder)
        old.write_bytes(b"new")
        nested = self.folder / "nested"
        nested.mkdir()
        Image.new("RGB", (90, 160)).save(nested / "other.png")
        self.assertEqual(tracker.poll(), [])
        self.assertEqual(tracker.poll(), [old])

    def test_load_and_fit_no_changes_when_exact_size(self):
        path = self.image_file(size=(360, 640))
        image = load_candidate(path)
        result = fit_candidate(image, (360, 640))
        self.assertIsNone(ImageChops.difference(image, result).getbbox())

    def test_fit_crops_without_bars(self):
        original = Image.new("RGB", (400, 600), (10, 20, 30))
        result = fit_candidate(original, (360, 640))
        self.assertEqual(result.size, (360, 640))
        self.assertEqual(result.getextrema(), ((10, 10), (20, 20), (30, 30)))

    def test_reject_invalid_landscape_transparent_and_animated(self):
        landscape = self.image_file("landscape.png", size=(200, 100))
        with self.assertRaises(ValueError):
            load_candidate(landscape)
        bad = self.folder / "bad.png"
        bad.write_bytes(b"invalid")
        with self.assertRaises(OSError):
            load_candidate(bad)
        alpha = self.folder / "alpha.png"
        Image.new("RGBA", (90, 160), (10, 20, 30, 20)).save(alpha)
        with self.assertRaises(ValueError):
            load_candidate(alpha)
        anim = self.folder / "anim.webp"
        frames = [Image.new("RGB", (90, 160), c) for c in ("red", "blue")]
        frames[0].save(anim, save_all=True, append_images=frames[1:], duration=100)
        with self.assertRaises(ValueError):
            load_candidate(anim)

    def test_horizontal_and_square_candidates(self):
        horizontal = self.image_file("horizontal.png", (320, 180))
        self.assertEqual(fit_candidate(load_candidate(horizontal, (1920, 1080)), (640, 360)).size, (640, 360))
        with self.assertRaises(ValueError):
            fit_candidate(Image.new("RGB", (180, 320)), (640, 360))
        square = self.image_file("square.png", (128, 128))
        self.assertEqual(fit_candidate(load_candidate(square, (1080, 1080)), (320, 320)).size, (320, 320))
