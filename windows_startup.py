"""Opt-in startup for the current Windows user; never changes other applications."""
from i18n import tr
import subprocess
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "GameWallpaper"


def startup_command(python_executable, launcher, frozen=False):
    if frozen:
        exe = Path(python_executable).absolute()
        if not exe.is_file():
            raise FileNotFoundError(tr('Eseguibile GameWallpaper non trovato.'))
        return subprocess.list2cmdline([str(exe), "--minimized"])
    pythonw = Path(python_executable).absolute().with_name("pythonw.exe")
    launcher = Path(launcher).resolve()
    if not pythonw.is_file() or not launcher.is_file():
        raise FileNotFoundError(tr('Python senza console o launcher non trovato.'))
    return subprocess.list2cmdline([str(pythonw), str(launcher), "--minimized"])


def registry_module():
    import winreg
    return winreg


def is_startup_enabled(registry=None):
    reg = registry if registry is not None else registry_module()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_QUERY_VALUE) as key:
            value, _ = reg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except FileNotFoundError:
        return False


def set_startup_enabled(enabled, python_executable, launcher, registry=None, frozen=False):
    reg = registry if registry is not None else registry_module()
    if enabled:
        command = startup_command(python_executable, launcher, frozen=frozen)
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, command)
    else:
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
                reg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            pass
