"""Real GSettings CLI, isolated file storage, no desktop session required."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from desktop_wallpaper import GnomeWallpaper


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("gsettings"),
                     "Linux with gsettings required")
class GSettingsIntegrationTests(unittest.TestCase):
    keys = ("picture-uri", "picture-uri-dark")

    def cli(self, action, *args):
        return subprocess.check_output(
            ["gsettings", action, "org.gnome.desktop.background", *args],
            text=True, timeout=5).strip()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, HOME=temp.name, XDG_CONFIG_HOME=temp.name,
                         GSETTINGS_BACKEND="keyfile", DBUS_SESSION_BUS_ADDRESS="disabled:")
        env.start()
        self.addCleanup(env.stop)
        schemas = subprocess.check_output(["gsettings", "list-schemas"], text=True, timeout=5)
        if "org.gnome.desktop.background" not in schemas.splitlines():
            self.skipTest("GNOME background schema missing")
        if not set(self.keys).issubset(self.cli("list-keys").splitlines()):
            self.skipTest("Both light and dark settings required")
        self.cli("set", "picture-options", "zoom")
        for key in self.keys:
            self.cli("set", key, self.image(key).as_uri())
        self.before = self.values()
        self.game = self.image("Gioco è l'ora")
        self.backend = self.engine()
        self.original = self.backend.get_wallpaper()
        self.backend.set_wallpaper(self.game)
        self.assertEqual(self.values(), [repr(self.game.as_uri())] * 2)

    def image(self, name):
        path = self.root / (name + ".png")
        Image.new("RGB", (20, 20)).save(path)
        return path

    def engine(self):
        return GnomeWallpaper("DP-1", self.root, screens=lambda: {"DP-1": (1080, 1920)})

    def values(self):
        return [self.cli("get", key) for key in self.keys]

    def test_restore(self):
        self.backend.restore_wallpaper(self.original)
        self.assertEqual(self.values(), self.before)
        self.assertFalse(self.backend.recovery.exists())

    def test_interrupted(self):
        self.engine().recover_interrupted()
        self.assertEqual(self.values(), self.before)
        self.assertFalse(self.backend.recovery.exists())

    def test_manual_override(self):
        manual = self.image("manual").as_uri()
        self.cli("set", self.keys[0], manual)
        self.backend.restore_wallpaper(self.original)
        self.assertEqual(self.values(), [repr(manual), self.before[1]])
        self.assertFalse(self.backend.recovery.exists())
