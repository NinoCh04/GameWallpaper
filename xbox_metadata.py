"""Read-only Xbox installation hints. Never enumerate WindowsApps directories."""
import json
import os
import subprocess
from pathlib import Path, PureWindowsPath

MAX_GAMING_ROOT_BYTES = 16 * 1024
MAX_PACKAGE_RECORDS = 4096
MAX_PACKAGE_OUTPUT = 2 * 1024 * 1024
PACKAGE_QUERY_TIMEOUT = 5


def gaming_root_paths(volume, context=None):
    """Recognize the observed RGBX/count/UTF-16LE .GamingRoot format.

    This is an undocumented Gaming Services format, not a stable Windows API.
    An unknown or damaged marker is ignored; the caller retains its fallbacks.
    """
    def warn(reason):
        if context is not None:
            context.warn(reason)
    try:
        volume = Path(volume).resolve(strict=True)
        marker = volume / ".GamingRoot"
        if marker.is_symlink() or marker.resolve(strict=True).parent != volume or not marker.is_file():
            warn("invalid_gaming_root")
            return ()
        with marker.open("rb") as stream:
            raw = stream.read(MAX_GAMING_ROOT_BYTES + 1)
        if not 10 <= len(raw) <= MAX_GAMING_ROOT_BYTES or raw[:4] != b"RGBX":
            warn("invalid_gaming_root")
            return ()
        count = int.from_bytes(raw[4:8], "little")
        entries = raw[8:].decode("utf-16-le").split("\x00")
        if not 1 <= count <= 32 or entries[-1] != "" or len(entries) != count + 1:
            warn("invalid_gaming_root")
            return ()
    except FileNotFoundError:
        return ()  # No marker on an ordinary drive is normal.
    except (UnicodeError, ValueError):
        warn("invalid_gaming_root")
        return ()
    except (OSError, RuntimeError):
        warn("unreadable_gaming_root")
        return ()

    roots = []
    for entry in entries[:-1]:
        relative = PureWindowsPath(entry)
        if (not relative.parts or relative.drive or relative.root or ":" in entry
                or ".." in relative.parts):
            warn("invalid_gaming_root_path")
            continue
        try:
            candidate = volume.joinpath(*relative.parts).resolve(strict=True)
            if candidate != volume and candidate.is_relative_to(volume) and candidate.is_dir():
                roots.append(candidate)
            else:
                warn("invalid_gaming_root_path")
        except (OSError, ValueError, RuntimeError):
            warn("unavailable_gaming_root_path")
            continue
    return tuple(dict.fromkeys(roots))


def parse_package_output(output, context=None):
    """Normalize PowerShell's single-object/array JSON representation."""
    def invalid():
        if context is not None:
            context.warn("invalid_package_response")
        return ()
    if not output:
        return ()
    if len(output) > MAX_PACKAGE_OUTPUT:
        return invalid()
    if not output.strip():
        return ()
    try:
        rows = json.loads(output)
    except (UnicodeError, ValueError, TypeError):
        return invalid()
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or len(rows) > MAX_PACKAGE_RECORDS:
        return invalid()
    return tuple(row for row in rows if isinstance(row, dict))


def registered_packages(context):
    """Read Main package registrations for the current Windows user.

    A registration is only a location hint; it is not evidence that an app is
    a game. No authentication, elevation, shell expansion or arbitrary command
    construction is involved. A timeout/failure leaves filesystem fallbacks intact.
    """
    if context.is_cancelled():
        return ()
    if context.package_reader is not None:
        try:
            return tuple(context.package_reader())
        except subprocess.TimeoutExpired:
            context.warn("package_query_timeout")
            return ()
        except (OSError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError):
            context.warn("package_query_failed")
            return ()
    if os.name != "nt":
        return ()
    windows = context.env_path("SystemRoot")
    if windows is None:
        context.warn("package_query_unavailable")
        return ()
    powershell = windows / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return query_windows_packages(powershell, context)


def query_windows_packages(powershell, context=None):
    """Execute the fixed, bounded package query using the provided system executable."""
    command = (
        "$ErrorActionPreference = 'Stop'; "
        "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
        "Get-AppxPackage -PackageTypeFilter Main | "
        "Where-Object { -not $_.IsDevelopmentMode -and $_.InstallLocation } | "
        f"Select-Object -First {MAX_PACKAGE_RECORDS} -Property Name,Publisher,InstallLocation | "
        "ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
            timeout=PACKAGE_QUERY_TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return parse_package_output(result.stdout, context)
    except subprocess.TimeoutExpired:
        if context is not None:
            context.warn("package_query_timeout")
        return ()
    except (OSError, ValueError, subprocess.SubprocessError):
        if context is not None:
            context.warn("package_query_failed")
        return ()
