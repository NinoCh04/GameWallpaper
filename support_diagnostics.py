"""Read-only, allowlisted support snapshot. No raw logs or identifiers."""
import json
import re
from pathlib import Path

BACKENDS = {"native": "native_monitor", "wallpaper_engine": "monitor", "lively": "lively_monitor",
            "swaybg": "swaybg_monitor", "awww": "linux_monitor", "plasma": "plasma_monitor",
            "gnome": "gnome_monitor", "xfce": "xfce_monitor"}
STORES = frozenset({"steam", "epic", "gog", "ubisoft", "ea", "bnet", "xbox", "manual",
                    "lutris", "bottles", "amazon", "shared_uninstall_registry", "unknown"})
STATUSES = frozenset({"ok", "partial", "failed", "cancelled"})
VERSION = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}(?:-beta\.[0-9]{1,4})?")


def fixed(value, allowed):
    return value if type(value) is str and value in allowed else "unknown"


def count(value):
    return value if type(value) is int and value >= 0 else None


def total(counter):
    return sum(value for value in counter.values() if count(value) is not None) if isinstance(counter, dict) else None


def check_bool(probe):
    try:
        value = probe()
        return value if type(value) is bool else None
    except Exception:
        # A diagnostic failure must not expose raw exception text or prevent
        # the remaining checks.
        return None


def library_summary(config, detector):
    games = getattr(detector, "games", ())
    games = games if isinstance(games, (list, tuple)) else ()
    detected = {str(game["appid"]) for game in games
                if isinstance(game, dict) and type(game.get("appid")) in (str, int)}
    associations = config.get("games", {})
    associated = {str(appid) for appid, path in associations.items() if path} if isinstance(associations, dict) else set()
    reports = getattr(detector, "discovery_reports", ())
    reports = reports if isinstance(reports, (list, tuple)) else ()
    adapters = []
    for item in reports:
        automatic = getattr(item, "automatic", None)
        adapters.append({
            "store": fixed(getattr(item, "store", None), STORES),
            "status": fixed(getattr(item, "status", None), STATUSES),
            "automatic": automatic if type(automatic) is bool else None,
            "accepted": count(getattr(item, "accepted", None)),
            "duplicates": count(getattr(item, "duplicates", None)),
            "records_read": count(getattr(item, "records_read", None)),
            "skipped_count": total(getattr(item, "skipped", None)),
            "warning_count": total(getattr(item, "warnings", None)),
        })
    return {"detected_games": len(detected), "associations": len(associated),
            "matched_associations": len(associated & detected),
            "undetected_associations": len(associated - detected), "adapters": adapters}


def target_id(value):
    return value if type(value) is int else getattr(value, "id", None)


def valid_target(value):
    return (type(value) is int and value >= 0) or (type(value) is str and bool(value))


def snapshot(config, detector, factory, *, version, system, session_active,
             wallpaper_engine_running, lively_running, picture_mode, recovery_pending):
    """Compose only explicit scalar fields; never serialize config, game or log data."""
    backend = fixed(config.get("wallpaper_backend"), BACKENDS)
    target = config.get(BACKENDS.get(backend)) if backend in BACKENDS else None
    configured = valid_target(target)
    backend_state = "unavailable"
    enumeration = None
    if backend != "unknown":
        try:
            engine = factory(backend)
            if engine is not None:
                backend_state = "created"
                outputs = {target_id(item) for item in engine.available_monitors()}
                enumeration = {item for item in outputs if valid_target(item)}
        except Exception:
            pass
    target_state = ("not_configured" if not configured else "not_verified" if enumeration is None
                    else "listed" if target in enumeration else "not_listed")
    return {
        "schema_version": 1,
        "app_version": version if type(version) is str and VERSION.fullmatch(version) else "unknown",
        "platform": fixed(system, {"win32", "linux", "darwin"}),
        "wallpaper": {
            "backend": backend,
            "backend_state": backend_state,
            "target_state": target_state,
            "enumerated_targets": len(enumeration) if enumeration is not None else None,
            "session_active": session_active if type(session_active) is bool else None,
            "wallpaper_engine_running": check_bool(wallpaper_engine_running),
            "lively_running": check_bool(lively_running),
            "windows_picture_mode": check_bool(picture_mode),
            "lively_recovery_pending": check_bool(recovery_pending),
        },
        "library": library_summary(config, detector),
    }


def recommendations(report):
    """Stable codes, not translated or user-derived error messages."""
    w, lib = report["wallpaper"], report["library"]
    actions = []
    if w["lively_recovery_pending"] is True:
        actions.append("recovery")
    if w["backend_state"] == "unavailable":
        actions.append("backend")
    elif w["enumerated_targets"] is None:
        actions.append("verification")
    if w["target_state"] in ("not_configured", "not_listed"):
        actions.append("monitor")
    if w["backend"] == "native":
        if w["wallpaper_engine_running"] is True:
            actions.append("native_close_we")
        if w["lively_running"] is True:
            actions.append("close_lively")
        if w["windows_picture_mode"] is False:
            actions.append("static_picture")
    elif w["backend"] == "wallpaper_engine":
        if w["wallpaper_engine_running"] is False:
            actions.append("start_we")
        if w["lively_running"] is True:
            actions.append("close_lively")
    elif w["backend"] == "lively":
        if w["wallpaper_engine_running"] is True:
            actions.append("lively_close_we")
        if w["lively_running"] is False:
            actions.append("start_lively")
    relevant = {"native": ("windows_picture_mode", "wallpaper_engine_running", "lively_running"),
                "wallpaper_engine": ("wallpaper_engine_running", "lively_running"),
                "lively": ("wallpaper_engine_running", "lively_running", "lively_recovery_pending")}
    if any(w[field] is None for field in relevant.get(w["backend"], ())):
        actions.append("incomplete")
    if lib["detected_games"] == 0 or any(a["status"] in ("failed", "partial", "cancelled") for a in lib["adapters"]):
        actions.append("libraries")
    return tuple(actions)


def report_text(report):
    return json.dumps(report, indent=2, ensure_ascii=True) + "\n"


def save_new_report(filename, text):
    """Require a new file, so an accidental selection cannot replace settings."""
    with Path(filename).open("x", encoding="utf-8", newline="\n") as file:
        file.write(text)
