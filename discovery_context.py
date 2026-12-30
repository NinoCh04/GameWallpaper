"""Shared, injectable inputs and safety limits for local game-library discovery."""
import os
import string
from contextlib import contextmanager
from pathlib import Path


class DiscoveryContext:
    """Per-refresh discovery dependencies.

    The context centralizes machine-specific inputs without changing store IDs or
    discovery precedence. Providers are injectable so tests never inspect the host.
    """

    def __init__(
        self,
        environment=None,
        selected_roots=None,
        cancelled=None,
        max_manifest_bytes=2 * 1024 * 1024,
        max_scan_depth=1,
        volume_roots_provider=None,
        registry_reader=None,
        package_reader=None,
    ):
        self.environment = os.environ if environment is None else environment
        self.selected_roots = selected_roots or {}
        self.cancelled = cancelled
        self.max_manifest_bytes = max(1, int(max_manifest_bytes))
        self.max_scan_depth = max(0, int(max_scan_depth))
        self.volume_roots_provider = volume_roots_provider
        self.registry_reader = registry_reader
        self.package_reader = package_reader
        self._report = None

    @contextmanager
    def reporting(self, report):
        previous = self._report
        self._report = report
        try:
            yield
        finally:
            self._report = previous

    def skip(self, reason):
        if self._report is not None:
            self._report.skip(reason)

    def warn(self, reason):
        if self._report is not None:
            self._report.warn(reason)

    def duplicate(self):
        if self._report is not None:
            self._report.duplicates += 1

    def is_cancelled(self):
        cancelled = bool(self.cancelled and self.cancelled())
        if cancelled and self._report is not None:
            self._report.status = "cancelled"
        return cancelled

    def env_path(self, name, default=None):
        value = self.environment.get(name)
        if not isinstance(value, (str, os.PathLike)) or not str(value).strip():
            return Path(default) if default is not None else None
        path = Path(value).expanduser()
        return path if path.is_absolute() else (Path(default) if default is not None else None)

    def system_volume_root(self):
        """Use the declared system drive or Windows directory, never a fixed drive."""
        raw = self.environment.get("SystemDrive")
        if isinstance(raw, (str, os.PathLike)) and str(raw).strip():
            path = Path(raw)
            if path.drive and not path.root and str(path) == path.drive:
                path = Path(path.drive + os.sep)
            if path.is_absolute():
                return path
        windows = self.env_path("SystemRoot")
        return Path(windows.anchor) if windows is not None and windows.anchor else None

    def program_data_root(self):
        root = self.env_path("ProgramData")
        if root is not None:
            return root
        volume = self.system_volume_root()
        return volume / "ProgramData" if volume is not None else None

    def program_files_roots(self):
        roots = []
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            path = self.env_path(key)
            if path is not None and path not in roots:
                roots.append(path)
        # Standard folders are only fallbacks on an identified system volume.
        if not roots:
            volume = self.system_volume_root()
            if volume is not None:
                roots = [volume / "Program Files (x86)", volume / "Program Files"]
        return tuple(roots)

    def local_volume_roots(self):
        if self.volume_roots_provider is not None:
            try:
                return tuple(Path(path) for path in self.volume_roots_provider())
            except (OSError, TypeError, ValueError, RuntimeError):
                self.warn("volume_query_failed")
                return ()
        if os.name != "nt":
            return ()
        try:
            import ctypes
            kernel = ctypes.windll.kernel32
            mask = kernel.GetLogicalDrives()
            roots = []
            for index, letter in enumerate(string.ascii_uppercase):
                if mask & (1 << index):
                    root = letter + ":\\"
                    if kernel.GetDriveTypeW(ctypes.c_wchar_p(root)) in (2, 3):
                        roots.append(Path(root))
            return tuple(roots)
        except (AttributeError, OSError):
            self.warn("volume_query_failed")
            return ()

    def roots_for(self, store, defaults=(), selected=()):
        """Return deduplicated roots, retaining configured paths while offline."""
        roots = []
        seen = set()
        configured = self.selected_roots.get(store, ())
        if isinstance(configured, (str, os.PathLike)):
            configured = (configured,)
        if isinstance(defaults, (str, os.PathLike)):
            defaults = (defaults,)
        if isinstance(selected, (str, os.PathLike)):
            selected = (selected,)
        candidates = [*defaults, *configured, *selected]
        for raw in candidates:
            try:
                path = Path(raw).expanduser()
                if not path.is_absolute() or path == path.parent:
                    self.skip("invalid_location")
                    continue
                key = os.path.normcase(os.path.normpath(str(path)))
            except (TypeError, ValueError, OSError):
                continue
            if key not in seen:
                seen.add(key)
                roots.append(path)
        return tuple(roots)

    def read_registry(self, path, fields):
        if self.registry_reader is None:
            return None
        return self.registry_reader(path, tuple(fields))
