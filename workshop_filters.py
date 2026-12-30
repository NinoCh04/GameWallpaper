"""Conservative filters based on Workshop metadata, not on thumbnail size."""
from i18n import tr
from app_config import DEFAULT_ARTWORK_SIZE
import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Resolution:
    kind: str
    width: int = 0
    height: int = 0

    @property
    def label(self):
        if self.kind == "known":
            return tr('{v0} × {v1} (dichiarata)', v0=self.width, v1=self.height)
        if self.kind == "dynamic":
            return tr('Dinamica (dimensioni non verificate)')
        return tr('Sconosciuta (dimensioni non verificate)')


def resolution_of(item):
    sizes = set()
    dynamic = False
    for tag in item.tags:
        normalized = tag.strip().lower()
        match = re.fullmatch(r"(?:portrait\s+|landscape\s+)?([0-9]{2,5})\s*[x×]\s*([0-9]{2,5})", normalized)
        if match:
            width, height = map(int, match.groups())
            if width > 0 and height > 0:
                sizes.add((width, height))
        elif normalized == "dynamic resolution":
            dynamic = True
    if len(sizes) == 1 and not dynamic:
        return Resolution("known", *next(iter(sizes)))
    if dynamic and not sizes:
        return Resolution("dynamic")
    return Resolution("unknown")


def motion_of(item):
    tags = {tag.strip().casefold() for tag in item.tags}
    if "video" in tags and "static" not in tags and "static wallpaper" not in tags:
        return "animated"
    static = bool(tags & {"static", "static wallpaper", "still image"})
    animated = bool(tags & {"animated", "animation", "animated wallpaper"})
    if static and not animated and "video" not in tags:
        return "static"
    if animated and not static:
        return "animated"
    return "unknown"


@dataclass(frozen=True)
class WorkshopFilters:
    orientation: str = "portrait"
    min_short_side: int = 1080
    ratio_9_16: bool = True
    include_dynamic: bool = True
    include_unknown: bool = False
    motion: str = "all"
    target_size: tuple = DEFAULT_ARTWORK_SIZE

    def matches(self, item):
        tags = {tag.strip().casefold() for tag in item.tags}
        if self.motion in {"scene", "video"} and self.motion not in tags:
            return False
        if self.motion in {"static", "animated"} and motion_of(item) != self.motion:
            return False

        resolution = resolution_of(item)
        if resolution.kind == "dynamic":
            return self.include_dynamic
        if resolution.kind == "unknown":
            return self.include_unknown

        width, height = resolution.width, resolution.height
        if self.orientation == "portrait" and height <= width:
            return False
        if self.orientation == "landscape" and width <= height:
            return False
        if self.orientation == "square" and width != height:
            return False
        if min(width, height) < self.min_short_side:
            return False
        if self.ratio_9_16:
            tw, th = self.target_size
            if not math.isclose(width / height, tw / th, rel_tol=0.02):
                return False
            if max(width, height) < round(self.min_short_side * max(tw, th) / min(tw, th)):
                return False
        return True

    def filter(self, items):
        # Keep Steam order within each group, and prefer verified metadata
        # over dynamic/unknown candidates that require manual verification.
        priority = {"known": 0, "dynamic": 1, "unknown": 2}
        return sorted(
            (item for item in items if self.matches(item)),
            key=lambda item: priority[resolution_of(item).kind],
        )


# These levels describe declared metadata only, not verified rendering.
FIT_LABELS = (
    "Ideale: verticale 9:16 Full HD o superiore",
    "Verticale da adattare",
    "Risoluzione dinamica da verificare",
    "Risoluzione sconosciuta da verificare",
    "Orizzontale / quadrato ad alta risoluzione da adattare",
    "Risoluzione inferiore: qualità da verificare",
)


def fit_tier(item, target_size=DEFAULT_ARTWORK_SIZE):
    resolution = resolution_of(item)
    if resolution.kind == "dynamic":
        return 2
    if resolution.kind == "unknown":
        return 3
    if target_size != DEFAULT_ARTWORK_SIZE:
        w, h = resolution.width, resolution.height
        tw, th = target_size
        if math.isclose(w / h, tw / th, rel_tol=0.02) and w >= tw and h >= th:
            return 0
        if (w > h) == (tw > th) and (w < h) == (tw < th) and min(w, h) >= min(tw, th):
            return 1
        return 4 if min(w, h) >= min(tw, th) else 5
    if WorkshopFilters(include_dynamic=False, include_unknown=False).matches(item):
        return 0
    w, h = resolution.width, resolution.height
    if h > w and min(w, h) >= 1080:
        return 1
    # A centered 9:16 crop from a 1440p landscape source retains
    # 810 x 1440 pixels; it will still need modest upscaling.
    if w >= h and h >= 1440:
        return 4
    return 5


def fit_label(item, target_size=DEFAULT_ARTWORK_SIZE):
    labels = FIT_LABELS if target_size == DEFAULT_ARTWORK_SIZE else (
        'Compatibile con la risoluzione scelta', 'Stesso orientamento da adattare',
        FIT_LABELS[2], FIT_LABELS[3], 'Alta risoluzione da adattare', FIT_LABELS[5])
    return tr(labels[fit_tier(item, target_size)])


def progressive_filter(items, motion="all", target_size=DEFAULT_ARTWORK_SIZE):
    """Keep all resolution tiers, respecting the optional type filter."""
    type_filter = WorkshopFilters(
        orientation="all", min_short_side=0, ratio_9_16=False,
        include_dynamic=True, include_unknown=True, motion=motion,
    )
    return sorted(
        (item for item in items if type_filter.matches(item)),
        key=lambda item: fit_tier(item, target_size),
    )


def diverse_candidates(items):
    """Sample each tier before spending the budget on further items in it."""
    groups = [[] for _ in FIT_LABELS]
    for item in items:
        groups[fit_tier(item)].append(item)
    for index in range(max(map(len, groups), default=0)):
        for group in groups:
            if index < len(group):
                yield group[index]
