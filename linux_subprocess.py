"""Use host libraries for external Linux desktop commands in frozen builds."""
import os
import sys


def host_environment(environment=None, frozen=None):
    env = dict(os.environ if environment is None else environment)
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen and sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
        # The host command should not load Qt plugins from GameWallpaper.
        for key in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH"):
            env.pop(key, None)
    return env
