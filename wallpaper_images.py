"""Shared monitor description and bounded static image validation."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
from PIL import Image
from i18n import tr

STATIC_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_BYTES = 100 * 1024 * 1024
MAX_PIXELS = 64_000_000


@dataclass(frozen=True)
class Monitor:
    id: str
    x: int
    y: int
    width: int
    height: int


def same_path(a, b):
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_image(path):
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(tr("Immagine troppo grande o non valida."))
        with Image.open(path) as image:
            if (image.format not in {"JPEG", "PNG", "BMP", "WEBP"}
                    or image.width * image.height > MAX_PIXELS
                    or getattr(image, "is_animated", False)):
                raise ValueError(tr("Immagine troppo grande o non valida."))
            image_format = image.format
            image.verify()
        return image_format
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(tr("Immagine troppo grande o non valida.")) from error


