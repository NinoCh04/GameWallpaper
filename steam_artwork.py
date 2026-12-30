"""Prepare monitor-sized wallpapers from Steam artwork with Pillow only."""
from i18n import tr
import re
import math
import tempfile
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from app_config import state_directory, DEFAULT_ARTWORK_SIZE, normalize_artwork_size
from game_libraries import valid_game_id

SIZE = DEFAULT_ARTWORK_SIZE
MAX_PIXELS = 24_000_000
MAX_BYTES = 25 * 1024 * 1024
# Never use logo-only or blurred hero assets as the original image.
NAMES = ("library_capsule", "library_600x900", "library_600x900_2x",
         "library_hero", "library_header", "header")
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def default_artwork_dir():
    return state_directory() / "artwork"


def has_valid_association(base_dir, previous):
    return bool(previous and (Path(base_dir) / previous).is_file())


def artwork_target(output_dir, appid, fit_mode="contain"):
    # Keep the existing standard cache filenames.
    if fit_mode == "fill":
        name = f"{appid}-portrait-v3-fill-standard.jpg"
    elif fit_mode == "contain":
        name = f"{appid}-portrait-v1.jpg"
    else:
        raise ValueError(tr('Adattamento non valido.'))
    return Path(output_dir) / name


def resolution_artwork_dir(root, size=SIZE):
    size = normalize_artwork_size(size)
    if size is None:
        raise ValueError(tr('Risoluzione non valida.'))
    root = Path(root)
    return root if size == SIZE else root / f"size-{size[0]}x{size[1]}"


def generated_artwork_dir(root, path):
    root, parent = Path(root).resolve(), Path(path).resolve().parent
    if parent == root:
        return parent
    match = re.fullmatch(r"size-(\d+)x(\d+)", parent.name)
    if parent.parent == root and match and normalize_artwork_size(tuple(map(int, match.groups()))):
        return parent
    return None


def needs_artwork(base_dir, artwork_dir, appid, previous, fit_mode="contain", size=SIZE):
    if not has_valid_association(base_dir, previous):
        return True
    # Refresh only ordinary Steam artwork. Preserve all legacy generated,
    # enhanced and manually imported wallpapers after migration.
    current = (Path(base_dir) / previous).resolve()
    directory = generated_artwork_dir(artwork_dir, current)
    if directory is not None:
        for mode in ("contain", "fill"):
            if current == artwork_target(directory, appid, mode).resolve():
                return (mode != fit_mode or
                        directory != resolution_artwork_dir(artwork_dir, size).resolve())
    return False


def valid_wallpaper(path, size=SIZE):
    try:
        if path.is_file():
            with Image.open(path) as existing:
                if existing.size == size and existing.format == "JPEG":
                    existing.verify()
                    return True
    except (OSError, ValueError, Image.DecompressionBombError):
        pass
    return False


def valid_cover(path):
    """Reject corrupt or oversized cover files before caching them."""
    try:
        path = Path(path)
        if path.stat().st_size > MAX_BYTES:
            return False
        with Image.open(path) as image:
            if image.format not in ("JPEG", "PNG", "WEBP") or image.width * image.height > MAX_PIXELS:
                return False
            image.verify()
            return True
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False


def source_candidates(steam_path, appid, cover_path=None, min_dimension=280, size=SIZE):
    if not valid_game_id(appid):
        return []
    appid = str(appid)
    cache = Path(steam_path) / "appcache" / "librarycache" if steam_path is not None else None
    folder = cache / appid if cache is not None else None
    paths = []
    if appid.isdecimal() and folder is not None and folder.is_dir():
        paths.extend(p for p in folder.rglob("*")
                     if p.stem.lower() in NAMES and p.suffix.lower() in EXTENSIONS)
    # Older Steam library cache layout.
    if appid.isdecimal() and cache is not None:
        for name in NAMES:
            for ext in sorted(EXTENSIONS):
                paths.append(cache / f"{appid}_{name}{ext}")
    if cover_path:
        paths.append(Path(cover_path))
    ranked = []
    for path in dict.fromkeys(paths):
        try:
            if not path.is_file() or path.stat().st_size > MAX_BYTES:
                continue
            with Image.open(path) as image:
                w, h = image.size
                if min(w, h) < min_dimension or w * h > MAX_PIXELS:
                    continue
                orientation = image.getexif().get(274)
                if orientation in (5, 6, 7, 8):
                    w, h = h, w
                # Match the target's orientation; for nonlegacy formats also
                # prefer a similar aspect ratio to avoid needless cropping.
                tw, th = size
                same_orientation = (w > h and tw > th) or (w < h and tw < th) or (w == h and tw == th)
                ratio_match = -abs(math.log((w / h) / (tw / th))) if size != SIZE else 0
                rank = (same_orientation, ratio_match, w * h, path != Path(cover_path) if cover_path else True)
                ranked.append((rank, path))
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [path for _, path in ranked]


def render_portrait(image, fit_mode="contain", size=SIZE):
    """Fit the artwork without distortion, either by cropping or adding a backdrop."""
    if fit_mode not in ("contain", "fill"):
        raise ValueError(tr('Adattamento non valido.'))
    image = ImageOps.exif_transpose(image).convert("RGB")
    if image.size == size:
        return image.copy()
    if fit_mode == "fill":
        return ImageOps.fit(image, size, Image.Resampling.LANCZOS)
    # Blur a reduced backdrop for speed. The foreground is never stretched or cropped.
    small = ImageOps.fit(image, (max(1, size[0] // 4), max(1, size[1] // 4)), Image.Resampling.LANCZOS)
    small = small.filter(ImageFilter.GaussianBlur(radius=12))
    background = ImageEnhance.Brightness(small).enhance(0.55).resize(size, Image.Resampling.BICUBIC)
    foreground = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    offset = ((size[0] - foreground.width) // 2, (size[1] - foreground.height) // 2)
    background.paste(foreground, offset)
    return background


def create_steam_wallpaper(steam_path, appid, output_dir, cover_path=None,
                           fit_mode="contain", cancelled=None, size=SIZE):
    """Reuse a valid cached JPEG or atomically prepare a new one."""
    if not valid_game_id(appid):
        return None
    if cancelled and cancelled():
        return None
    size = normalize_artwork_size(size)
    if size is None:
        raise ValueError(tr('Risoluzione non valida.'))
    target = artwork_target(resolution_artwork_dir(output_dir, size), appid, fit_mode)
    if valid_wallpaper(target, size):
        if str(appid).isdecimal() or not cover_path or not Path(cover_path).is_file():
            return target
        if Path(cover_path).stat().st_mtime_ns <= target.stat().st_mtime_ns:
            return target
    for source in source_candidates(steam_path, appid, cover_path, size=size):
        if cancelled and cancelled():
            return None
        temporary = None
        try:
            with Image.open(source) as image:
                result = render_portrait(image, fit_mode, size)
            if cancelled and cancelled():
                return None
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as file:
                temporary = Path(file.name)
                result.save(file, format="JPEG", quality=94, subsampling=0)
            if cancelled and cancelled():
                return None
            temporary.replace(target)
            return target
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
    return None
