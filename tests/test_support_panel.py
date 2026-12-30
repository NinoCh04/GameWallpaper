"""Sponsorship links are opt-in and never open automatically."""
import importlib.util
import os
import unittest
from unittest.mock import Mock, patch

from support_links import active_support_links


class SupportLinksTests(unittest.TestCase):
    def test_default_links_are_inactive(self):
        with patch("support_links.SUPPORT_URLS", {"github": None, "ko_fi": None}):
            self.assertEqual(active_support_links(), ())

    def test_configured_ko_fi_profile(self):
        self.assertIn(("ko_fi", "https://ko-fi.com/anch04"), active_support_links())

    def test_valid_profiles_are_ordered(self):
        urls = {"ko_fi": "https://ko-fi.com/example", "github": "https://github.com/sponsors/example"}
        self.assertEqual(active_support_links(urls), (("github", urls["github"]), ("ko_fi", urls["ko_fi"])))

    def test_invalid_destinations_are_ignored(self):
        for provider, urls in (
            ("github", [None, "", 42, "http://github.com/sponsors/example",
                        "https://github.com.evil.example/sponsors/example",
                        "https://github.com@evil.example/sponsors/example",
                        "https://github.com/sponsors/example?x=1",
                        "https://github.com/sponsors/example#fragment",
                        "https://github.com:443/sponsors/example",
                        "https://github.com/example", "https://github.com/sponsors/"]),
            ("ko_fi", ["https://ko-fi.com", "https://ko-fi.com/../example",
                       "https://ko-fi.com/example/extra", "https://ko-fi.com/example\n"]),
        ):
            for url in urls:
                with self.subTest(provider=provider, url=url):
                    self.assertEqual(active_support_links({provider: url}), ())
        self.assertEqual(active_support_links({"unknown": "https://example.com"}), ())


@unittest.skipUnless(importlib.util.find_spec("PySide6") is not None, "PySide6 not available")
class SupportPanelTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from i18n import get_language, set_language

        self.app = QApplication.instance() or QApplication([])
        self.addCleanup(set_language, get_language())
        set_language("en")

    def make_panel(self, **kwargs):
        from support_panel import SupportPanel

        panel = SupportPanel(**kwargs)
        self.addCleanup(panel.deleteLater)
        return panel

    def test_inactive_panel_shows_only_information(self):
        opener = Mock()
        panel = self.make_panel(urls={}, opener=opener)
        self.assertEqual(panel.buttons, {})
        self.assertEqual(panel.title.text(), "Support development")
        self.assertEqual(panel.status.text(), "GitHub Sponsors and Ko-fi will be available once activated.")
        opener.assert_not_called()

    def test_active_links_require_user_click_and_report_failure(self):
        urls = {"github": "https://github.com/sponsors/example", "ko_fi": "https://ko-fi.com/example"}
        opener = Mock(side_effect=[False, True])
        panel = self.make_panel(urls=urls, opener=opener)
        opener.assert_not_called()
        panel.buttons["github"].click()
        self.assertEqual(opener.call_args.args[0].toString(), urls["github"])
        self.assertEqual(panel.status.text(), "Could not open the support page.")
        self.assertFalse(panel.status.isHidden())
        panel.buttons["ko_fi"].click()
        self.assertEqual(opener.call_args.args[0].toString(), urls["ko_fi"])
        self.assertTrue(panel.status.isHidden())
        self.assertEqual(opener.call_count, 2)

    def test_configured_panel_opens_ko_fi_only_on_click(self):
        opener = Mock(return_value=True)
        panel = self.make_panel(opener=opener)
        self.assertIn("ko_fi", panel.buttons)
        self.assertTrue(panel.status.isHidden())
        opener.assert_not_called()
        panel.buttons["ko_fi"].click()
        self.assertEqual(opener.call_args.args[0].toString(), "https://ko-fi.com/anch04")

    def test_live_translation(self):
        from i18n import set_language
        from qt_i18n import retranslate_widgets

        panel = self.make_panel(urls={})
        set_language("it")
        retranslate_widgets()
        self.assertEqual(panel.title.text(), "Sostieni lo sviluppo")
        self.assertEqual(panel.status.text(), "GitHub Sponsors e Ko-fi saranno disponibili dopo l’attivazione.")
