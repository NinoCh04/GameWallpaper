"""UTF-8 message catalogs with English fallback and regional locale matching.

Italian source strings are stable message IDs for compatibility with the existing
application. Catalogs live alongside this module (also in frozen builds).
"""
import json
import re
from pathlib import Path
from string import Formatter

CATALOG_DIR = Path(__file__).resolve().parent / "locales"
SYSTEM = "system"
FALLBACK = "en"


def canonical_tag(value):
    """Normalize common BCP-47 tags and OS locale spellings."""
    if not isinstance(value, str):
        return ""
    tag = value.strip().split(".", 1)[0].split("@", 1)[0].replace("_", "-")
    if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", tag):
        return ""
    parts = tag.split("-")
    return "-".join([parts[0].lower()] + [
        p.title() if len(p) == 4 and p.isalpha() else
        p.upper() if len(p) == 2 and p.isalpha() else p.lower()
        for p in parts[1:]
    ])


def _fields(text):
    return sorted((field, spec, conversion or "") for _, field, spec, conversion
                  in Formatter().parse(text) if field is not None)


def valid_translation(source, translated):
    if not isinstance(translated, str) or not translated.strip():
        return False
    try:
        # Exact placeholder names/specs/conversions, including repeated fields.
        return (_fields(source) == _fields(translated)
                and source.count("%s") == translated.count("%s"))
    except ValueError:
        return False


def load_catalogs(directory):
    catalogs = {}
    for path in sorted(Path(directory).glob("*.json")):
        code = canonical_tag(path.stem)
        if not code:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            name, messages = data["name"], data["messages"]
            if not isinstance(name, str) or not name.strip() or not isinstance(messages, dict):
                continue
        except (OSError, ValueError, KeyError, TypeError):
            continue
        catalogs[code] = (name, {key: value for key, value in messages.items()
                                if valid_translation(key, value)})
    return catalogs


CATALOGS = load_catalogs(CATALOG_DIR)
ENGLISH = CATALOGS.get(FALLBACK, ("English", {}))[1]
LANGUAGES = tuple(CATALOGS)
_language = FALLBACK


def _match(value):
    tag = canonical_tag(value)
    while tag:
        if tag in CATALOGS:
            return tag
        # The catalog has a script tag rather than a country tag.
        if tag in ("zh-CN", "zh-SG", "zh-MY") and "zh-Hans" in CATALOGS:
            return "zh-Hans"
        if tag == "pt" and "pt-BR" in CATALOGS:
            return "pt-BR"
        tag = tag.rpartition("-")[0]
    return None


def normalize_language(value):
    """Keep automatic selection, canonicalize supported explicit preferences."""
    if isinstance(value, str) and value.lower() == SYSTEM:
        return SYSTEM
    return _match(value) or FALLBACK


def resolve_language(value, system_languages=()):
    if normalize_language(value) == SYSTEM:
        for tag in system_languages:
            if matched := _match(tag):
                return matched
        return FALLBACK
    return normalize_language(value)


def set_language(value, system_languages=()):
    global _language
    _language = resolve_language(value, system_languages)
    return _language


def get_language():
    return _language


def language_options():
    """Native labels and measured completeness, not a hard-coded locale list."""
    return [(code, name, bool(ENGLISH) and set(ENGLISH) <= set(messages))
            for code, (name, messages) in CATALOGS.items()]


def template_for(message, language=None):
    language = language or _language
    return CATALOGS.get(language, ("", {}))[1].get(message, ENGLISH.get(message, message))


def render(value):
    if isinstance(value, LocalizedText):
        return value.render()
    if isinstance(value, Exception) and len(value.args) == 1 and isinstance(value.args[0], LocalizedText):
        return value.args[0].render()
    return value


class LocalizedText(str):
    """A normal string snapshot carrying its renderer for live UI updates.

    No widget or locale lifecycle is kept here. Concatenations and nested
    translated values retain their source, not a reverse lookup of displayed text.
    """
    def __new__(cls, renderer):
        instance = super().__new__(cls, renderer())
        instance._renderer = renderer
        return instance

    def render(self):
        return self._renderer()

    def __add__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return LocalizedText(lambda: self.render() + render(other))

    def __radd__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return LocalizedText(lambda: render(other) + self.render())

    def __mod__(self, other):
        return LocalizedText(lambda: self.render() % other)


def tr(message, **values):
    # A live translation can outlive the failing operation. Retaining an
    # exception would also keep its traceback, frame and resources alive
    # (for example QImageReader holding a cover file open on Windows).
    # Detach the message now, while preserving nested localized text.
    values = {key: error_text(value) if isinstance(value, Exception) else value
              for key, value in values.items()}

    def translate():
        template = template_for(message)
        return template.format(**{k: render(v) for k, v in values.items()}) if values else template
    return LocalizedText(translate)


def error_text(error):
    """Preserve translated application errors; external errors stay verbatim."""
    if isinstance(error, LocalizedText):
        return error
    if isinstance(error, Exception) and len(error.args) == 1 and isinstance(error.args[0], LocalizedText):
        return error.args[0]
    return str(error)
