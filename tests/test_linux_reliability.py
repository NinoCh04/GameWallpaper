"""Local fixtures only; no real desktop or package-manager changes."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import linux_startup as startup
from linux_dependencies import dependency_report, install_suggestion, system_release
from recovery_journal import journal_path, pending_kinds, recover_pending, write_journal
from scripts.build_linux_appimage import main as appimage_main, stage_appdir
from linux_subprocess import host_environment


class LinuxStartupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.env = {"HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root / "config")}
        self.python = self.root / "virtual env" / "bin" / "python"
        self.python.parent.mkdir(parents=True)
        self.python.write_text("#!/bin/sh\n")
        self.python.chmod(0o755)
        self.launcher = self.root / "launch app.py"
        self.launcher.touch()

    def test_explicit_opt_in_and_removal(self):
        if os.name != "posix":
            self.skipTest("POSIX executable permissions")
        self.assertFalse(startup.is_startup_enabled(self.env))
        startup.set_startup_enabled(True, self.python, self.launcher, environment=self.env)
        path = startup.startup_path(self.env)
        self.assertTrue(startup.is_startup_enabled(self.env))
        self.assertIn(f'Exec="{self.python}" "{self.launcher}" "--minimized"', path.read_text())
        startup.set_startup_enabled(False, self.python, self.launcher, environment=self.env)
        self.assertFalse(path.exists())

    def test_venv_symlink_and_appimage(self):
        if os.name != "posix":
            self.skipTest("POSIX executable permissions")
        real = self.root / "real-python"
        self.python.rename(real)
        self.python.symlink_to(real)
        self.assertIn(str(self.python), startup.startup_command(self.python, self.launcher, environment=self.env))
        self.assertNotIn(str(real), startup.startup_command(self.python, self.launcher, environment=self.env))
        appimage = self.root / "GameWallpaper.AppImage"
        appimage.write_text("test")
        appimage.chmod(0o755)
        result = startup.startup_command("/tmp/transient/exe", "", frozen=True,
                                         environment={**self.env, "APPIMAGE": str(appimage)})
        self.assertIn(str(appimage), result)
        self.assertNotIn("transient", result)

    def test_reject_unsafe_and_foreign_entry(self):
        with self.assertRaises(ValueError):
            startup._quote("test%f")
        self.assertEqual(startup._quote('a$b'), '"a\\\\$b"')
        path = startup.startup_path(self.env)
        path.parent.mkdir(parents=True)
        path.write_text("[Desktop Entry]\nExec=foreign\n")
        for enabled in (False, True):
            with self.assertRaises(OSError):
                startup.set_startup_enabled(enabled, self.python, self.launcher, environment=self.env)
        self.assertEqual(path.read_text(), "[Desktop Entry]\nExec=foreign\n")


class DependencyTests(unittest.TestCase):
    def test_guidance_for_missing_swaybg_only(self):
        env = {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "Hyprland"}
        for release, manager, expected in (
                ({"ID": "omarchy", "ID_LIKE": "arch"}, "pacman", "sudo pacman -S swaybg"),
                ({"ID": "ubuntu", "ID_LIKE": "debian"}, "apt", "sudo apt install swaybg"),
                ({"ID": "fedora"}, "dnf", "sudo dnf install swaybg"),
                ({"ID": "bazzite", "ID_LIKE": "fedora"}, "dnf", None)):
            with self.subTest(release=release):
                which = lambda name: name if name == manager else None
                self.assertEqual(install_suggestion("swaybg", "wayland", release=release,
                    environment=env, which=which), expected)
                self.assertIsNone(install_suggestion("swaybg", "xcb", release=release,
                    environment=env, which=which))
        self.assertEqual(dependency_report("wayland", env, which=lambda name: None)["swaybg"],
                         {"compatible": True, "missing_commands": ["swaybg"]})
        self.assertIsNone(install_suggestion("swaybg", "wayland", release={"ID": "arch"},
            environment=env, which=lambda name: name))

    def test_release_parsing_never_executes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "os-release"
            path.write_text('ID=omarchy\nID_LIKE="arch"\nNAME="$(touch /unexpected)"\n')
            self.assertEqual(system_release(path), {"ID": "omarchy", "ID_LIKE": "arch"})


class RecoveryJournalTests(unittest.TestCase):
    def test_malformed_record_never_constructs_backend(self):
        with tempfile.TemporaryDirectory() as folder:
            path = journal_path(folder, "gnome")
            path.write_text("invalid json")
            factory = Mock()
            self.assertEqual(recover_pending(folder, factory), ("gnome",))
            factory.assert_not_called()
            self.assertTrue(path.exists())
            write_journal(path, {"backend": "gnome", "monitor": "--all"})
            self.assertEqual(recover_pending(folder, factory), ("gnome",))
            factory.assert_not_called()

    def test_valid_record_dispatched_to_exact_target(self):
        with tempfile.TemporaryDirectory() as folder:
            path = journal_path(folder, "awww")
            write_journal(path, {"backend": "awww", "monitor": "DP-3"})
            factory = Mock()
            factory.return_value.recover_interrupted.side_effect = path.unlink
            self.assertEqual(recover_pending(folder, factory), ())
            factory.assert_called_once_with("awww", "DP-3")
            self.assertEqual(pending_kinds(folder), ())


class HostEnvironmentTests(unittest.TestCase):
    def test_external_commands_use_host_libraries(self):
        env = {"LD_LIBRARY_PATH": "/bundled", "LD_LIBRARY_PATH_ORIG": "/host",
               "QT_PLUGIN_PATH": "/bundled/qt", "WAYLAND_DISPLAY": "wayland-1"}
        with patch("linux_subprocess.sys.platform", "linux"):
            result = host_environment(env, frozen=True)
            self.assertEqual(result, {"LD_LIBRARY_PATH": "/host", "WAYLAND_DISPLAY": "wayland-1"})
            self.assertEqual(host_environment(env, frozen=False), env)
            self.assertNotIn("LD_LIBRARY_PATH", host_environment({"LD_LIBRARY_PATH": "/bundled"}, frozen=True))


class AppImageTests(unittest.TestCase):
    def test_plan_never_builds(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("subprocess.run") as run:
            self.assertEqual(appimage_main([]), 0)
        self.assertEqual(json.loads(output.getvalue())["mode"], "plan")
        run.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "POSIX appdir")
    def test_staging_entry_and_notices(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frozen = root / "frozen"
            frozen.mkdir()
            binary = frozen / "gamewallpaper"
            binary.write_text("#!/bin/sh\n")
            binary.chmod(0o755)
            (frozen / "link").symlink_to("gamewallpaper")
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
                (root / name).write_text(name)
            destination = root / "AppDir"
            stage_appdir(root, frozen, destination)
            self.assertTrue(os.access(destination / "AppRun", os.X_OK))
            self.assertTrue((destination / "usr/bin/gamewallpaper/link").is_symlink())
            self.assertTrue((destination / "usr/share/doc/gamewallpaper/LICENSE").is_file())
            self.assertTrue((destination / "gamewallpaper.png").is_file())


if __name__ == "__main__":
    unittest.main()
