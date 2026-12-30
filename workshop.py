"""Read-only search for Wallpaper Engine Workshop items."""
from i18n import tr
import json
from io import BytesIO
import re
import socket
import ssl
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from PIL import Image, ImageOps


APP_ID = 431960
QUERY_URL = "https://api.steampowered.com/IPublishedFileService/QueryFiles/v1/"
MAX_PREVIEW_BYTES = 8 * 1024 * 1024
MAX_PREVIEW_PIXELS = 16_000_000


class WorkshopError(RuntimeError):
    pass


@dataclass(frozen=True)
class WorkshopItem:
    id: str
    title: str
    description: str
    preview_url: str
    tags: tuple
    subscriptions: int

    @property
    def url(self):
        return f"https://steamcommunity.com/sharedfiles/filedetails/?id={self.id}"


def browse_url(query):
    return "https://steamcommunity.com/workshop/browse/?" + urlencode({
        "appid": APP_ID, "searchtext": query, "browsesort": "textsearch",
        "section": "readytouseitems",
    })


class NoRedirect(HTTPRedirectHandler):
    """Do not forward requests containing the Steam API key to redirects."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def urlopen(url, timeout):
    return build_opener(NoRedirect()).open(url, timeout=timeout)


def safe_preview(url):
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url) or chr(92) in url:
        return ""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or parsed.username is not None
                or parsed.password is not None or parsed.port not in (None, 443)):
            return ""
    except ValueError:
        return ""
    if host == "steamuserimages-a.akamaihd.net" or any(
        host == domain or host.endswith("." + domain)
        for domain in ("steamusercontent.com", "steamstatic.com")
    ):
        return url
    return ""


def preview_thumbnail(data):
    """Decode bounded raster images before handing a small PNG to Qt."""
    if not data or len(data) > MAX_PREVIEW_BYTES:
        return None
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP", "GIF"]) as source:
            if source.width * source.height > MAX_PREVIEW_PIXELS:
                return None
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((400, 200), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def parse_items(payload):
    response = payload.get("response")
    if not isinstance(response, dict) or "total" not in response:
        raise WorkshopError(tr('Risposta Steam non riconosciuta.'))
    results = []
    seen = set()
    for entry in response.get("publishedfiledetails") or []:
        item_id = str(entry.get("publishedfileid", ""))
        if (
            not re.fullmatch(r"[0-9]{1,20}", item_id)
            or item_id in seen
            or entry.get("banned")
            or entry.get("result", 1) != 1
            or str(entry.get("consumer_appid", APP_ID)) != str(APP_ID)
        ):
            continue
        seen.add(item_id)
        tags = tuple(
            tag["tag"] for tag in entry.get("tags", [])
            if isinstance(tag, dict) and isinstance(tag.get("tag"), str)
        )
        results.append(WorkshopItem(
            id=item_id,
            title=str(entry.get("title") or tr('Senza titolo')),
            description=str(entry.get("file_description") or entry.get("short_description") or ""),
            preview_url=safe_preview(entry.get("preview_url", "")),
            tags=tags,
            subscriptions=int(entry.get("subscriptions") or 0),
        ))
    return results


def search_workshop(query, api_key, limit=20, progress=None):
    query = query.strip()
    if not query:
        raise WorkshopError(tr('Inserisci il nome del gioco.'))
    if not api_key or not api_key.strip():
        raise WorkshopError(tr('Serve una chiave Steam Web API per la ricerca integrata.'))
    limit = max(1, min(int(limit), 100))
    page_size = min(limit, 50)
    params = {
        "query_type": 12,
        "page": 1,
        "numperpage": page_size,
        "appid": APP_ID,
        "creator_appid": APP_ID,
        "search_text": query,
        "filetype": 0,
        "return_tags": True,
        "return_previews": True,
        "return_vote_data": True,
        "requiredtags": ["Everyone"],
        "match_all_tags": True,
    }
    results = []
    seen = set()
    try:
        pages = (limit + page_size - 1) // page_size
        for page in range(1, pages + 1):
            if progress is not None:
                progress(tr('Ricerca su Steam: pagina {v0}/{v1}...', v0=page, v1=pages))
            params["page"] = page
            url = QUERY_URL + "?" + urlencode({
                "key": api_key.strip(),
                "input_json": json.dumps(params),
            })
            with urlopen(url, timeout=12) as response:
                data = response.read(4 * 1024 * 1024 + 1)
            if len(data) > 4 * 1024 * 1024:
                raise WorkshopError(tr('Risposta Steam troppo grande.'))
            payload = json.loads(data)
            items = parse_items(payload)
            for item in items:
                if item.id not in seen:
                    seen.add(item.id)
                    results.append(item)
            raw = payload["response"].get("publishedfiledetails") or []
            if len(raw) < page_size or len(results) >= limit:
                break
        return results[:limit]
    except HTTPError as error:
        # Non includere URL o corpo della risposta: potrebbero contenere la chiave.
        if error.code in (401, 403):
            message = tr("Steam ha rifiutato l'accesso (HTTP %s). Controlla la chiave API.") % error.code
        elif error.code == 429:
            message = tr('Steam ha limitato le richieste (HTTP 429). Attendi e riprova.')
        else:
            message = tr('Errore Steam HTTP {v0}. Riprova più tardi.', v0=error.code)
        raise WorkshopError(message) from None
    except (URLError, TimeoutError, OSError) as error:
        reason = error.reason if isinstance(error, URLError) else error
        if isinstance(reason, TimeoutError):
            message = tr('Steam non ha risposto entro il tempo previsto. Riprova.')
        elif isinstance(reason, socket.gaierror):
            message = tr("Impossibile risolvere l'indirizzo di Steam (DNS).")
        elif isinstance(reason, ssl.SSLError):
            message = tr('Connessione sicura a Steam non riuscita (TLS).')
        else:
            message = tr('Impossibile raggiungere Steam. Controlla la connessione e riprova.')
        raise WorkshopError(message) from None
    except (ValueError, TypeError, AttributeError, KeyError):
        raise WorkshopError(tr('Risposta Steam non valida.')) from None


def library_paths(steam_path):
    if steam_path is None:
        return []
    steam_path = Path(steam_path)
    libraries = [steam_path]
    manifest = steam_path / "steamapps" / "libraryfolders.vdf"
    if manifest.is_file():
        for path in re.findall(r'"path"\s+"([^"]+)"', manifest.read_text(encoding="utf-8-sig")):
            library = Path(path.replace("\\\\", "\\"))
            if library not in libraries:
                libraries.append(library)
    return libraries


def find_installed_wallpaper(steam_path, item_id):
    """Only return existing local project files; never download or execute them."""
    if not re.fullmatch(r"[0-9]{1,20}", str(item_id)):
        return None
    for library in library_paths(steam_path):
        root = (library / "steamapps" / "workshop" / "content" / str(APP_ID) / str(item_id)).resolve()
        project = root / "project.json"
        if not project.is_file():
            continue
        try:
            metadata = json.loads(project.read_text(encoding="utf-8-sig"))
            entry = (root / metadata["file"]).resolve()
            if not entry.is_relative_to(root) or not entry.is_file():
                continue
            kind = str(metadata.get("type", "")).lower()
            if kind == "scene":
                return project
            if kind == "video" and entry.suffix.lower() in {".mp4", ".webm", ".avi", ".mkv", ".wmv"}:
                return entry
            # Web/application wallpapers are not automatically associated in this version.
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return None
