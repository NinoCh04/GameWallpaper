"""Developer-approved external sponsorship destinations."""
import re

# Set the real profile URLs only after the owner has activated the accounts.
SUPPORT_URLS = {"github": None, "ko_fi": "https://ko-fi.com/anch04"}
_PROVIDERS = (
    ("github", r"https://github\.com/sponsors/[A-Za-z0-9-]+/?"),
    ("ko_fi", r"https://ko-fi\.com/[A-Za-z0-9_-]+/?"),
)


def active_support_links(urls=None):
    """Return only configured HTTPS profile links for supported providers."""
    urls = SUPPORT_URLS if urls is None else urls
    return tuple(
        (provider, url)
        for provider, pattern in _PROVIDERS
        if isinstance(url := urls.get(provider), str)
        and re.fullmatch(pattern, url)
    )
