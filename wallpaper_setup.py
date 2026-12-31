"""Read-only first-run backend and monitor recommendations."""
from dataclasses import dataclass

BACKEND_MONITOR_KEYS = {"native": "native_monitor", "lively": "lively_monitor",
                        "wallpaper_engine": "monitor", "awww": "linux_monitor", "swaybg": "swaybg_monitor", "gnome": "gnome_monitor",
                        "plasma": "plasma_monitor", "xfce": "xfce_monitor"}

BACKEND_NAMES = {"native": "Windows", "lively": "Lively Wallpaper",
                 "wallpaper_engine": "Wallpaper Engine", "awww": "awww", "swaybg": "swaybg",
                 "plasma": "KDE Plasma", "gnome": "GNOME", "xfce": "Xfce"}


@dataclass(frozen=True)
class BackendOption:
    kind: str
    monitors: tuple


def monitor_id(monitor):
    return monitor if type(monitor) is int else monitor.id


def monitor_ids(monitors):
    return {monitor_id(m) for m in monitors}


def candidates(factory, *, linux, preferred):
    """Only enumerate ready backends. Never start, install or stop a service."""
    order = ("plasma", "gnome", "xfce", "swaybg", "awww") if linux else ("native", "wallpaper_engine", "lively")
    if preferred in order:
        order = (preferred, *(kind for kind in order if kind != preferred))
    result = []
    for kind in order:
        try:
            engine = factory(kind)
            monitors = tuple(engine.setup_monitors())
            if monitors:
                result.append(BackendOption(kind, monitors))
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError):
            continue
    return tuple(result)


def suggested_monitor(option, config):
    """A sole output is unambiguous; never guess among multiple displays."""
    if len(option.monitors) == 1:
        return monitor_id(option.monitors[0])
    if config["wallpaper_backend"] == option.kind:
        selected = config.get(BACKEND_MONITOR_KEYS[option.kind])
        # Numeric Wallpaper Engine default is not evidence of a user's choice
        # on a different backend; only an already selected backend can reuse it.
        if selected in monitor_ids(option.monitors):
            return selected
    return None
