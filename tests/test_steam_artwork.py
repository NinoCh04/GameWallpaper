import tempfile
import unittest
from pathlib import Path

from PIL import Image

from steam_artwork import (SIZE, create_steam_wallpaper, render_portrait,
                           source_candidates, needs_artwork, valid_cover)


class SteamArtworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.steam = self.root / "Steam"
        self.cache = self.steam / "appcache" / "librarycache"
        self.output = self.root / "generated"

    def image(self, relative, size, color="red"):
        path = self.cache / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, color).save(path)
        return path

    def test_non_steam_cover_uses_only_explicit_local_file(self):
        cover = self.image("manual.jpg", (600, 900))
        self.image("42/hash/library_capsule.jpg", (600, 900))
        self.assertEqual(source_candidates(self.steam, "gog-42"), [])
        self.assertEqual(source_candidates(self.steam, "gog-42", cover), [cover])
        result = create_steam_wallpaper(self.steam, "gog-42", self.output, cover)
        self.assertIsNotNone(result)
        self.assertTrue(result.name.startswith("gog-42-"))
        self.assertIsNone(create_steam_wallpaper(self.steam, "gog-../42", self.output, cover))

    def test_modern_cache_prefers_portrait_over_hero(self):
        hero = self.image("123/hash1/library_hero.jpg", (1920, 620))
        portrait = self.image("123/hash2/library_capsule.jpg", (600, 900))
        self.image("123/hash3/logo.png", (700, 500))
        self.image("123/hash4/library_hero_blur.jpg", (1920, 620))
        self.image("456/hash/library_capsule.jpg", (1200, 1800))
        self.assertEqual(source_candidates(self.steam, "123"), [portrait, hero])

    def test_landscape_cache_prefers_hero(self):
        hero = self.image("123/hash1/library_hero.jpg", (1920, 1080))
        portrait = self.image("123/hash2/library_capsule.jpg", (600, 900))
        self.assertEqual(source_candidates(self.steam, "123", size=(1920, 1080)), [hero, portrait])
        target = create_steam_wallpaper(self.steam, "123", self.output, size=(640, 360))
        with Image.open(target) as image:
            self.assertEqual(image.size, (640, 360))

    def test_legacy_and_cached_cover(self):
        legacy = self.image("123_library_600x900.jpg", (600, 900))
        cover = self.image("custom.jpg", (460, 300))
        self.assertEqual(source_candidates(self.steam, "123", cover), [legacy, cover])

    def test_adapted_portrait_is_full_size_and_preserves_center(self):
        image = Image.new("RGB", (600, 900), "red")
        result = render_portrait(image)
        self.assertEqual(result.size, SIZE)
        self.assertEqual(result.getpixel((540, 960)), (255, 0, 0))
        self.assertLess(result.getpixel((540, 0))[0], 200)

    def test_fill_crops_sides_and_eliminates_bands(self):
        image = Image.new("RGB", (600, 900), "red")
        image.paste("blue", (0, 0, 30, 900))
        image.paste("green", (570, 0, 600, 900))
        result = render_portrait(image, "fill")
        self.assertEqual(result.size, SIZE)
        for point in ((0, 0), (1079, 0), (0, 1919), (1079, 1919), (540, 960)):
            self.assertEqual(result.getpixel(point), (255, 0, 0))

    def test_fill_cache_is_separate_and_reused(self):
        source = self.image("123/hash/library_capsule.jpg", (600, 900))
        contain = create_steam_wallpaper(self.steam, "123", self.output)
        fill = create_steam_wallpaper(self.steam, "123", self.output, fit_mode="fill")
        self.assertNotEqual(fill, contain)
        self.assertTrue(contain.is_file())
        source.unlink()
        self.assertEqual(create_steam_wallpaper(self.steam, "123", self.output, fit_mode="fill"), fill)
        with Image.open(fill) as image:
            self.assertEqual(image.size, SIZE)
            self.assertGreater(image.getpixel((540, 0))[0], 240)









    def test_landscape_preserves_both_edges_instead_of_cropping(self):
        image = Image.new("RGB", (1920, 600), "green")
        image.paste("red", (0, 0, 500, 600))
        image.paste("blue", (1420, 0, 1920, 600))
        result = render_portrait(image)
        self.assertEqual(result.size, SIZE)
        self.assertEqual(result.getpixel((50, 960)), (255, 0, 0))
        self.assertEqual(result.getpixel((1030, 960)), (0, 0, 255))

    def test_create_and_reuse_without_modifying_steam_cache(self):
        source = self.image("123/hash/library_capsule.jpg", (600, 900))
        original = source.read_bytes()
        result = create_steam_wallpaper(self.steam, "123", self.output)
        self.assertEqual(source.read_bytes(), original)
        self.assertIsNotNone(result)
        self.assertEqual(result.parent, self.output)
        with Image.open(result) as image:
            self.assertEqual(image.size, SIZE)
            self.assertEqual(image.format, "JPEG")
        source.unlink()
        self.assertEqual(create_steam_wallpaper(self.steam, "123", self.output), result)

    def test_missing_corrupt_or_tiny_artwork_does_not_create_file(self):
        bad = self.cache / "123" / "hash" / "library_capsule.jpg"
        bad.parent.mkdir(parents=True)
        bad.write_bytes(b"not an image")
        self.image("123/other/library_header.jpg", (200, 80))
        self.assertIsNone(create_steam_wallpaper(self.steam, "123", self.output))
        self.assertIsNone(create_steam_wallpaper(self.steam, "../123", self.output))
        self.assertFalse(self.output.exists())

    def test_bad_preferred_image_falls_back_to_other_artwork(self):
        bad = self.cache / "123" / "hash" / "library_capsule.jpg"
        bad.parent.mkdir(parents=True)
        bad.write_bytes(b"not an image")
        self.image("123/other/library_hero.jpg", (1920, 620), "blue")
        result = create_steam_wallpaper(self.steam, "123", self.output)
        self.assertIsNotNone(result)
        with Image.open(result) as image:
            self.assertGreater(image.getpixel((540, 960))[2], 240)

    def test_existing_legacy_ai_and_custom_wallpapers_are_not_replaced(self):
        self.output.mkdir()
        for filename in ("123-portrait-v4-flux-standard.jpg",
                         "123-portrait-v5-flux-native-seed-42.jpg",
                         "123-portrait-v2-realesrgan-x4plus.jpg",
                         "123-portrait-v3-fill-native.jpg",
                         "123-chatgpt-example.png"):
            path = self.output / filename
            path.touch()
            self.assertFalse(needs_artwork(self.root, self.output, "123", path, "fill", (720, 1280)))
        self.assertTrue(needs_artwork(self.root, self.output, "123", None))

    def test_standard_cache_can_switch_layout(self):
        self.output.mkdir()
        standard = self.output / "123-portrait-v1.jpg"
        standard.touch()
        self.assertTrue(needs_artwork(self.root, self.output, "123", standard, "fill"))
        self.assertFalse(needs_artwork(self.root, self.output, "123", standard, "contain"))
        self.assertTrue(needs_artwork(self.root, self.output, "123", standard, "contain", (720, 1280)))

    def test_cover_validation_rejects_nonimages_and_oversized_files(self):
        from unittest.mock import patch
        cover = self.image("123/library_capsule.jpg", (600, 900))
        self.assertTrue(valid_cover(cover))
        with patch("steam_artwork.MAX_BYTES", 1):
            self.assertFalse(valid_cover(cover))
        cover.write_bytes(b"not an image")
        self.assertFalse(valid_cover(cover))

    def test_cancel_does_not_write_artwork(self):
        from unittest.mock import Mock
        self.image("123/hash/library_capsule.jpg", (600, 900))
        cancel = Mock(side_effect=[False, False, False, True])
        self.assertIsNone(create_steam_wallpaper(self.steam, "123", self.output, cancelled=cancel))
        self.assertEqual(list(self.output.glob("*")), [])


if __name__ == "__main__":
    unittest.main()
