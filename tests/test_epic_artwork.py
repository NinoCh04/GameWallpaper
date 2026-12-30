import unittest
from epic_artwork import image_urls
from game_artwork import _normal_title


class EpicArtworkTests(unittest.TestCase):
    def test_exact_title_and_allowed_cdn(self):
        item = {"title": "Example – Game", "keyImages": [
            {"type": "OfferImageTall", "url": "https://cdn1.epicgames.com/example.jpg"},
            {"type": "OfferImageWide", "url": "https://example.org/wrong.jpg"}]}
        payload = {"data": {"Catalog": {"searchStore": {"elements": [item]}}}}
        self.assertEqual(image_urls(payload, "Example - Game", _normal_title),
                         ["https://cdn1.epicgames.com/example.jpg"])
        self.assertEqual(image_urls(payload, "Example", _normal_title), [])
        payload["data"]["Catalog"]["searchStore"]["elements"].append(item)
        self.assertEqual(image_urls(payload, "Example - Game", _normal_title), [])

    def test_missing_catalog(self):
        self.assertEqual(image_urls({"errors": []}, "Example", _normal_title), [])
