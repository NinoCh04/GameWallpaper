import json
from io import BytesIO
import socket
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request
from PIL import Image

from workshop import (
    WorkshopError, browse_url, find_installed_wallpaper,
    parse_items, safe_preview, search_workshop, preview_thumbnail, NoRedirect,
)


class WorkshopTests(unittest.TestCase):
    def setUp(self):
        from i18n import set_language, get_language
        self.addCleanup(set_language, get_language())
        set_language("it")

    def test_request_scoped_to_wallpaper_engine(self):
        with patch("workshop.urlopen") as mock:
            mock.return_value.__enter__.return_value.read.return_value = b'{"response":{"total":0}}'
            self.assertEqual(search_workshop("Crusader Kings III", "test-key"), [])
        params = parse_qs(urlsplit(mock.call_args.args[0]).query)
        query = json.loads(params["input_json"][0])
        self.assertEqual(query["appid"], 431960)
        self.assertEqual(query["search_text"], "Crusader Kings III")
        self.assertEqual(query["query_type"], 12)

    def test_search_paginates_and_deduplicates(self):
        page1 = [{"publishedfileid": str(i)} for i in range(1, 51)]
        page2 = [{"publishedfileid": str(i)} for i in range(50, 100)]
        with patch("workshop.urlopen") as mock:
            mock.return_value.__enter__.return_value.read.side_effect = [
                json.dumps({"response": {"total": 100, "publishedfiledetails": rows}}).encode()
                for rows in (page1, page2)
            ]
            result = search_workshop("CK3", "test-key", limit=100)
        self.assertEqual(len(result), 99)
        self.assertEqual(mock.call_count, 2)
        for index, call in enumerate(mock.call_args_list, start=1):
            query = json.loads(parse_qs(urlsplit(call.args[0]).query)["input_json"][0])
            self.assertEqual(query["page"], index)
            self.assertEqual(query["numperpage"], 50)

    def test_search_progress_does_not_expose_key(self):
        updates = []
        with patch("workshop.urlopen") as mock:
            mock.return_value.__enter__.return_value.read.return_value = b'{"response":{"total":0}}'
            self.assertEqual(search_workshop("CK3", "secret", limit=100, progress=updates.append), [])
        self.assertEqual(updates, ["Ricerca su Steam: pagina 1/2..."])

    def test_network_errors_are_distinguished_without_exposing_key(self):
        for reason, expected in [
            (TimeoutError("secret"), "tempo"),
            (socket.gaierror("secret"), "DNS"),
            (ssl.SSLError("secret"), "TLS"),
        ]:
            with self.subTest(expected=expected), patch("workshop.urlopen", side_effect=URLError(reason)):
                with self.assertRaises(WorkshopError) as error:
                    search_workshop("CK3", "secret")
                self.assertIn(expected, str(error.exception))
                self.assertNotIn("secret", str(error.exception))

    def test_http_rate_limit_is_not_reported_as_invalid_key(self):
        with patch("workshop.urlopen", side_effect=HTTPError("https://example.test/?key=secret", 429, "", {}, None)):
            with self.assertRaises(WorkshopError) as error:
                search_workshop("CK3", "secret")
        self.assertIn("429", str(error.exception))
        self.assertNotIn("secret", str(error.exception))

    def test_missing_key(self):
        with self.assertRaises(WorkshopError):
            search_workshop("CK3", "")

    def test_error_does_not_expose_key(self):
        with patch("workshop.urlopen", side_effect=HTTPError("https://example.test/?key=secret", 403, "", {}, None)):
            with self.assertRaises(WorkshopError) as error:
                search_workshop("CK3", "secret")
        self.assertNotIn("secret", str(error.exception))

    def test_parse_deduplicate_and_filter(self):
        good = {"publishedfileid":"123", "title":"Test", "consumer_appid":431960,
                "preview_url":"https://images.steamusercontent.com/ugc/test", "tags":[{"tag":"Everyone"}]}
        items = parse_items({"response":{"total":4, "publishedfiledetails":[
            good, good, {"publishedfileid":"456","consumer_appid":10},
            {"publishedfileid":"789","banned":True}
        ]}})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "123")
        self.assertEqual(items[0].tags, ("Everyone",))

    def test_preview_allowlist(self):
        self.assertEqual(safe_preview("https://steamstatic.com.evil.test/image"), "")
        self.assertEqual(safe_preview("http://images.steamusercontent.com/image"), "")

    def test_preview_rejects_malformed_and_nonstandard_urls(self):
        for url in (
            "https://[invalid/image",
            "https://steamstatic.com:bad/image",
            "https://steamstatic.com:8443/image",
            "https://@steamstatic.com/image",
            "https://steamstatic.com/with space",
        ):
            with self.subTest(url=url):
                self.assertEqual(safe_preview(url), "")
        self.assertEqual(safe_preview("https://steamstatic.com:443/image"),
                         "https://steamstatic.com:443/image")

    def test_api_does_not_follow_redirects(self):
        request = Request("https://api.steampowered.com/?key=test")
        self.assertIsNone(NoRedirect().redirect_request(
            request, None, 302, "Found", {}, "https://example.test/"))

    def test_preview_thumbnail_only_bounded_raster(self):
        source = BytesIO()
        Image.new("RGB", (800, 400)).save(source, format="PNG")
        result = preview_thumbnail(source.getvalue())
        with Image.open(BytesIO(result)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (400, 200))
        with patch("workshop.MAX_PREVIEW_PIXELS", 100):
            self.assertIsNone(preview_thumbnail(source.getvalue()))
        with patch("workshop.MAX_PREVIEW_BYTES", 10):
            self.assertIsNone(preview_thumbnail(source.getvalue()))
        self.assertIsNone(preview_thumbnail(b"<svg></svg>"))
        self.assertIsNone(preview_thumbnail(b"invalid image"))

    def test_browse_url(self):
        self.assertEqual(parse_qs(urlsplit(browse_url("Hades II")).query)["searchtext"], ["Hades II"])

    def test_installed_scene_and_video(self):
        with tempfile.TemporaryDirectory() as temp:
            steam = Path(temp)
            root = steam / "steamapps/workshop/content/431960/123"
            root.mkdir(parents=True)
            project = root / "project.json"
            (root / "scene.pkg").touch()
            project.write_text(json.dumps({"type":"scene","file":"scene.pkg"}))
            self.assertTrue(find_installed_wallpaper(steam, "123").samefile(project))
            (root / "video.mp4").touch()
            project.write_text(json.dumps({"type":"video","file":"video.mp4"}))
            self.assertTrue(find_installed_wallpaper(steam, "123").samefile(root / "video.mp4"))
            project.write_text(json.dumps({"type":"web","file":"video.mp4"}))
            self.assertIsNone(find_installed_wallpaper(steam, "123"))
            project.write_text(json.dumps({"type":"scene","file":"../scene.pkg"}))
            (root.parent / "scene.pkg").touch()
            self.assertIsNone(find_installed_wallpaper(steam, "123"))

    def test_other_library(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            steam = base / "steam"
            other = base / "other"
            (steam / "steamapps").mkdir(parents=True)
            (steam / "steamapps/libraryfolders.vdf").write_text('"path" "' + str(other) + '"')
            root = other / "steamapps/workshop/content/431960/123"
            root.mkdir(parents=True)
            (root / "scene.pkg").touch()
            project = root / "project.json"
            project.write_text(json.dumps({"type":"scene","file":"scene.pkg"}))
            self.assertTrue(find_installed_wallpaper(steam, "123").samefile(project))


if __name__ == "__main__":
    unittest.main()
