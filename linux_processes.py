"""Conservative native/Proton process evidence; no environment or launch arguments logged."""
import re
from pathlib import Path, PureWindowsPath

import psutil


def _absolute_pe(value):
    if not isinstance(value, str) or "\x00" in value:
        return None
    if value[:3].casefold() == "z:\\" or value[:3].casefold() == "z:/":
        value = "/" + value[3:].replace("\\", "/")
    path = Path(value)
    if path.is_absolute() and path.suffix.casefold() == ".exe":
        try:
            if path.is_file():
                return path.resolve()
        except (OSError, RuntimeError):
            pass
    return None


def _virtual_drive_suffix(value):
    """Components under an arbitrary Wine drive, not a guessed host path."""
    if not isinstance(value, str) or "\x00" in value or not re.match(r"^[A-Za-z]:[\\/]", value):
        return ()
    path = PureWindowsPath(value)
    components = path.parts[1:]
    if path.suffix.casefold() != ".exe" or not components or ".." in components:
        return ()
    return tuple(part.casefold() for part in components)


def process_executables(process, executable):
    """Use /proc/exe first. Wine can expose its loader instead of the game.

    Only for a Wine loader, recover an absolute PE path from argv[0] or an
    executable mapping agreeing with the virtual drive path or kernel process
    name. A game can rename its process after starting (e.g. Unity threads).
    Never infer
    that a game is running solely from SteamAppId (inherited by helpers).
    """
    path = Path(executable).resolve()
    name = process.info.get("name") or ""
    loader = bool(re.fullmatch(r"wine(?:64)?(?:-preloader)?(?:\.bin)?", path.name.casefold()))
    if not loader:
        return (path,)
    try:
        argv = process.cmdline()
        if argv and (candidate := _absolute_pe(argv[0])):
            return (candidate,)
        suffix = _virtual_drive_suffix(argv[0]) if argv else ()
        mappings = process.memory_maps(grouped=False)
        if suffix:
            # Proton may mount the host library as S: or another virtual
            # drive. Match the complete suffix of argv[0] against actual
            # mapped PE files; never assume that the virtual drive is Z:.
            # A multi-component exact suffix is strong evidence even if the
            # game renamed /proc/comm or Wine mapped the PE read-only.
            candidates = set()
            for mapping in mappings:
                candidate = _absolute_pe(mapping.path)
                if candidate is None:
                    continue
                parts = tuple(part.casefold() for part in Path(mapping.path).parts)
                if parts[-len(suffix):] == suffix and (len(suffix) > 1 or "x" in mapping.perms):
                    candidates.add(candidate)
            return tuple(candidates) if len(candidates) == 1 else ()
        # /proc/comm truncates at 15 bytes. Do not select arbitrary loaded
        # DLLs or another executable merely because it maps into this process.
        if not name or name.casefold() in {"wine", "wine64", "wine-preloader", "wine64-preload"}:
            return ()
        candidates = set()
        for mapping in mappings:
            if "x" not in mapping.perms:
                continue
            candidate = _absolute_pe(mapping.path)
            if candidate and (candidate.name.casefold() == name.casefold() or
                              (len(name.encode()) == 15 and candidate.name.casefold().startswith(name.casefold()))):
                candidates.add(candidate)
        return tuple(candidates) if len(candidates) == 1 else ()
    except (psutil.Error, OSError, ValueError, RuntimeError):
        return ()
