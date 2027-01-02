"""Read-only Windows first-run backend and monitor recommendations."""
from dataclasses import dataclass

BACKEND_MONITOR_KEYS = {"native": "native_monitor", "wallpaper_engine": "monitor",
                        "lively": "lively_monitor"}


@dataclass(frozen=True)
class BackendOption:
    kind: str
    monitors: tuple


def monitor_id(monitor):
    return monitor if type(monitor) is int else monitor.id


def monitor_ids(monitors):
    return {monitor_id(monitor) for monitor in monitors}


def candidates(factory, preferred):
    """Enumerate ready backends without starting or changing any of them."""
    order = tuple(BACKEND_MONITOR_KEYS)
    if preferred in order:
        order = (preferred, *(kind for kind in order if kind != preferred))
    result = []
    for kind in order:
        try:
            monitors = tuple(factory(kind).setup_monitors())
            if monitors:
                result.append(BackendOption(kind, monitors))
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError):
            continue
    return tuple(result)


def suggested_monitor(option, config):
    """Preselect a sole display or a previously chosen, still-ready target."""
    if len(option.monitors) == 1:
        return monitor_id(option.monitors[0])
    if config["wallpaper_backend"] == option.kind:
        selected = config.get(BACKEND_MONITOR_KEYS[option.kind])
        if selected in monitor_ids(option.monitors):
            return selected
    return None
