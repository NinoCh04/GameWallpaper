import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops

from app_config import default_config, set_association, restore_previous_artwork
from wallpaper_repair import (can_repair, load_wallpaper, repair_rectangle,
                              save_repaired_wallpaper, selection_box)


class RepairTests(unittest.TestCase):
    def setUp(self):
        from i18n import set_language, get_language
        self.addCleanup(set_language, get_language())
        set_language("it")

    def artwork(self):
        image = Image.new("RGB", (240, 400), (35, 65, 92))
        image.paste("white", (4, 385, 40, 395))
        image.paste("red", (80, 120, 160, 160))
        return image

    def test_drag_reversed_and_clamped(self):
        self.assertEqual(selection_box((22.2, 396.1, -3, 382), (240, 400)),
                         (0, 382, 23, 397))
        for box in ((1, 1, 1, 1), (0, 0, 240, 400), (0, 0, float("nan"), 10)):
            with self.assertRaises(ValueError):
                selection_box(box, (240, 400))

    def test_small_pillow_repair_preserves_every_other_pixel(self):
        source = self.artwork()
        with patch.dict("sys.modules", {"cv2": None}):
            repaired, method = repair_rectangle(source, (2, 383, 42, 397))
        self.assertEqual(method, "Pillow")
        self.assertEqual(repaired.size, source.size)
        difference = ImageChops.difference(source, repaired)
        self.assertEqual(difference.getbbox(), (4, 385, 40, 395))
        self.assertEqual(repaired.getpixel((20, 390)), (35, 65, 92))
        self.assertEqual(source.getpixel((20, 390)), (255, 255, 255))

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV non disponibile")
    def test_opencv_repair_preserves_source_and_handles_image_corner(self):
        source = self.artwork()
        source.paste("white", (0, 396, 4, 400))
        result, method = repair_rectangle(source, (0, 394, 6, 400))
        self.assertEqual(method, "OpenCV")
        self.assertEqual(result.size, source.size)
        self.assertEqual(source.getpixel((1, 399)), (255, 255, 255))
        self.assertLess(max(result.getpixel((1, 399))), 160)
        self.assertIsNone(ImageChops.difference(result.crop((6, 0, 240, 400)),
                                                source.crop((6, 0, 240, 400))).getbbox())

    def test_texture_reconstruction_copies_real_periodic_details(self):
        # A fine, repeating synthetic texture is difficult for diffusion but
        # can be recovered exactly by copying a compatible patch.
        image = Image.new("RGB", (192, 240))
        image.putdata([(30 + (x % 9)*12, 45 + (y % 7)*14, 60 + ((x+y)%3)*23)
                       for y in range(image.height) for x in range(image.width)])
        box = (5, 216, 50, 230)
        damaged = image.copy()
        damaged.paste("white", box)
        result, method = repair_rectangle(damaged, box, method="texture")
        self.assertEqual(method, "Ricostruzione texture")
        self.assertIsNone(ImageChops.difference(result.crop(box), image.crop(box)).getbbox())
        mask = Image.new("L", image.size)
        mask.paste(255, box)
        outside = Image.composite(damaged, result, mask)
        self.assertIsNone(ImageChops.difference(outside, damaged).getbbox())
        self.assertEqual(damaged.getpixel((20,220)), (255,255,255))
        again, _ = repair_rectangle(damaged, box, method="texture")
        self.assertIsNone(ImageChops.difference(result, again).getbbox())

    def test_texture_reconstruction_handles_screen_edge_without_reusing_artifact(self):
        image = Image.new("RGB", (150, 200), (30,55,80))
        box = (0, 192, 32, 200)
        image.paste("white", box)
        repaired, _ = repair_rectangle(image, box, method="texture")
        self.assertEqual(repaired.crop(box).getextrema(), ((30,30),(55,55),(80,80)))
        self.assertEqual(image.getpixel((0,199)), (255,255,255))
        self.assertIsNone(ImageChops.difference(image.crop((32,0,150,200)),
                                                repaired.crop((32,0,150,200))).getbbox())

    def test_texture_reconstruction_rejects_oversized_and_unknown_method(self):
        image = Image.new("RGB", (1080, 1920))
        with self.assertRaisesRegex(ValueError, "zona più piccola"):
            repair_rectangle(image, (0,0,600,10), method="texture")
        with self.assertRaisesRegex(ValueError, "Metodo"):
            repair_rectangle(image, (0,0,10,10), method="invalid")

    def test_save_lossless_independent_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "original.jpg"
            target = Path(folder) / "wallpapers" / "game-retouch.png"
            self.artwork().save(original)
            before = original.read_bytes()
            source = load_wallpaper(original)
            with patch.dict("sys.modules", {"cv2": None}):
                repaired, _ = repair_rectangle(source, (2, 383, 42, 397))
            self.assertEqual(save_repaired_wallpaper(repaired, target), target)
            self.assertEqual(original.read_bytes(), before)
            with Image.open(target) as saved:
                self.assertIsNone(ImageChops.difference(repaired, saved).getbbox())
            with self.assertRaises(FileExistsError):
                save_repaired_wallpaper(source, target)
            self.assertTrue(target.is_file())
            config = set_association(default_config(), "123", original)
            config = set_association(config, "123", target)
            self.assertEqual(config["games"]["123"], str(target.resolve()))
            self.assertEqual(restore_previous_artwork(config, "123")["games"]["123"],
                             str(original.resolve()))

    def test_animated_and_nonimage_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            nonimage = Path(folder) / "scene.pkg"
            nonimage.write_bytes(b"test")
            self.assertFalse(can_repair(nonimage))
            with self.assertRaises(ValueError):
                load_wallpaper(nonimage)
            animated = Path(folder) / "animated.png"
            Image.new("RGB",(20,20),"red").save(
                animated, save_all=True, append_images=[Image.new("RGB",(20,20),"blue")],
                duration=100, loop=0)
            with self.assertRaises(ValueError):
                load_wallpaper(animated)


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 non disponibile")
class RepairDialogTests(unittest.TestCase):
    def setUp(self):
        from i18n import set_language, get_language
        self.addCleanup(set_language, get_language())
        set_language("it")

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_editor_selection_compare_undo_and_save(self):
        from repair_dialog import RepairDialog
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtTest import QTest
        source = RepairTests().artwork()
        dialog = RepairDialog(source, "Test")
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        self.assertFalse(dialog.save_button.isEnabled())
        view = dialog.view
        start = view.mapFromScene(QPointF(2, 383))
        end = view.mapFromScene(QPointF(42, 397))
        QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(view.viewport(), end)
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=end)
        self.assertTrue(dialog.repair_button.isEnabled())
        with patch.dict("sys.modules", {"cv2": None}):
            dialog.repair_button.click()
        self.assertTrue(dialog.save_button.isEnabled())
        self.assertEqual(len(dialog.history), 1)
        dialog.compare.click()
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.compare.click()
        dialog.undo_button.click()
        self.assertFalse(dialog.save_button.isEnabled())
        self.assertTrue(dialog.repair_button.isEnabled())
        self.assertIsNotNone(dialog.selection)
        # Compare the new method on the same restored selection.
        dialog.method_choice.setCurrentIndex(dialog.method_choice.findData("texture"))
        dialog.repair_button.click()
        self.assertTrue(dialog.save_button.isEnabled())
        self.assertIn("Ricostruzione texture", dialog.status.text())
        dialog.undo_button.click()
        self.assertIsNone(ImageChops.difference(dialog.image, source).getbbox())
        self.assertIsNone(ImageChops.difference(dialog.original, source).getbbox())
