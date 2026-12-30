"""Shared Steam API credential; persistent storage uses Windows Credential Manager."""
from i18n import tr
import os


SERVICE = "GameWallpaper.SteamWebAPI"
ACCOUNT = "steam-api-key"


class CredentialError(RuntimeError):
    pass


def windows_backend():
    # Select this backend explicitly: never fall back to plaintext keyring plugins.
    from keyring.backends.Windows import WinVaultKeyring
    backend = WinVaultKeyring()
    backend.persist = "local machine"
    return backend


class SteamCredentialStore:
    def __init__(self, backend_factory=windows_backend):
        self._factory = backend_factory
        self._key = None
        self._persistent = False
        self._loaded = False

    @property
    def persistent(self):
        return self._persistent

    def load(self):
        if self._loaded:
            return self._key or ""
        self._key = os.environ.get("STEAM_WEB_API_KEY", "").strip()
        try:
            stored = self._factory().get_password(SERVICE, ACCOUNT)
        except Exception:
            self._loaded = True
            return self._key
        if stored:
            self._key = stored
            self._persistent = True
        self._loaded = True
        return self._key or ""

    def remember(self, key, persistent=True):
        key = key.strip()
        if not key:
            raise CredentialError(tr('La chiave è vuota.'))
        if self._loaded and self._persistent and persistent and self._key == key:
            return
        self._key = key
        self._loaded = True
        self._persistent = False
        try:
            backend = self._factory()
            if persistent:
                backend.set_password(SERVICE, ACCOUNT, key)
                self._persistent = True
            elif backend.get_password(SERVICE, ACCOUNT) is not None:
                backend.delete_password(SERVICE, ACCOUNT)
        except Exception:
            raise CredentialError(
                tr('Chiave disponibile per questa sessione, ma impossibile aggiornare il Gestore credenziali.')
            ) from None

    def forget(self):
        self._key = ""
        self._loaded = True
        self._persistent = False
        try:
            backend = self._factory()
            if backend.get_password(SERVICE, ACCOUNT) is not None:
                backend.delete_password(SERVICE, ACCOUNT)
        except Exception:
            raise CredentialError(tr('Impossibile rimuovere la chiave dal Gestore credenziali.')) from None


steam_credentials = SteamCredentialStore()
