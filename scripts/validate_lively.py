"""Read-only Lively Wallpaper compatibility probe; never runs Lively commands."""
import json
import os
from pathlib import Path
import sys

STORE_FAMILY = "12030rocksdanister.LivelyWallpaper_97hta09mmv6hy"
MAX_JSON = 8 * 1024 * 1024


def data_roots(local):
    local = Path(local)
    yield "installer", local / "Lively Wallpaper"
    yield "store", local / "Packages" / STORE_FAMILY / "LocalCache" / "Local" / "Lively Wallpaper"


def read_json(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise ValueError("oversized metadata")
    return json.loads(raw.decode("utf-8-sig"))


def key(value):
    return value.casefold() if isinstance(value, str) else ""


def arrangement(value):
    if type(value) is int:
        return {0: "per", 1: "span", 2: "duplicate"}.get(value, "unknown")
    if isinstance(value, str) and value.casefold() in {"per", "span", "duplicate"}:
        return value.casefold()
    return "unknown"


def project_metadata_exists(value, root, local):
    if not isinstance(value, str) or not value:
        return False
    try:
        path = Path(value)
        if not path.is_absolute():
            return False
        # Store apps can persist their virtual LocalAppData path. Check its
        # physical counterpart for this exact package, never another root.
        if root != Path(local) / "Lively Wallpaper":
            try:
                relative = path.relative_to(Path(local) / "Lively Wallpaper")
                path = root / relative
            except ValueError:
                pass
        return (path / "LivelyInfo.json").is_file()
    except (OSError, ValueError):
        return False


def inspect_root(root, local, monitor_ids):
    report = {"settings": "missing", "layout": "missing", "arrangement": "unknown",
              "layout_entries": 0, "matched_monitors": 0, "restorable_project_candidates": 0,
              "unmatched_entries": 0, "ambiguous_entries": 0}
    try:
        settings = read_json(root / "Settings.json")
        if not isinstance(settings, dict):
            raise ValueError("invalid settings")
        report["settings"] = "readable"
        report["arrangement"] = arrangement(settings.get("WallpaperArrangement"))
    except FileNotFoundError:
        pass
    except (OSError, ValueError, UnicodeError, RecursionError):
        report["settings"] = "unreadable"
    try:
        layout = read_json(root / "WallpaperLayout.json")
        if not isinstance(layout, list):
            raise ValueError("invalid layout")
        report["layout"] = "readable"
    except FileNotFoundError:
        return report
    except (OSError, ValueError, UnicodeError, RecursionError):
        report["layout"] = "unreadable"
        return report
    report["layout_entries"] = len(layout)
    grouped = {}
    for entry in layout:
        screen = entry.get("LivelyScreen") if isinstance(entry, dict) else None
        identity = key(screen.get("DeviceId")) if isinstance(screen, dict) else ""
        if not identity or identity not in monitor_ids:
            report["unmatched_entries"] += 1
            continue
        grouped.setdefault(identity, []).append(entry)
    for entries in grouped.values():
        if len(entries) != 1:
            report["ambiguous_entries"] += len(entries)
            continue
        report["matched_monitors"] += 1
        if project_metadata_exists(entries[0].get("LivelyInfoPath"), root, local):
            report["restorable_project_candidates"] += 1
    return report


def make_report(local, monitor_ids, lively_running, platform):
    identities = {key(v) for v in monitor_ids if key(v)}
    roots = []
    if local:
        for kind, root in data_roots(local):
            if root.is_dir():
                roots.append({"installation": kind, **inspect_root(root, local, identities)})
    return {"platform": platform, "lively_running": lively_running,
            "connected_monitors": len(identities), "data_roots": roots,
            "automatic_switching_enabled": False}


def main():
    if sys.platform != "win32":
        print(json.dumps(make_report(None, [], None, sys.platform), indent=2))
        return 2
    import psutil
    from windows_wallpaper import DesktopWallpaperAPI
    running = False
    try:
        for process in psutil.process_iter(["name"]):
            if key(process.info.get("name")) == "lively.exe":
                running = True
                break
    except (psutil.Error, OSError):
        running = None
    try:
        with DesktopWallpaperAPI.open() as api:
            monitors = [monitor.id for monitor in api.monitors()]
    except (OSError, ValueError):
        monitors = []
    print(json.dumps(make_report(os.environ.get("LOCALAPPDATA"), monitors, running, sys.platform), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
