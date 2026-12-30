"""Public Epic storefront artwork lookup; no account or credentials."""
import json
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

QUERY = """query Artwork($keywords: String!) {
  Catalog {
    searchStore(keywords: $keywords, country: "US", locale: "en-US", count: 40) {
      elements { title namespace id keyImages { type url } }
    }
  }
}"""


def image_urls(payload, title, normalize):
    try:
        elements = payload["data"]["Catalog"]["searchStore"]["elements"]
        if not isinstance(elements, list):
            return []
        matches = [item for item in elements if isinstance(item, dict)
                   and normalize(item.get("title")) == normalize(title)]
        if len(matches) != 1:
            return []
        images = matches[0].get("keyImages") or []
        priority = ("OfferImageTall", "DieselStoreFrontTall", "Thumbnail",
                    "OfferImageWide", "DieselStoreFrontWide")
        result = []
        for kind in priority:
            for image in images:
                if not isinstance(image, dict) or image.get("type") != kind:
                    continue
                url = image.get("url")
                if not isinstance(url, str):
                    continue
                parsed = urlsplit(url)
                if parsed.scheme == "https" and parsed.netloc in {
                    "cdn1.epicgames.com", "cdn2.unrealengine.com",
                    "cdn2.epicgames.com", "cdn1.unrealengine.com"
                } and url not in result:
                    result.append(url)
        return result[:5]
    except (KeyError, TypeError, ValueError):
        return []


def epic_images(title, normalize, timeout):
    request = Request("https://store.epicgames.com/graphql?" + urlencode({
        "query": QUERY, "variables": json.dumps({"keywords": title}),
        "operationName": "Artwork"
    }), headers={"User-Agent": "GameWallpaper/2.0 artwork lookup",
                 "Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            return []
        return image_urls(json.loads(raw.decode("utf-8")), title, normalize)
    except (OSError, ValueError, UnicodeError):
        return []
