"""Language preference, catalog, and generated text regression tests."""
import json
import tempfile
import unittest
from pathlib import Path
from string import Formatter

from app_config import default_config, load_config, write_config
from chatgpt_web import wallpaper_prompt
from i18n import ENGLISH, CATALOGS, language_options, get_language, set_language, tr, render, resolve_language, load_catalogs, valid_translation
from workshop_filters import Resolution


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language())
        set_language("it")

    def test_missing_language_defaults_to_english_and_preserves_associations(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            existing = {"games": {"123": "wallpaper.jpg"}, "previous_artwork": {"123": "old.jpg"}}
            path.write_text(json.dumps(existing), encoding="utf-8")
            config = load_config(path)
            self.assertEqual(config["language"], "en")
            self.assertEqual(config["games"], existing["games"])
            self.assertEqual(config["previous_artwork"], existing["previous_artwork"])
            write_config(path, {**config, "language": "en"})
            self.assertEqual(load_config(path)["language"], "en")
            for invalid in ("xx", None, [], {}, 123):
                write_config(path, {**config, "language": invalid})
                self.assertEqual(load_config(path)["language"], "en")
            self.assertEqual(default_config()["language"], "en")
            for preference in ("it", "fr", "system"):
                write_config(path, {**config, "language": preference})
                self.assertEqual(load_config(path)["language"], preference)

    def test_language_switch_and_safe_dynamic_values(self):
        self.assertEqual(tr("Impostazioni"), "Impostazioni")
        set_language("en")
        self.assertEqual(tr("Impostazioni"), "Settings")
        self.assertEqual(tr("Genera con {v0}", v0="Game {name}"), "Generate with Game {name}")
        self.assertEqual(Resolution("known", 1080, 1920).label, "1080 × 1920 (declared)")
        self.assertEqual(tr("Unlisted text"), "Unlisted text")
        set_language("invalid")
        self.assertEqual(tr("Impostazioni"), "Settings")

    def test_prompt_uses_selected_language_and_keeps_requirements(self):
        set_language("en")
        prompt = wallpaper_prompt("Demo", (1080, 1920))
        for phrase in ("Demo", "9:16", "1080 × 1920", "original signatures or credits", "pixel art", "without mockups or frames"):
            self.assertIn(phrase, prompt)
        set_language("it")
        self.assertIn("crediti originali", wallpaper_prompt("Demo", (1080, 1920)))

    def test_catalog_preserves_format_placeholders(self):
        def fields(text):
            return sorted((field, spec, conversion) for _, field, spec, conversion
                          in Formatter().parse(text) if field is not None)
        for italian, english in ENGLISH.items():
            with self.subTest(message=italian):
                self.assertEqual(fields(italian), fields(english))

    def test_regional_and_system_language_resolution(self):
        for value, expected in (("en-GB", "en"), ("it_IT.UTF-8", "it"),
                                ("DE-de", "de"), ("pt-br", "pt-BR"),
                                ("pt-PT", "pt-BR"), ("zh-CN", "zh-Hans"),
                                ("zh-Hans-CN", "zh-Hans"), ("zh-TW", "en")):
            self.assertEqual(resolve_language(value), expected)
        self.assertEqual(resolve_language("system", ["ja-JP", "fr-CA"]), "fr")
        self.assertEqual(resolve_language("SYSTEM", ["xx-XX"]), "en")
        self.assertEqual(resolve_language("en", ["it-IT"]), "en")

    def test_partial_catalog_and_english_fallback(self):
        options = {code: complete for code, _, complete in language_options()}
        self.assertTrue(options["en"] and options["it"])
        for code in ("fr", "de", "es", "pt-BR", "zh-Hans"):
            self.assertFalse(options[code])
            set_language(code)
            self.assertNotEqual(tr("Impostazioni"), "Settings")
            self.assertEqual(tr("Impossibile salvare la lingua."), "Could not save the language.")
            prompt_markers = {
                "fr": "Transforme l’image de référence",
                "de": "Wandle das beigefügte Referenzbild",
                "es": "Convierte la imagen de referencia",
                "pt-BR": "Transforme a imagem de referência",
                "zh-Hans": "请将我为 Demo 附上的参考图片",
            }
            self.assertIn(prompt_markers[code], wallpaper_prompt("Demo", (1080, 1920)))

    def test_catalog_rejects_bad_placeholders_and_malformed_json(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "fr.json").write_text(json.dumps({"name": "French", "messages": {
                "Hello {v0}": "Bonjour {v1}", "Count {v0:,}": "Nombre {v0:,}",
                "Bad": "{", "No text": "", "HTTP %s": "HTTP",
            }}), encoding="utf-8")
            (root / "broken.json").write_text("{", encoding="utf-8")
            catalogs = load_catalogs(root)
            self.assertEqual(catalogs, {"fr": ("French", {"Count {v0:,}": "Nombre {v0:,}"})})
        self.assertFalse(valid_translation("{v0}", "{v0.__class__}"))

    def test_live_text_nested_values_and_concatenation(self):
        value = "Demo: " + tr("Genera con {v0}", v0=tr("Sfondo")) + " / " + tr("Chiudi")
        set_language("en")
        self.assertEqual(render(value), "Demo: Generate with Wallpaper / Close")
        self.assertIn("Generate with", render(tr("Genera con {v0}", v0="Game {name}")))
        set_language("it")
        self.assertEqual(render(value), "Demo: Genera con Sfondo / Chiudi")

    def test_all_literal_source_messages_are_in_base_catalogs(self):
        import ast
        for path in Path(__file__).resolve().parents[1].glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "tr" and node.args and isinstance(node.args[0], ast.Constant)):
                    self.assertIn(node.args[0].value, ENGLISH, path.name)
        self.assertEqual(set(CATALOGS["it"][1]), set(ENGLISH))
        for _, messages in CATALOGS.values():
            self.assertTrue(all(valid_translation(key, value) for key, value in messages.items()))

    def test_live_error_message_does_not_keep_exception_traceback_alive(self):
        import gc
        import weakref

        class Reader:
            pass

        def failed_read():
            reader = Reader()
            reader_ref = weakref.ref(reader)
            try:
                raise ValueError(tr("Copertina non leggibile o troppo grande."))
            except ValueError as error:
                message = tr("{v0} Usa un'altra copertina.", v0=error)
                return message, reader_ref

        message, reader_ref = failed_read()
        gc.collect()
        self.assertIsNone(reader_ref(), "A translated error retained the failed reader")
        self.assertIn("non leggibile", render(message))
        set_language("en")
        self.assertEqual(render(message), "Cover unreadable or too large. Choose another cover.")

        external = tr("Errore monitoraggio: {v0}", v0=OSError("external error"))
        set_language("it")
        self.assertIn("external error", render(external))
