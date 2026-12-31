"""Simulated native desktop settings; no real user preferences are touched."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from desktop_wallpaper import GnomeWallpaper, PlasmaWallpaper, XfceWallpaper
from platform_support import linux_desktop_backends, linux_default_backend
from wallpaper_images import Monitor


class NativeDesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.original = self.root / "original.png"
        self.dark = self.root / "dark.png"
        self.game = self.root / "game's wallpaper.png"
        self.external = self.root / "external.png"
        for path in (self.original, self.dark, self.game, self.external):
            Image.new("RGB", (4, 4), "blue").save(path)
        self.outputs = {"DP-1": Monitor("DP-1", 0, 0, 1080, 1920)}
        self.logical = {"DP-1": (0, 0, 1080, 1920)}

    def test_platform_detection_and_no_xwayland_guessing(self):
        for desktop, session, qt, expected in (
                ("KDE", "wayland", "wayland", ("plasma",)),
                ("KDE", "x11", "xcb", ("plasma",)),
                ("ubuntu:GNOME", "wayland", "wayland", ("gnome",)),
                ("GNOME", "x11", "xcb", ("gnome",)),
                ("XFCE", "x11", "xcb", ("xfce",)),
                ("Hyprland", "wayland", "wayland", ("swaybg", "awww")),
                ("GNOME", "wayland", "xcb", ()),
                ("XFCE", "wayland", "wayland", ()),
                ("Openbox", "x11", "xcb", ())):
            with self.subTest(desktop=desktop, session=session, qt=qt):
                self.assertEqual(linux_desktop_backends(qt, {"XDG_CURRENT_DESKTOP": desktop,
                    "XDG_SESSION_TYPE": session, "DISPLAY": ":0"}), expected)
        self.assertEqual(linux_default_backend({"XDG_CURRENT_DESKTOP": "KDE"}), "plasma")

    def gnome(self):
        self.values = {"picture-uri": self.original.as_uri(), "picture-uri-dark": self.dark.as_uri(),
                       "picture-options": "zoom"}
        self.commands = []
        def run(args):
            self.commands.append(args)
            command, schema, *tail = args[1:]
            self.assertEqual(schema, "org.gnome.desktop.background")
            if command == "list-keys":
                return "\n".join(self.values)
            if command == "writable":
                return "true"
            if command == "get":
                return json.dumps(self.values[tail[0]])
            if command == "set":
                self.values[tail[0]] = json.loads(tail[1])
                return ""
            raise AssertionError(args)
        return GnomeWallpaper("DP-1", self.root, screens=lambda: self.outputs,
                              executable="gsettings", runner=run)

    def test_gnome_light_dark_restore_even_after_hotplug(self):
        engine = self.gnome()
        self.assertEqual([m.id for m in engine.setup_monitors()], ["DP-1"])
        self.assertFalse(any(c[1] == "set" for c in self.commands))
        original = engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        self.assertTrue(engine.recovery.exists())
        self.assertEqual(self.values["picture-uri"], self.game.as_uri())
        self.assertEqual(self.values["picture-uri-dark"], self.game.as_uri())
        self.outputs["DP-2"] = Monitor("DP-2", 1080, 0, 1920, 1080)
        self.assertEqual(engine.setup_monitors(), [])
        with self.assertRaises(OSError):
            engine.set_wallpaper(self.external)
        engine.restore_wallpaper(original)
        self.assertEqual(self.values["picture-uri"], self.original.as_uri())
        self.assertEqual(self.values["picture-uri-dark"], self.dark.as_uri())
        self.assertFalse(engine.recovery.exists())

    def test_gnome_never_applies_global_setting_on_multiple_outputs(self):
        engine = self.gnome()
        self.outputs["DP-2"] = Monitor("DP-2", 1080, 0, 1920, 1080)
        self.assertEqual(engine.setup_monitors(), [])
        with self.assertRaises(OSError):
            engine.get_wallpaper()
        self.assertFalse(any(c[1] == "set" for c in self.commands))

    def test_gnome_external_change_preserved_and_journal_blocks_restart(self):
        engine = self.gnome()
        original = engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        restarted = GnomeWallpaper("DP-1", self.root, screens=lambda: self.outputs,
                                   executable="gsettings", runner=engine.runner)
        with self.assertRaises(OSError):
            restarted.get_wallpaper()
        self.values["picture-uri-dark"] = self.external.as_uri()
        engine.restore_wallpaper(original)
        self.assertEqual(self.values["picture-uri-dark"], self.external.as_uri())
        self.assertEqual(self.values["picture-uri"], self.original.as_uri())

    def test_gnome_crash_recovery_preserves_external_change(self):
        engine = self.gnome()
        engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        self.values["picture-uri-dark"] = self.external.as_uri()
        restarted = GnomeWallpaper("DP-1", self.root, screens=lambda: self.outputs,
                                   executable="gsettings", runner=engine.runner)
        restarted.recover_interrupted()
        self.assertEqual(self.values["picture-uri"], self.original.as_uri())
        self.assertEqual(self.values["picture-uri-dark"], self.external.as_uri())
        self.assertFalse(restarted.recovery.exists())

    def test_gnome_missing_original_blocks_crash_recovery(self):
        engine = self.gnome()
        engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        self.dark.unlink()
        restarted = GnomeWallpaper("DP-1", self.root, screens=lambda: self.outputs,
                                   executable="gsettings", runner=engine.runner)
        before = dict(self.values)
        with self.assertRaises(OSError):
            restarted.recover_interrupted()
        self.assertEqual(self.values, before)
        self.assertTrue(restarted.recovery.exists())

    def xfce(self):
        prefix = "/backdrop/screen0/monitorDP-1/workspace0"
        self.key = prefix + "/last-image"
        self.values = {self.key: str(self.original), prefix + "/image-style": "5",
                       "/backdrop/single-workspace-mode": "true", "/backdrop/single-workspace-number": "0",
                       "/backdrop/screen0/monitorDP-2/workspace0/last-image": str(self.dark)}
        self.commands = []
        def run(args):
            self.commands.append(args)
            self.assertEqual(args[1:3], ["-c", "xfce4-desktop"])
            if args[3] == "-l":
                return "\n".join(self.values)
            if len(args) == 5:
                return self.values[args[4]]
            self.assertEqual(args[5], "-s")
            self.values[args[4]] = args[6]
            return ""
        return XfceWallpaper("DP-1", self.root, screens=lambda: self.outputs,
                             executable="xfconf-query", runner=run)

    def test_xfce_targets_existing_named_output_and_restores(self):
        engine = self.xfce()
        original = engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        self.assertEqual(self.values[self.key], str(self.game))
        engine.restore_wallpaper(original)
        self.assertEqual(self.values[self.key], str(self.original))
        writes = [c for c in self.commands if "-s" in c]
        self.assertEqual({c[4] for c in writes}, {self.key})
        self.assertEqual(self.values["/backdrop/screen0/monitorDP-2/workspace0/last-image"], str(self.dark))

    def test_xfce_rejects_spanning_and_workspace_ambiguity(self):
        engine = self.xfce()
        self.values[self.key.rsplit("/", 1)[0] + "/image-style"] = "6"
        self.assertEqual(engine.setup_monitors(), [])
        self.values[self.key.rsplit("/", 1)[0] + "/image-style"] = "5"
        self.values["/backdrop/single-workspace-mode"] = "false"
        self.assertEqual(engine.setup_monitors(), [])
        self.assertFalse(any("-s" in c for c in self.commands))

    def plasma(self):
        self.rows = [
            {"activity": "a", "id": 99, "screen": 7, "geometry": [0, 0, 1080, 1920], "image": self.original.as_uri()},
            {"activity": "a", "id": 42, "screen": 0, "geometry": [1080, 0, 1920, 1080], "image": self.dark.as_uri()}]
        self.outputs["DP-2"] = Monitor("DP-2", 1080, 0, 1920, 1080)
        self.logical["DP-2"] = (1080, 0, 1920, 1080)
        self.commands = []
        def run(args):
            self.commands.append(args)
            script = args[-1]
            if "var result = []" in script:
                return json.dumps(self.rows)
            data = json.loads(script.split("var p = ", 1)[1].split(";\n", 1)[0])
            self.assertIn('d.readConfig("Image","") !== p[4]', script)
            self.assertEqual(data[:4], ["a", 99, 7, [0, 0, 1080, 1920]])
            self.assertEqual(self.rows[0]["image"], data[4])
            self.rows[0]["image"] = data[5]
            return "ok"
        return PlasmaWallpaper("DP-1", self.root, screens=lambda: self.outputs,
                               logical_screens=lambda: self.logical, executable="qdbus6", runner=run)

    def test_plasma_matches_logical_geometry_not_monitor_index(self):
        engine = self.plasma()
        self.assertEqual(len(engine.setup_monitors()), 2)
        original = engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        self.assertEqual(self.rows[0]["image"], self.game.as_uri())
        self.assertEqual(self.rows[1]["image"], self.dark.as_uri())
        engine.restore_wallpaper(original)
        self.assertEqual(self.rows[0]["image"], self.original.as_uri())

    def test_plasma_crash_recovery_and_context_change(self):
        engine = self.plasma()
        engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        restarted = PlasmaWallpaper("DP-1", self.root, screens=lambda: self.outputs,
            logical_screens=lambda: self.logical, executable="qdbus6", runner=engine.runner)
        self.rows[0]["activity"] = "different"
        with self.assertRaises(OSError):
            restarted.recover_interrupted()
        self.assertEqual(self.rows[0]["image"], self.game.as_uri())
        self.assertTrue(restarted.recovery.exists())
        self.rows[0]["activity"] = "a"
        restarted.recover_interrupted()
        self.assertEqual(self.rows[0]["image"], self.original.as_uri())
        self.assertEqual(self.rows[1]["image"], self.dark.as_uri())
        self.assertFalse(restarted.recovery.exists())

    def test_plasma_mirror_or_activity_change_fails_closed(self):
        engine = self.plasma()
        original = engine.get_wallpaper()
        engine.set_wallpaper(self.game)
        self.rows[0]["activity"] = "different"
        with self.assertRaises(OSError):
            engine.restore_wallpaper(original)
        self.assertTrue(engine.recovery.exists())
        self.logical["DP-2"] = self.logical["DP-1"]
        self.assertEqual(engine.setup_monitors(), [])


if __name__ == "__main__":
    unittest.main()
