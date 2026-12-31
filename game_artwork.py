"""Cross-store game artwork lookup and validated local cache.

The reference image is kept separate from generated wallpapers. Steam remains
the first public catalog fallback; non-Steam IDs are never treated as Steam IDs.
"""
import json
import xml.etree.ElementTree as ET
import re
import tempfile
import unicodedata
from itertools import islice
from game_libraries import is_helper_executable
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

from epic_artwork import epic_images
from steam_artwork import MAX_BYTES, MAX_PIXELS, source_candidates, valid_cover


def _normal_title(value):
    value = unicodedata.normalize("NFKD", str(value or "").translate(str.maketrans("", "", "™®©"))).casefold()
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def catalog_title(value, store):
    title = _normal_title(value)
    if store == "ea":
        title = re.sub(r"^ea sports ", "", title)
    return title


def usable_local_icon(path):
    try:
        if Path(path).suffix.casefold() != ".ico" or Path(path).stat().st_size > MAX_BYTES:
            return False
        with Image.open(path) as image:
            if image.format != "ICO" or not 16 <= min(image.size) <= max(image.size) <= 256:
                return False
            return image.convert("RGBA").getchannel("A").getextrema()[1] > 0
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False


def usable_art(path):
    if not valid_cover(path):
        return False
    try:
        with Image.open(path) as image:
            sample = image.convert("RGBA").resize((32, 32))
            if sample.getchannel("A").getextrema()[1] == 0:
                return False
            extrema = sample.convert("RGB").getextrema()
            return not (max(high for low, high in extrema) -
                        min(low for low, high in extrema) <= 8)
    except (OSError, ValueError):
        return False


