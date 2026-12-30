import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app_config import normalize_artwork_size, resolve_artwork_size, default_config, read_config, write_config
from steam_artwork import (create_steam_wallpaper, needs_artwork,
                           render_portrait, resolution_artwork_dir)


class ArtworkOptimizations(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_auto_and_explicit_resolution(self):
        screens = [(3440, 1440), (1440, 2560)]
        self.assertEqual(resolve_artwork_size(screens), (1440, 2560))
        self.assertEqual(resolve_artwork_size(screens, [1080, 1920]), (1080, 1920))
        self.assertEqual(resolve_artwork_size(screens + [(1080, 1920)]), (1080, 1920))
        self.assertEqual(normalize_artwork_size([1920, 1080]), (1920, 1080))
        self.assertEqual(normalize_artwork_size((5120, 1440)), (5120, 1440))
        self.assertEqual(normalize_artwork_size((1080, 1080)), (1080, 1080))
        self.assertIsNone(normalize_artwork_size((8192, 320)))
        self.assertEqual(resolve_artwork_size([(2560, 1440)]), (2560, 1440))
        self.assertEqual(resolve_artwork_size(screens, selected=(3440, 1440)), (3440, 1440))
        self.assertEqual(resolve_artwork_size(screens, preferred=(1080, 1920), selected=(3440, 1440)), (1080, 1920))
        self.assertIsNone(normalize_artwork_size([9000, 10000]))
        path = self.root / "config.json"
        write_config(path, {**default_config(), "artwork_size": [1440, 2560]})
        self.assertEqual(read_config(path)["artwork_size"], (1440, 2560))

    def test_resolution_changes_only_generated_artwork(self):
        source = self.root / "cover.jpg"
        Image.new("RGB", (400, 600), "blue").save(source)
        artwork = self.root / "artwork"
        first = create_steam_wallpaper(self.root, "123", artwork, source)
        size = (720, 1280)
        second = create_steam_wallpaper(self.root, "123", artwork, source, size=size)
        self.assertEqual(second.parent, resolution_artwork_dir(artwork, size))
        with Image.open(second) as image:
            self.assertEqual(image.size, size)
        self.assertTrue(first.is_file())
        self.assertTrue(needs_artwork(self.root, artwork, "123", str(first), size=size))
        self.assertFalse(needs_artwork(self.root, artwork, "123", str(second), size=size))
        self.assertFalse(needs_artwork(self.root, artwork, "123", str(source), size=size))
        self.assertEqual(render_portrait(Image.new("RGB", (400, 600)), "fill", size).size, size)
