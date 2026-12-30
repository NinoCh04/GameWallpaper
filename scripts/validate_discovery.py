"""Read-only installed-game discovery validation; run from the repository root."""
import argparse
import json
from pathlib import Path
import sys
import time

from app_config import default_config, read_config, state_directory
from game_detector import GameDetector


def load_validation_settings(config_path=None, use_defaults=False):
    """Read settings without saving, migrating, or creating any files."""
    if use_defaults:
        return default_config(), "defaults"
    path = Path(config_path) if config_path is not None else state_directory() / "config.json"
    if config_path is None and not path.is_file():
        return default_config(), "defaults_no_saved_config"
    return read_config(path), "saved_config"


def make_report(detector, config, settings_source, elapsed_ms, show_games=False, running=False):
    game_ids = {str(game["appid"]) for game in detector.games}
    associated = {str(appid) for appid, path in config["games"].items() if path}
    report = {
        "platform": sys.platform,
        "settings_source": settings_source,
        "duration_ms": elapsed_ms,
        "games_detected": len(game_ids),
        "wallpaper_associations": {
            "configured": len(associated),
            "matched": len(associated & game_ids),
            "not_currently_detected": len(associated - game_ids),
        },
        "adapters": [
            {
                "store": item.store,
                "automatic": item.automatic,
                "status": item.status,
                "accepted": item.accepted,
                "duplicates": item.duplicates,
                "records_read": item.records_read,
                "sources": dict(item.sources),
                "skipped": dict(item.skipped),
                "warnings": dict(item.warnings),
            }
            for item in detector.discovery_reports
        ],
    }
    # The default report is shareable: no names, IDs, paths, or raw process data.
    # Explicitly requesting titles is for the tester's private local review.
    if show_games:
        report["games"] = [
            {"name": game["name"], "appid": str(game["appid"]), "store": game["store"],
             "source": game.get("source"), "has_wallpaper_association": str(game["appid"]) in associated}
            for game in sorted(detector.games, key=lambda g: (g["store"], g["name"].casefold()))
        ]
    if running:
        detected = detector.detect_games()
        report["running_games_detected"] = len(detected)
        if show_games:
            report["running_games"] = [
                {"name": game["name"], "appid": str(game["appid"]), "store": game["store"]}
                for game in detected
            ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    settings = parser.add_mutually_exclusive_group()
    settings.add_argument("--config", type=Path, help="Read an existing configuration file")
    settings.add_argument("--defaults", action="store_true", help="Ignore saved settings, without changing them")
    parser.add_argument("--show-games", action="store_true", help="Include names and IDs for private local review")
    parser.add_argument("--running", action="store_true", help="Check recognized running games once")
    args = parser.parse_args(argv)
    try:
        config, source = load_validation_settings(args.config, args.defaults)
    except (OSError, ValueError, UnicodeError):
        print("Cannot read validation settings; no configuration was changed.", file=sys.stderr)
        return 2
    started = time.monotonic()
    detector = GameDetector(preferences=config["game_libraries"], manual_games=config["manual_games"])
    elapsed = round((time.monotonic() - started) * 1000)
    report = make_report(detector, config, source, elapsed, args.show_games, args.running)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
