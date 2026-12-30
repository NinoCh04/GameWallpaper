import tempfile
import unittest
from pathlib import Path

from PIL import Image
from build_icon import make_icon


class IconTests(unittest.TestCase):
    def test_icon_has_transparency_and_windows_sizes(self):
        image = make_icon()
        self.assertEqual(image.size, (256, 256))
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertEqual(image.getpixel((128, 128))[3], 255)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "icon.ico"
            sizes = [(16,16), (24,24), (32,32), (48,48), (64,64), (128,128), (256,256)]
            image.save(target, sizes=sizes)
            with Image.open(target) as icon:
                self.assertEqual(icon.ico.sizes(), set(sizes))