class GameArtworkManager:
    """Resolve cover/key art for any store-qualified GameWallpaper game ID.

    Cache compatibility: existing <game-id>.jpg files are reused unchanged.
    New reference files use the same path; generated wallpapers use a
    different directory managed by steam_artwork.py.
    """

    def __init__(self, steam_path, cache_dir, legacy_caches=(), timeout=6):
        self.steam_path = Path(steam_path) if steam_path is not None else None
        self.cache_dir = Path(cache_dir)
        self.legacy_caches = tuple(Path(path) for path in legacy_caches)
        self.timeout = max(1, min(int(timeout), 15))

    def reference_path(self, game):
        game_id = str(game.get("appid", ""))
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", game_id):
            return None
        return self.cache_dir / f"{game_id}.jpg"

    def _local_candidates(self, game, target):
        game_id = str(game.get("appid", ""))
        # Preserve old Steam cache locations and existing GameWallpaper cache.
        for folder in self.legacy_caches:
            candidate = folder / f"{game_id}.jpg"
            if usable_art(candidate):
                yield candidate
        for candidate in source_candidates(self.steam_path, game_id, min_dimension=64):
            if usable_art(candidate):
                yield candidate
        # Adapter-supplied local launcher cache paths are bounded, never URLs.
        for candidate in game.get("local_artwork", ()):
            if usable_art(candidate):
                yield candidate
        # Some launchers expose artwork in their own install directory.
        # Only inspect bounded, conventional filenames in the game's root.
        root = game.get("path")
        if root:
            root = Path(root)
            for name in ("cover.jpg", "cover.png", "header.jpg", "header.png",
                         "icon.jpg", "icon.png"):
                candidate = root / name
                if usable_art(candidate):
                    yield candidate

    def _steam_app_id(self, title, store=None):
        query = urlencode({"term": title.translate(str.maketrans("", "", "™®©")), "l": "english", "cc": "US"})
        request = Request(
            "https://store.steampowered.com/api/storesearch/?" + query,
            headers={"User-Agent": "GameWallpaper/2.0 artwork lookup"},
        )
        with urlopen(request, timeout=self.timeout) as response:
            payload = response.read(512 * 1024 + 1)
        if len(payload) > 512 * 1024:
            return None
        data = json.loads(payload.decode("utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else []
        wanted = catalog_title(title, store)
        exact = [item for item in items if isinstance(item, dict)
                 and catalog_title(item.get("name"), store) == wanted
                 and str(item.get("id", "")).isdigit()]
        return str(exact[0]["id"]) if len(exact) == 1 else None

    def _download(self, url, target):
        request = Request(url, headers={"User-Agent": "GameWallpaper/2.0 artwork lookup"})
        temporary = None
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = response.read(MAX_BYTES + 1)
            if not data or len(data) > MAX_BYTES:
                return False
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp",
                                             delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
            if not usable_art(temporary):
                return False
            temporary.replace(target)
            return True
        except (OSError, ValueError, UnicodeError):
            return False
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _steam_urls(self, app_id):
        return (
            f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{app_id}/library_600x900.jpg",
            f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/library_600x900.jpg",
            f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg",
            f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg",
        )

    def _catalog_images(self, steam_id, title, store):
        from urllib.parse import urlsplit
        request = Request("https://store.steampowered.com/api/appdetails?" +
                          urlencode({"appids": steam_id, "l": "english"}),
                          headers={"User-Agent": "GameWallpaper/2.0 artwork lookup"})
        with urlopen(request, timeout=self.timeout) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            return
        payload = json.loads(raw.decode("utf-8"))
        entry = payload.get(steam_id, {}) if isinstance(payload, dict) else {}
        data = entry.get("data", {}) if isinstance(entry, dict) and entry.get("success") else {}
        if not isinstance(data, dict) or catalog_title(data.get("name"), store) != catalog_title(title, store):
            return
        for field in ("header_image", "capsule_image"):
            url = data.get(field, "")
            if not isinstance(url, str):
                continue
            parsed = urlsplit(url)
            if (parsed.scheme == "https" and parsed.netloc in
                    {"shared.fastly.steamstatic.com", "cdn.cloudflare.steamstatic.com",
                     "cdn.akamai.steamstatic.com", "shared.akamai.steamstatic.com"}
                    and f"/apps/{steam_id}/" in parsed.path):
                yield url

    def resolve_reference(self, game, cancelled=None):
        """Return a validated reference image path, or None if no safe match."""
        if cancelled and cancelled():
            return None
        target = self.reference_path(game)
        if target is None:
            return None
        if usable_art(target):
            return target
        target.unlink(missing_ok=True)

        for source in self._local_candidates(game, target):
            if cancelled and cancelled():
                return None
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with Image.open(source) as image:
                    ImageOps.exif_transpose(image).convert("RGB").save(
                        target.with_suffix(".tmp"), format="JPEG", quality=94
                    )
                temporary = target.with_suffix(".tmp")
                if usable_art(temporary):
                    temporary.replace(target)
                    return target
                temporary.unlink(missing_ok=True)
            except (OSError, ValueError):
                continue

        # A non-Steam internal ID is never passed to Steam's CDN. Search by
        # exact title instead, and refuse ambiguous/fuzzy catalog matches.
        title = str(game.get("name", "")).strip()
        if not title or (cancelled and cancelled()):
            return None
        if game.get("store") == "epic":
            for url in epic_images(title, _normal_title, self.timeout):
                if cancelled and cancelled():
                    return None
                if self._download(url, target):
                    return target
        try:
            app_id = str(game.get("appid", ""))
            steam_id = app_id if app_id.isdigit() else (
                self._steam_app_id(title, game.get("store")) if game.get("store") in ("ea", "epic")
                else self._steam_app_id(title))
            if not steam_id and game.get("store") == "ea" and re.fullmatch(r"fc [0-9]{2}", _normal_title(title)):
                steam_id = self._steam_app_id("EA SPORTS " + title, "ea")
            # EA uninstall titles can omit an edition suffix present in the
            # dedicated installation folder. Only use an exact catalog match
            # for a locally corroborated title, never a fuzzy search result.
            if not steam_id and game.get("source") == "wine_ea_installer" and game.get("path"):
                folder_title = Path(game["path"]).name
                base = catalog_title(title, "ea")
                candidate = catalog_title(folder_title, "ea")
                if base and candidate in {base + " deluxe", base + " edition", base + " standard edition"}:
                    steam_id = self._steam_app_id(folder_title, "ea")
                    if steam_id:
                        title = folder_title
            if steam_id:
                for url in self._steam_urls(steam_id):
                    if cancelled and cancelled():
                        return None
                    if self._download(url, target):
                        return target
                if game.get("store") in ("ea", "epic", "ubisoft", "bnet"):
                    for url in self._catalog_images(steam_id, title, game.get("store")):
                        if cancelled and cancelled():
                            return None
                        if self._download(url, target):
                            return target
        except (OSError, ValueError, UnicodeError, json.JSONDecodeError):
            pass
        return None

    def executable_candidate(self, game):
        """Use declared executables, or a single unambiguous root executable."""
        try:
            root = Path(game["path"]).resolve()
            declared = list(game.get("executables") or ())
            if game.get("executable"):
                declared.insert(0, game["executable"])
            candidates = declared or list(islice(root.iterdir(), 257))
            if not declared and len(candidates) > 256:
                return None
            valid = []
            for entry in candidates:
                path = Path(entry).resolve()
                if (path.is_relative_to(root) and path.suffix.casefold() == ".exe"
                        and not is_helper_executable(path.name) and path.is_file()
                        and path not in valid):
                    valid.append(path)
            return valid[0] if len(valid) == 1 else None
        except (KeyError, OSError, ValueError, TypeError, RuntimeError):
            return None

    def local_icon_candidates(self, game):
        """Read only game-owned, bounded local artwork; never guess across titles."""
        if not game.get("path"):
            return
        try:
            root = Path(game["path"]).resolve()
            for candidate in game.get("local_icons", ()):
                if usable_local_icon(candidate):
                    yield candidate
            for candidate in game.get("local_artwork", ()):
                if usable_art(candidate):
                    yield candidate
            names = ["icon.png", "icon.jpg", "logo.png", "cover.png", "cover.jpg"]
            if game.get("store") == "xbox":
                manifest = root / "MicrosoftGame.config"
                if manifest.resolve().parent == root and manifest.is_file():
                    with manifest.open("rb") as stream:
                        data = stream.read(1024 * 1024 + 1)
                    if len(data) <= 1024 * 1024:
                        try:
                            visuals = ET.fromstring(data).find("ShellVisuals")
                            if visuals is not None:
                                names = [visuals.get(key, "") for key in
                                         ("Square150x150Logo", "Square44x44Logo",
                                          "StoreLogo", "Square480x480Logo")] + names
                        except ET.ParseError:
                            pass
            if game.get("store") == "ea":
                names += ["__Installer/Touchup.png", "__Installer/Touchup.jpg",
                          "__Installer/icon.png", "__Installer/icon.jpg"]
            for name in names:
                if not name or ":" in name:
                    continue
                candidate = (root / name.replace(chr(92), "/")).resolve()
                if candidate.is_relative_to(root) and usable_art(candidate):
                    yield candidate
        except (OSError, ValueError, RuntimeError):
            return

    def icon_path(self, game):
        """Create a small square UI icon from the reference cover, if available."""
        reference = self.reference_path(game)
        if reference is None:
            return None
        icon = reference.with_name(reference.stem + "-icon.png")
        try:
            if usable_art(icon) and (not reference.is_file() or icon.stat().st_mtime_ns >= reference.stat().st_mtime_ns):
                with Image.open(icon) as cached:
                    if cached.size == (256, 256) and cached.format == "PNG":
                        cached.load()
                        return icon
            local_icon = next((p for p in game.get("local_icons", ()) if usable_local_icon(p)), None)
            source_path = local_icon or (reference if usable_art(reference) else next(self.local_icon_candidates(game), None))
            if source_path is None:
                return None
            icon.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(source_path) as source:
                image = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGBA"),
                                     (256, 256), Image.Resampling.LANCZOS)
                temporary = icon.with_suffix(".tmp")
                image.save(temporary, format="PNG")
                temporary.replace(icon)
            return icon
        except (OSError, ValueError):
            return None
