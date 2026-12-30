"""Small CPU-only wallpaper retouches, without changing the source file."""
from i18n import tr
import math
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

STATIC_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAX_SELECTION_FRACTION = .08
MAX_IMAGE_PIXELS = 25_000_000


def can_repair(path):
    path = Path(path)
    return path.suffix.lower() in STATIC_SUFFIXES and path.is_file()


def load_wallpaper(path):
    if not can_repair(path):
        raise ValueError(tr('Seleziona uno sfondo statico JPG, PNG, WebP o BMP.'))
    with Image.open(path) as source:
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError(tr('Gli sfondi animati non sono modificabili.'))
        if source.width * source.height > MAX_IMAGE_PIXELS:
            raise ValueError(tr("Immagine troppo grande per l'editor."))
        return ImageOps.exif_transpose(source).convert("RGB")


def selection_box(points, size):
    """Normalize a drag in native image coordinates; reject oversized repairs."""
    ax, ay, bx, by = points
    if not all(math.isfinite(v) for v in points):
        raise ValueError(tr('Selezione non valida.'))
    w, h = size
    x0 = max(0, min(w, math.floor(min(ax, bx))))
    y0 = max(0, min(h, math.floor(min(ay, by))))
    x1 = max(0, min(w, math.ceil(max(ax, bx))))
    y1 = max(0, min(h, math.ceil(max(ay, by))))
    if x1 - x0 < 2 or y1 - y0 < 2:
        raise ValueError(tr('Seleziona una piccola area di almeno 2 × 2 pixel.'))
    if (x1 - x0) * (y1 - y0) > w * h * MAX_SELECTION_FRACTION:
        raise ValueError(tr('Selezione troppo grande: ritocca una zona alla volta (massimo 8%).'))
    return x0, y0, x1, y1


def _diffuse(region, mask):
    """Pillow fallback: multiscale diffusion of neighboring colors."""
    mean = tuple(round(v) for v in ImageStat.Stat(region, ImageOps.invert(mask)).mean)
    estimate = Image.new("RGB", (1, 1), mean)
    for divisor in (8, 4, 2, 1):
        size = tuple(max(1, math.ceil(v / divisor)) for v in region.size)
        source = region.resize(size, Image.Resampling.BILINEAR)
        holes = mask.resize(size, Image.Resampling.BOX).point(lambda v: 255 if v else 0)
        estimate = Image.composite(estimate.resize(size, Image.Resampling.BILINEAR), source, holes)
        for _ in range(24 if divisor == 8 else 8):
            estimate = Image.composite(estimate.filter(ImageFilter.GaussianBlur(2.5)), source, holes)
    return estimate


