import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from game_artwork import GameArtworkManager, _normal_title, catalog_title


class GameArtworkManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.steam = self.root / "Steam"
        self.cache = self.root / "GameWallpaper" / "artwork"
        self.legacy = self.root / "legacy-covers"
        self.manager = GameArtworkManager(self.steam, self.cache, [self.legacy], timeout=1)

    def image(self, path, size=(600, 900), color="blue"):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, color).save(path)
        return path

    def test_existing_gamewallpaper_cache_is_reused_for_non_steam_id(self):
        game = {"appid": "epic-" + "a" * 32, "name": "Example", "store": "epic"}
        cached = self.image(self.cache / f"{game['appid']}.jpg")
        with patch.object(self.manager, "_steam_app_id", side_effect=AssertionError):
            self.assertEqual(self.manager.resolve_reference(game), cached)

    def test_legacy_cover_cache_is_migrated(self):
        game = {"appid": "gog-42", "name": "Example", "store": "gog"}
        legacy = self.image(self.legacy / "gog-42.jpg")
        result = self.manager.resolve_reference(game)
        self.assertEqual(result, self.cache / "gog-42.jpg")
        self.assertTrue(result.is_file())
        with Image.open(result) as image:
            self.assertEqual(image.size, (600, 900))

    def test_non_numeric_id_uses_exact_title_catalog_match(self):
        game = {"appid": "xbox-" + "b" * 32, "name": "Example Game", "store": "xbox"}
        payload = json.dumps({"items": [{"id": 12345, "name": "Example Game"}]}).encode()
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return payload
        with patch("game_artwork.urlopen", return_value=Response()), \
             patch.object(self.manager, "_download", return_value=True) as download:
            result = self.manager.resolve_reference(game)
        self.assertEqual(result, self.cache / f"{game['appid']}.jpg")
        self.assertIn("/12345/library_600x900.jpg", download.call_args.args[0])

    def test_unique_exact_title_match_wins_over_fuzzy_result(self):
        payload = json.dumps({"items": [
            {"id": 123, "name": "Example Game Deluxe"},
            {"id": 456, "name": "Example Game"},
        ]}).encode()
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return payload
        with patch("game_artwork.urlopen", return_value=Response()):
            self.assertEqual(self.manager._steam_app_id("Example Game"), "456")
            self.assertEqual(self.manager._steam_app_id("example game"), "456")

    def test_duplicate_exact_title_matches_are_ambiguous(self):
        payload = json.dumps({"items": [
            {"id": 456, "name": "Example Game"},
            {"id": 789, "name": "Example Game"},
        ]}).encode()
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return payload
        with patch("game_artwork.urlopen", return_value=Response()):
            self.assertIsNone(self.manager._steam_app_id("Example Game"))

    def test_icon_is_a_separate_square_asset(self):
        game = {"appid": "manual-" + "c" * 32, "name": "Manual", "store": "manual"}
        reference = self.image(self.cache / f"{game['appid']}.jpg")
        icon = self.manager.icon_path(game)
        self.assertNotEqual(icon, reference)
        with Image.open(icon) as image:
            self.assertEqual(image.size, (256, 256))
            self.assertEqual(image.format, "PNG")

    def test_ubisoft_registered_ico_is_not_a_reference_cover(self):
        root = self.root / "Game"
        root.mkdir()
        icon = self.image(self.root / "game.ico", size=(64, 64))
        game = {"appid": "ubisoft-42", "name": "Example", "store": "ubisoft",
                "path": root, "local_icons": (icon,)}
        with patch.object(self.manager, "_steam_app_id", return_value=None):
            self.assertIsNone(self.manager.resolve_reference(game))
        result = self.manager.icon_path(game)
        self.assertIsNotNone(result)
        with Image.open(result) as image:
            self.assertEqual(image.size, (256, 256))
            self.assertEqual(image.format, "PNG")
        self.assertFalse(self.manager.reference_path(game).exists())

    def test_bnet_registered_ico_is_separate_from_cover(self):
        root = self.root / "Game"
        root.mkdir()
        icon = self.image(root / "game.ico", size=(64, 64), color="red")
        game = {"appid": "bnet-" + "a" * 32, "name": "Example", "store": "bnet",
                "path": root, "local_icons": (icon,)}
        cover = self.image(self.manager.reference_path(game), color="blue")
        self.assertEqual(self.manager.resolve_reference(game), cover)
        result = self.manager.icon_path(game)
        with Image.open(result) as image:
            self.assertEqual(image.size, (256, 256))
            self.assertEqual(image.getpixel((128, 128))[:3], (255, 0, 0))
        self.assertEqual(self.manager.resolve_reference(game), cover)

    def test_corrupt_cached_icon_is_rebuilt(self):
        game = {"appid": "epic-42"}
        self.image(self.cache / "epic-42.jpg")
        icon = self.cache / "epic-42-icon.png"
        icon.write_bytes(b"invalid")
        self.assertEqual(self.manager.icon_path(game), icon)
        with Image.open(icon) as image:
            self.assertEqual(image.size, (256, 256))

    def test_executable_candidate_is_conservative(self):
        root = self.root / "game"
        root.mkdir()
        exe = root / "game.exe"
        exe.touch()
        game = {"path": root}
        self.assertEqual(self.manager.executable_candidate(game), exe.resolve())
        (root / "other.exe").touch()
        self.assertIsNone(self.manager.executable_candidate(game))
        game["executable"] = exe
        self.assertEqual(self.manager.executable_candidate(game), exe.resolve())
        outside = self.root / "outside.exe"
        outside.touch()
        game["executable"] = outside
        self.assertIsNone(self.manager.executable_candidate(game))

    def test_xbox_manifest_icon_without_cover(self):
        root = self.root / "XboxGame"
        root.mkdir()
        (root / "MicrosoftGame.config").write_text(
            '<Game><ShellVisuals Square150x150Logo="Assets/logo.png"/></Game>')
        self.image(root / "Assets" / "logo.png", (150, 150))
        game = {"appid": "xbox-42", "path": root, "store": "xbox"}
        self.assertTrue(self.manager.icon_path(game).is_file())
        self.assertFalse(self.manager.reference_path(game).exists())

    def test_gray_cache_is_rejected(self):
        game = {"appid": "ea-42"}
        self.image(self.cache / "ea-42.jpg", color="gray")
        self.assertIsNone(self.manager.icon_path(game))

    def test_ea_catalog_prefix_is_store_specific(self):
        self.assertEqual(catalog_title("EA SPORTS FC™ 26", "ea"), catalog_title("FC 26", "ea"))
        self.assertNotEqual(catalog_title("EA SPORTS FC 26", "epic"), catalog_title("FC 26", "epic"))
        self.assertNotEqual(catalog_title("FC 25", "ea"), catalog_title("FC 26", "ea"))

    def test_ea_wine_edition_folder_exact_catalog_fallback(self):
        game = {"appid": "ea-42", "name": "Example", "store": "ea",
                "source": "wine_ea_installer", "path": self.root / "Example Deluxe"}
        with patch.object(self.manager, "_steam_app_id", side_effect=[None, "123"]) as lookup, \
             patch.object(self.manager, "_download", return_value=True) as download:
            self.assertEqual(self.manager.resolve_reference(game), self.cache / "ea-42.jpg")
        self.assertEqual(lookup.call_args.args, ("Example Deluxe", "ea"))
        self.assertIn("/123/", download.call_args.args[0])

    def test_ea_wine_unrelated_folder_is_not_used(self):
        game = {"appid": "ea-42", "name": "Example", "store": "ea",
                "source": "wine_ea_installer", "path": self.root / "Other Game"}
        with patch.object(self.manager, "_steam_app_id", return_value=None) as lookup:
            self.assertIsNone(self.manager.resolve_reference(game))
        lookup.assert_called_once_with("Example", "ea")

    def test_trademark_normalization(self):
        self.assertEqual(_normal_title("Battlefield™ 6"), _normal_title("Battlefield 6"))

    def test_unsafe_internal_id_does_not_create_cache_path(self):
        game = {"appid": "../outside", "name": "Bad", "store": "manual"}
        self.assertIsNone(self.manager.reference_path(game))
        self.assertIsNone(self.manager.resolve_reference(game))

    def test_title_normalization_is_accent_and_punctuation_insensitive(self):
        self.assertEqual(_normal_title("A Plague Tale: Requiem"),
                         _normal_title("A Plague Tale Requiem"))


if __name__ == "__main__":
    unittest.main()
