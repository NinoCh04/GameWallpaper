import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from windows_startup import VALUE_NAME, RUN_KEY, startup_command, is_startup_enabled, set_startup_enabled


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name) / "path with spaces"
        root.mkdir()
        self.python = root / "python.exe"
        self.pythonw = root / "pythonw.exe"
        self.launcher = root / "launcher.py"
        self.pythonw.touch()
        self.launcher.touch()
        self.reg = MagicMock()

    def test_command_is_quoted_and_minimized(self):
        command = startup_command(self.python, self.launcher)
        first, remainder = command[1:].split('" "', 1)
        second = remainder.split('"', 1)[0]
        self.assertTrue(Path(first).samefile(self.pythonw))
        self.assertTrue(Path(second).samefile(self.launcher))
        self.assertTrue(command.endswith('" --minimized'))

    def test_missing_pythonw_fails_before_writing_registry(self):
        self.pythonw.unlink()
        with self.assertRaises(FileNotFoundError):
            set_startup_enabled(True, self.python, self.launcher, self.reg)
        self.reg.CreateKeyEx.assert_not_called()

    def test_enable_only_current_user_gamewallpaper_value(self):
        set_startup_enabled(True, self.python, self.launcher, self.reg)
        self.reg.CreateKeyEx.assert_called_once_with(
            self.reg.HKEY_CURRENT_USER, RUN_KEY, 0, self.reg.KEY_SET_VALUE
        )
        self.reg.SetValueEx.assert_called_once_with(
            self.reg.CreateKeyEx.return_value.__enter__.return_value,
            VALUE_NAME, 0, self.reg.REG_SZ, startup_command(self.python, self.launcher)
        )

    def test_disable_only_removes_named_value(self):
        set_startup_enabled(False, self.python, self.launcher, self.reg)
        self.reg.DeleteValue.assert_called_once_with(
            self.reg.OpenKey.return_value.__enter__.return_value, VALUE_NAME
        )
        self.reg.CreateKeyEx.assert_not_called()

    def test_disable_missing_value_is_safe(self):
        self.reg.DeleteValue.side_effect = FileNotFoundError()
        set_startup_enabled(False, self.python, self.launcher, self.reg)

    def test_read_missing_value_is_disabled_and_never_writes(self):
        self.reg.QueryValueEx.side_effect = FileNotFoundError()
        self.assertFalse(is_startup_enabled(self.reg))
        self.reg.SetValueEx.assert_not_called()

    def test_read_existing_value(self):
        self.reg.QueryValueEx.return_value = ("GameWallpaper.exe", self.reg.REG_SZ)
        self.assertTrue(is_startup_enabled(self.reg))


    def test_frozen_startup_directly_runs_executable(self):
        exe = self.python.parent / "GameWallpaper.exe"
        exe.touch()
        self.assertEqual(startup_command(exe, self.launcher, frozen=True), f'"{exe}" --minimized')


if __name__ == "__main__":
    unittest.main()
