"""Bounded local diagnostics; no remote telemetry."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER = logging.getLogger("gamewallpaper")


def setup_logging(state_dir):
    path = Path(state_dir) / "gamewallpaper.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not LOGGER.handlers:
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOGGER.addHandler(handler)
        LOGGER.setLevel(logging.INFO)
        LOGGER.propagate = False
    return path
