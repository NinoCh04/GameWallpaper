"""Read-only Linux capability report; optional explicit, temporary Wayland probe."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from app_config import state_directory
from game_detector import GameDetector
from linux_wallpaper import AwwwWallpaper, OUTPUT_NAME
from platform_support import is_linux, linux_steam_roots, linux_desktop_backends
from wallpaper_images import Monitor
from desktop_wallpaper import GnomeWallpaper, PlasmaWallpaper, XfceWallpaper
from wallpaper_setup import BACKEND_MONITOR_KEYS
from recovery_journal import pending_kinds
from linux_dependencies import dependency_report
from linux_startup import is_startup_enabled
from scripts.validate_discovery import load_validation_settings


def qt_outputs():
    """Wayland connector names and physical resolution, never EDID serials."""
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication(["validate-linux"])
    outputs = []
    for screen in app.screens():
        size = screen.size()
        ratio = screen.devicePixelRatio()
        outputs.append({"name": screen.name(), "width": round(size.width() * ratio),
                        "height": round(size.height() * ratio)})
    return app, outputs


def report():
    config, source = load_validation_settings()
    detector = GameDetector(preferences=config["game_libraries"], manual_games=config["manual_games"])
    result = {
        "platform": sys.platform,
        "session_type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        "settings_source": source,
        "steam_client_roots": len(linux_steam_roots(os.environ)),
        "installed_games": len(detector.games),
        "running_games_detected": len(detector.detect_games()),
        "adapters": [{"store": item.store, "accepted": item.accepted, "status": item.status}
                     for item in detector.discovery_reports],
        "available_commands": {name: bool(shutil.which(name)) for name in
                               ("awww", "awww-daemon", "swww", "hyprpaper", "swaybg", "mpvpaper", "omarchy-shell", "qdbus6", "qdbus-qt6", "qdbus", "gdbus", "gsettings", "xfconf-query")},
        "wallpaper_backend": config["wallpaper_backend"],
        "awww_outputs": [],
        "automatic_switching_ready": False,
    }
    try:
        # Keep the application alive until after querying the screens.
        if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY") or os.environ.get("QT_QPA_PLATFORM")):
            raise ImportError("No graphical session")
        app, outputs = qt_outputs()
        result["qt_platform"] = app.platformName()
        result["connected_outputs"] = outputs
    except ImportError:
        result["qt_platform"] = "unavailable"
        result["connected_outputs"] = []
    if result["available_commands"]["awww"]:
        try:
            backend = AwwwWallpaper(config["linux_monitor"], state_directory())
            output_map = backend._query()
            result["awww_outputs"] = [{"name": o.name, "width": o.width, "height": o.height,
                                       "static_image_reported": bool(o.image)}
                                      for o in output_map.values()]
            selected = output_map.get(config["linux_monitor"])
            if config["wallpaper_backend"] == "awww":
                result["automatic_switching_ready"] = bool(
                    selected and selected.image and Path(selected.image).is_file()
                    and AwwwWallpaper.supports_wallpaper(selected.image)
                    and "awww" in linux_desktop_backends(result["qt_platform"])
                    and any(o["name"] == selected.name for o in result["connected_outputs"]))
        except (OSError, ValueError):
            result["awww_query"] = "unavailable"
    result["desktop_backend_candidates"] = list(linux_desktop_backends(result["qt_platform"]))
    if config["wallpaper_backend"] == "swaybg":
        result["automatic_switching_ready"] = bool(
            result["available_commands"]["swaybg"] and "swaybg" in result["desktop_backend_candidates"]
            and any(o["name"] == config["swaybg_monitor"] for o in result["connected_outputs"]))
    kind = config["wallpaper_backend"]
    if kind in ("gnome", "xfce", "plasma") and kind in result["desktop_backend_candidates"]:
        def screens():
            return {screen.name(): Monitor(screen.name(), screen.geometry().x(), screen.geometry().y(),
                round(screen.size().width() * screen.devicePixelRatio()),
                round(screen.size().height() * screen.devicePixelRatio())) for screen in app.screens()}
        def logical():
            return {screen.name(): (screen.geometry().x(), screen.geometry().y(),
                screen.geometry().width(), screen.geometry().height()) for screen in app.screens()}
        cls = {"gnome": GnomeWallpaper, "plasma": PlasmaWallpaper, "xfce": XfceWallpaper}[kind]
        extra = {"logical_screens": logical} if kind == "plasma" else {}
        try:
            selected = config[BACKEND_MONITOR_KEYS[kind]]
            engine = cls(selected, state_directory(), screens=screens, **extra)
            ready = [monitor.id for monitor in engine.setup_monitors()]
            result["native_ready_outputs"] = ready
            result["automatic_switching_ready"] = selected in ready
        except (OSError, ValueError):
            result["native_ready_outputs"] = []
    result["dependency_status"] = dependency_report(result["qt_platform"])
    result["recovery_pending"] = list(pending_kinds(state_directory()))
    if result["recovery_pending"]:
        result["automatic_switching_ready"] = False
    try:
        result["autostart_enabled"] = is_startup_enabled()
    except OSError:
        result["autostart_enabled"] = None
    return result


def probe(output):
    """Show an unmistakable solid image for 8 seconds, then stop only our process."""
    if os.environ.get("XDG_SESSION_TYPE") != "wayland" or not OUTPUT_NAME.fullmatch(output):
        raise ValueError("A valid Wayland output is required.")
    executable = shutil.which("swaybg")
    if not executable:
        raise OSError("swaybg is not installed.")
    app, outputs = qt_outputs()
    if not app.platformName().startswith("wayland") or output not in {o["name"] for o in outputs}:
        raise ValueError("Output is not present in the Wayland session.")
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="gamewallpaper-probe-") as folder:
        image = Path(folder) / "probe.png"
        Image.new("RGB", (320, 320), (24, 160, 142)).save(image)
        print(f"Testing {output} for 8 seconds. The selected display may turn teal.", flush=True)
        process = subprocess.Popen([executable, "-o", output, "-i", str(image), "-m", "fill"])
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise OSError("swaybg exited before the probe finished.")
                time.sleep(0.1)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    print("Probe stopped. Check that the previous wallpaper is visible again.", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe-swaybg", metavar="OUTPUT", help="Explicitly show a temporary test image on one output.")
    args = parser.parse_args(argv)
    if not is_linux():
        parser.error("Linux is required.")
    try:
        if args.probe_swaybg:
            probe(args.probe_swaybg)
        else:
            print(json.dumps(report(), indent=2))
    except (OSError, ValueError, ImportError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
