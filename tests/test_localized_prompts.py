"""Regression tests for localized image-generation prompts."""
import unittest
from i18n import get_language, set_language
from chatgpt_web import wallpaper_prompt

class LocalizedPromptTests(unittest.TestCase):
    def setUp(self):
        self.previous_language = get_language()
        self.addCleanup(set_language, self.previous_language)

    def test_prompt_is_localized_for_every_supported_language(self):
        markers = {"it": "Trasforma l'immagine", "en": "Transform the reference image",
                   "fr": "Transforme l’image de référence", "de": "Wandle das beigefügte Referenzbild",
                   "es": "Convierte la imagen de referencia", "pt-BR": "Transforme a imagem de referência",
                   "zh-Hans": "请将我为 Demo 附上的参考图片"}
        for language, marker in markers.items():
            with self.subTest(language=language):
                set_language(language)
                prompt = wallpaper_prompt("Demo", (1080, 1920))
                self.assertIn(marker, prompt)
                self.assertIn("9:16", prompt)
                self.assertIn("1080 × 1920", prompt)

    def test_prompt_preserves_core_requirements_in_every_language(self):
        phrases = {"it": ("senza deformare", "Non rimuovere", "pixel art"),
                   "en": ("without distorting", "Do not remove", "pixel art"),
                   "fr": ("sans déformer", "Ne supprime pas", "pixel art"),
                   "de": ("ohne Figuren zu verzerren", "Entferne keine", "Pixelgrafik"),
                   "es": ("sin deformar", "No elimines", "pixel art"),
                   "pt-BR": ("sem deformar", "Não remova", "pixel art"),
                   "zh-Hans": ("不要扭曲人物", "不要删除原有签名", "像素艺术")}
        for language, required in phrases.items():
            with self.subTest(language=language):
                set_language(language)
                prompt = wallpaper_prompt("Demo", (1080, 1920))
                for phrase in required:
                    self.assertIn(phrase, prompt)

    def test_orientation_and_ratio_in_every_language(self):
        markers = {"it": ("orizzontale", "quadrato"), "en": ("landscape", "square"),
                   "fr": ("paysage", "carré"), "de": ("Querformat", "Quadratformat"),
                   "es": ("horizontal", "cuadrado"), "pt-BR": ("horizontal", "quadrado"),
                   "zh-Hans": ("横版", "方形")}
        for language, (horizontal, square) in markers.items():
            set_language(language)
            for size, ratio, orientation in [((1920, 1080), "16:9", horizontal),
                    ((3440, 1440), "43:18", horizontal), ((5120, 1440), "32:9", horizontal),
                    ((1080, 1080), "1:1", square)]:
                with self.subTest(language=language, size=size):
                    prompt = wallpaper_prompt("Demo", size)
                    self.assertIn(orientation, prompt)
                    self.assertIn(ratio, prompt)
                    self.assertIn(f"{size[0]} × {size[1]}", prompt)

    def test_custom_resolution_and_ratio(self):
        set_language("en")
        prompt = wallpaper_prompt("Demo", (1440, 2560))
        self.assertIn("9:16", prompt)
        self.assertIn("1440 × 2560", prompt)

if __name__ == "__main__":
    unittest.main()