def _matching_texture_patch(image, box):
    """Bounded coarse-to-fine patch search inspired by PatchMatch.

    Compare the known collar around the hole with candidate collars. Copy
    actual source pixels, never sample the selected artifact, and apply only
    a bounded additive color adjustment (no blur or mixing with the artifact).
    """
    import numpy as np

    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if max(w, h) > 512 or w * h > 90_000:
        raise ValueError(tr('Per ricostruire la texture seleziona una zona più piccola (massimo 512 px per lato).'))
    radius = max(96, min(384, max(w, h) * 3))
    left, top = max(0, x0 - radius), max(0, y0 - radius)
    right, bottom = min(image.width, x1 + radius), min(image.height, y1 + radius)
    pixels = np.asarray(image.crop((left, top, right, bottom)), dtype=np.float32)
    height, width = pixels.shape[:2]
    tx, ty = x0 - left, y0 - top
    collar = max(3, min(12, min(w, h) // 3))
    yy, xx = np.mgrid[max(-collar, -ty):min(h+collar, height-ty),
                      max(-collar, -tx):min(w+collar, width-tx)]
    known = (xx < 0) | (xx >= w) | (yy < 0) | (yy >= h)
    dx, dy = xx[known], yy[known]
    if len(dx) < 8:
        raise ValueError(tr('Contesto insufficiente: seleziona una zona più piccola.'))
    # Sample the collar uniformly, including the sides, to keep cost bounded.
    if len(dx) > 512:
        indices = np.linspace(0, len(dx)-1, 512, dtype=int)
        dx, dy = dx[indices], dy[indices]
    reference = pixels[ty + dy, tx + dx]
    min_x, max_x = max(0, -int(dx.min())), min(width-w, width-1-int(dx.max()))
    min_y, max_y = max(0, -int(dy.min())), min(height-h, height-1-int(dy.max()))
    if max_x < min_x or max_y < min_y:
        raise ValueError(tr('Nessuna patch sorgente disponibile nelle vicinanze.'))

    def valid(candidates):
        if not len(candidates):
            return candidates.reshape(0, 2)
        x, y = candidates[:, 0], candidates[:, 1]
        in_bounds = (x >= min_x) & (y >= min_y) & (x <= max_x) & (y <= max_y)
        # Exclude the hole plus a collar: neither a source patch nor its
        # comparison pixels can reintroduce the selected unwanted mark.
        separate = ((x+w+collar <= tx) | (x-collar >= tx+w) |
                    (y+h+collar <= ty) | (y-collar >= ty+h))
        return candidates[in_bounds & separate]

    def score(candidates):
        scores = []
        shifts = []
        for start in range(0, len(candidates), 96):
            chunk = candidates[start:start+96]
            sample = pixels[chunk[:, 1, None]+dy, chunk[:, 0, None]+dx]
            delta = reference[None, :, :] - sample
            shift = np.clip(delta.mean(axis=1), -32, 32)
            difference = np.abs(delta - shift[:, None, :]).mean(axis=(1, 2))
            # Prefer nearby patches and small color changes on a comparable
            # texture; do not let the distance overwhelm visual agreement.
            distance = np.hypot(chunk[:, 0]-tx, chunk[:, 1]-ty)
            scores.extend(difference + .15*np.abs(shift).mean(axis=1) + 1.5*distance/radius)
            shifts.extend(shift)
        return np.asarray(scores), np.asarray(shifts)

    # Explore the entire neighborhood coarsely, then search pixel positions
    # near the best proposals. This deterministic bounded variant suits the
    # tiny rectangular edits here rather than a full-image PatchMatch field.
    stride = max(2, math.ceil(math.sqrt((max_x-min_x+1)*(max_y-min_y+1)/4500)))
    xs = np.unique(np.r_[np.arange(min_x, max_x+1, stride), max_x])
    ys = np.unique(np.r_[np.arange(min_y, max_y+1, stride), max_y])
    grid_x, grid_y = np.meshgrid(xs, ys)
    candidates = valid(np.column_stack((grid_x.ravel(), grid_y.ravel())))
    if not len(candidates):
        raise ValueError(tr('Nessuna patch sorgente disponibile: riduci la selezione o usa Correzione rapida.'))
    coarse_scores, _ = score(candidates)
    best = candidates[np.argsort(coarse_scores, kind="stable")[:8]]
    refinement = max(8, stride * 2)
    offsets_x, offsets_y = np.meshgrid(np.arange(-refinement, refinement+1),
                                       np.arange(-refinement, refinement+1))
    offsets = np.column_stack((offsets_x.ravel(), offsets_y.ravel()))
    fine = valid(np.unique((best[:, None, :] + offsets[None, :, :]).reshape(-1, 2), axis=0))
    fine_scores, shifts = score(fine)
    index = int(np.argmin(fine_scores))
    if fine_scores[index] > 42:
        raise ValueError(tr('Nessuna texture abbastanza simile: riduci la selezione o usa Correzione rapida.'))
    sx, sy = fine[index]
    # The source texture retains its high-frequency detail exactly apart
    # from clipping at the RGB limits. No corrupted original pixels are mixed.
    patch = np.clip(np.rint(pixels[sy:sy+h, sx:sx+w] + shifts[index]), 0, 255).astype(np.uint8)
    return Image.fromarray(patch)


def repair_rectangle(image, points, method="quick"):
    """Return a new RGB image and the algorithm used; outside the box is exact."""
    if image.mode != "RGB":
        raise ValueError(tr("L'editor richiede un'immagine RGB."))
    x0, y0, x1, y1 = selection_box(points, image.size)
    if method == "texture":
        patch = _matching_texture_patch(image, (x0, y0, x1, y1))
        result = image.copy()
        result.paste(patch, (x0, y0))
        return result, "Ricostruzione texture"
    if method != "quick":
        raise ValueError(tr('Metodo di ritocco non valido.'))
    # A local crop keeps computation inexpensive even at 4K. Supply surrounding
    # context wherever available, including selections that touch the screen edge.
    pad = max(24, min(160, max(x1 - x0, y1 - y0)))
    left, top = max(0, x0 - pad), max(0, y0 - pad)
    right, bottom = min(image.width, x1 + pad), min(image.height, y1 + pad)
    region = image.crop((left, top, right, bottom))
    local_box = (x0 - left, y0 - top, x1 - left, y1 - top)
    mask = Image.new("L", region.size)
    mask.paste(255, local_box)
    try:
        import cv2
        import numpy as np
        repaired = Image.fromarray(cv2.inpaint(np.asarray(region), np.asarray(mask),
                                              3, cv2.INPAINT_TELEA))
        method = "OpenCV"
    except (ImportError, OSError):
        repaired = _diffuse(region, mask)
        method = "Pillow"
    result = image.copy()
    result.paste(repaired.crop(local_box), (x0, y0))
    return result, method


def save_repaired_wallpaper(image, target):
    """Write an independent lossless image; never overwrite any existing file."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with target.open("xb") as file:
            created = True
            image.save(file, format="PNG")
    except Exception:
        if created:
            target.unlink(missing_ok=True)
        raise
    return target
