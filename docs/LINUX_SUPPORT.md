# Linux support — development branch

The public Windows 1.0 release is unchanged. This branch prepares an opt-in Linux beta; its private development AppImages are not public releases. It reuses the same UI, game associations,
artwork generation, image repair and wallpaper session logic. Linux state is
isolated under `${XDG_DATA_HOME:-~/.local/share}/gamewallpaper`.

| Component | Initial scope |
|---|---|
| Game discovery | Native and Flatpak Steam, Heroic (Epic, GOG, Amazon), Legendary, Lutris, Bottles gaming programs and manually selected executables |
| Game running detection | Native process paths; conservative Wine/Proton executable evidence |
| Display enumeration | Qt native Wayland/X11 output names and scaled pixel sizes, including portrait |
| Wallpaper switch | Experimental native desktop adapters and optional Wayland tools (see matrix below) |
| Other game launchers | Individual games registered in Lutris/Bottles; EA app, Ubisoft Connect and experimental Battle.net via registered Lutris Wine prefixes; no Xbox launcher adapter |
| Packaging / autostart | Private development AppImage; opt-in per-user XDG autostart |

A distribution is not a wallpaper API. Desktop environments and Wayland
compositors provide different capabilities. The Linux backend does not depend
on Omarchy, Arch, Hyprland, specific devices or monitor indices. Further
backends can implement the existing `get_wallpaper`, `set_wallpaper`,
`restore_wallpaper`, `available_monitors` and `supports_wallpaper` interface.

## Wallpaper compatibility (experimental)

| Desktop / session | Backend | Scope |
|---|---|---|
| KDE Plasma, Wayland or X11 | Plasma D-Bus scripting | One selected output, current activity, static image wallpaper only |
| GNOME, Wayland or X11 | GSettings | One connected monitor only; GNOME wallpaper settings are shared |
| Xfce, X11 | xfconf-query | Named output on X screen 0, single-workspace mode, non-spanning static image |
| Other native Wayland compositors | swaybg / awww | One selected output, subject to compositor compatibility |
| Other X11 desktops | None yet | Automatic switching stays disabled |

The desktop adapters use existing session services, not distribution-specific
commands. Plasma requires qdbus6, qdbus-qt6, qdbus or gdbus; GNOME requires
gsettings and the desktop background schema; Xfce requires xfconf-query and
an active appropriate desktop configuration. No additional tools are installed
automatically. XWayland is not treated as a native X11 session. Plasma mapping
requires an unambiguous logical display geometry; mirrored displays are not
guessed. Xfce spanning backgrounds, slideshows and per-workspace mode are
not supported. GNOME does not offer a per-output native background through
this adapter, so switching is refused on multi-monitor systems.

Only the Hyprland/Omarchy swaybg path has been visually tested on a real desktop, including the reduced 1.1 development AppImage. GNOME additionally has isolated real GSettings CLI integration tests (keyfile backend, not a running GNOME Shell). Plasma and Xfce have simulated command and restoration tests. These three desktop adapters remain experimental in the proposed beta; full desktop validation is pending.

## Test from source (Python 3.14)

From this branch:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m scripts.validate_linux
.venv/bin/python launcher.py
```

On the first visible launch, **Set up wallpapers** detects compatible, ready desktop backends
and offers their connected displays. If a single display is available, it is
preselected; with multiple displays, choose the intended one. Confirm once with
**Get started**. The app preserves a saved configuration and can reopen setup
from the main window. No system package or desktop manager is installed or
started during setup. If no backend is ready, open **Compatibility and dependencies**.
It reports missing commands and, for compatible Arch-family, Debian/Ubuntu
and Fedora sessions, can suggest a package-manager command for swaybg.
The command is copied only on request, never run by GameWallpaper. Other
distributions or immutable systems should follow their own documentation.
After installing a dependency, reopen setup to detect it.

In Settings, **Start at login in the background** creates a per-user XDG
autostart entry (normally `~/.config/autostart/gamewallpaper.desktop`).
It is opt-in and does not edit compositor or system configuration.
This requires a desktop/session that honors XDG autostart; some standalone
compositors require an external XDG autostart runner. For a source checkout
keep its virtual environment and launcher in place; for an AppImage keep
the file at its original path. If moved, disable and re-enable the option.
GameWallpaper opens normally if a system tray is unavailable.

The diagnostic is read-only and reports counts and output connector names
without game titles, paths, account information or monitor serials. On Linux,
the UI lists Steam, Epic Games, GOG, Amazon Games, EA app, Ubisoft Connect, Battle.net, Lutris, Bottles and independent games. The shared Qt interface also reflows at smaller window widths; scroll to reach the library and wallpaper controls in narrow tiled windows. This layout is shared with Windows, but macOS is not a supported wallpaper platform. The default backend for fresh
configurations follows the detected desktop/session. Existing explicitly saved
selections are preserved. No wallpaper is changed until the user confirms
a valid target in setup or Settings. For awww, a restorable static image
must also be reported by the daemon. The diagnostic readiness flag is
preliminary, not proof of correct wallpaper restoration.

## Additional game launchers (experimental)

GameWallpaper reads existing local metadata on refresh. It does not start
launchers, log into stores, modify their databases, download games, read
credentials or search entire disks/Wine prefixes.

| Launcher | Installed-game source | Runtime matching |
|---|---|---|
| Steam | Installed app manifests | Game directory (native/Proton) |
| Heroic / Legendary | Epic installed manifest | Existing declared executable or dedicated game directory |
| Heroic GOG | Installed metadata and optional local GOG title cache | Existing declared executable or dedicated game directory |
| Heroic Amazon | Nile installed metadata and optional local title cache | Existing declared executable or dedicated game directory |
| EA app (Wine) | Uninstall metadata in registered Lutris prefixes and EA installer manifest | Registered executable or unambiguous top-level executable |
| Ubisoft Connect (Wine) | Matching Ubisoft installation and uninstall IDs in registered Lutris prefixes, plus local install marker | Existing game executables or mapped Wine executable within the dedicated installation |
| Battle.net (Wine, experimental) | Blizzard uninstall metadata plus active CASC .build.info marker; bounded standard-folder fallback | Existing game executable or mapped Wine executable within the dedicated installation |
| Lutris | Installed games in pga.db and optional per-game YAML | Exact configured executable, Wine or Linux runner |
| Bottles | Explicitly registered external programs in Gaming bottles | Exact executable; common launcher/helper programs excluded |

Native XDG paths and conventional Flatpak paths are checked automatically.
Games on another disk work if their launcher metadata references the files.
For a custom metadata location use Settings → game libraries, choose a store,
and add its **metadata folder**, not a whole game directory:

- Epic: Heroic configuration folder or Legendary folder containing installed.json.
- GOG / Amazon: Heroic configuration folder (gog_store / nile_config).
- EA app / Ubisoft Connect / Battle.net: a Wine prefix containing system.reg and drive_c (or a parent containing pfx). Registered Lutris Wine prefixes are detected automatically. For Battle.net, a game directory containing .build.info or its immediate parent may also be selected.
- Lutris: data folder containing pga.db (game YAML in the games subfolder
  or standard native/Flatpak configuration location).
- Bottles: folder containing bottles, or one bottle containing bottle.yml.

The Linux-only PyYAML dependency reads supported game settings without
executing YAML tags or launcher commands. If missing, YAML-only entries
are skipped. The normal requirements installation includes it.

Only existing installations and supported literal executable paths are
accepted. Shared Wine prefixes, client executables and unknown mappings
are not used as evidence that an individual game is running. GOG/Amazon
records without an executable use a dedicated installation directory.
Native scripts or unusual wrappers that launch a different binary may
require manual executable registration. Steam, Heroic, EA, Ubisoft and Battle.net store records
take precedence over duplicate Lutris/Bottles registrations when the same
executable (or named game within the same install directory) is identified.
Store IDs are stable across refreshes; Epic/GOG reuse their existing ID
formats. Lutris and Bottles use launcher-local IDs; recreating a registration
or renaming a bottle can require a new association.

Lutris covers/banners are used from the existing local cache where present;
Ubisoft and Battle.net can also use a validated registered local ICO as a library icon; other artwork uses the existing local and exact-title catalog fallback.
Not every title has an available cover. No new store API or login is needed.

This is not automatic discovery of every program in a Wine prefix:
EA uses bounded, read-only uninstall entries plus EA installer manifests in known Wine prefixes. Ubisoft Connect matches install IDs and directories from the Wine registry, requires a local uplay_install.manifest and executable evidence, and never starts the client. Battle.net reads Blizzard uninstall registrations and validates the existing active CASC build marker and executable evidence; it checks only conventional game directories inside known Battle.net Wine prefixes or explicitly selected folders as a fallback. Conflicting registrations sharing an installation are skipped; separate flavors in a shared root may require manual registration. Older/non-CASC games, missing registrations outside known directories and unusual runtime layouts may need manual registration. Battle.net product.db and account data are not read. This adapter has synthetic test coverage only; real client/game switching has not yet been verified. Other games may be registered individually through Lutris/Bottles; Bottles auto-discovered shortcuts are not scanned.
Xbox PC Game Pass installations are not supported on Linux. For unsupported
games, select their actual executable under Independent games.

The additional Linux launchers have synthetic local metadata and process
tests, but real native/Flatpak installations still need validation before
a Linux release. See [Heroic metadata paths](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/wiki/Troubleshooting),
[Lutris configuration](https://github.com/lutris/lutris#configuration-files)
and [Bottles program metadata](https://github.com/bottlesdevs/Bottles/issues/3199).

### Wallpaper safety

GameWallpaper does not install, start, stop or replace a desktop's wallpaper
service. swaybg creates a temporary layer on the selected output and ends
only its own renderer when the game closes. This reveals the existing
background, including any changes made underneath while the game was running.
The Linux child uses a parent-death signal so a forced termination of
GameWallpaper should also remove its layer. Temporary image files may remain
after a crash. Only static images are supported; rendered images are converted
to PNG before passing to swaybg. The app cannot verify visual layering or
rendering readiness via swaybg, so run the compatibility probe first.

For awww, the user must already run a compatible daemon, with a
readable static wallpaper on the target output. Choose that output under
Settings and click Apply. Commands address the selected output only. The
original image is copied and verified; restoration will not override a
detectable external wallpaper change. Exact former crop/scale settings,
color-only or animated backgrounds,
and daemon restarts with ambiguous state are not supported. A durable recovery
record is written before each change. At the next launch, GameWallpaper
attempts restoration when the daemon namespace, named output, reported mode,
backup checksum and current owned image can be verified. An external image
change is preserved. A backup may remain in the state directory for manual
recovery. Connector identity and resolution do not prove physical monitor
identity after hardware changes.

See the [awww query manual](https://man.archlinux.org/man/awww-query.1.en)
and [image command manual](https://man.archlinux.org/man/awww-img.1.en).
awww is an optional, separately installed tool, not bundled.

### Native desktop adapters

The native adapters capture original settings and record a recovery journal
before writing. They restore only settings still owned by the session.
GNOME checks both light and dark wallpaper settings and attempts restoration
if the monitor topology changes. Plasma checks the activity, containment and
logical geometry; Xfce checks the selected property and workspace mode.
If the target becomes ambiguous, restoration is refused rather than changing
an unrelated desktop. Original image paths are recorded, not backed up by
these native adapters: keep the original files available.

If GameWallpaper is forcibly closed, the next launch attempts recovery before
monitoring any game. The recorded desktop identity, connected output and
current settings must match the applicable conditions. Only still-owned
settings are restored; unrelated changes are preserved. Recovery is conservative
and cannot guarantee restoration after arbitrary crashes, hardware replacement,
external changes to an identical value or deletion of native original files.

If safe recovery cannot be completed, the backend-specific recovery JSON file
remains in the Linux state directory and **all** automatic switching stays
paused. Open **Compatibility and dependencies** to retry recovery or inspect
the recovery folder. Return to the original desktop/session and monitor if
necessary. If recovery is still impossible, review the recorded originals and
restore the intended wallpaper manually using desktop settings. Remove only
the affected journal after verifying the wallpaper is restored and
GameWallpaper is closed. Do not remove it simply to bypass a warning.

### Omarchy / existing Wayland wallpaper managers

Do not start a competing wallpaper daemon automatically. A separate, optional
swaybg probe tests whether an independent background layer can be displayed on
one output without changing the existing desktop configuration. Install swaybg
using your distribution's package manager if it is not already present, and
run the following only when ready for a temporary visual test:

```bash
.venv/bin/python -m scripts.validate_linux --probe-swaybg HDMI-A-1
```

Replace the example connector with your actual output from the read-only
diagnostic. The probe displays teal for eight seconds and stops only the
process it created. Observe whether it affects only the selected output and
whether the previous background returns. Some compositors may place the layer
behind their existing wallpaper; visual compatibility is not guaranteed.
After a successful probe, open GameWallpaper, select **swaybg (Wayland)**
and the desired output under **Settings**, then click **Apply**. Assign a
static wallpaper to a game and start/close it. Verify the other displays stay
unchanged. This remains an experimental backend; the probe worked on the
developer's Hyprland/Omarchy setup, but further compositor tests are needed.

swaybg is a separately installed optional system tool, not bundled.

## Experimental AppImage packaging

See the [desktop build and verification guide](LINUX_DESKTOP_BUILD.md) for the reduced OpenCV profile and compatibility checks.

The local build recipe can be inspected without generating a package:

```bash
.venv/bin/python -m scripts.build_linux_appimage
```

For a later **development-only** build, install the build requirements in a
clean Linux x86_64 environment with binutils/readelf and provide a trusted local appimagetool and
matching type-2 runtime (neither is downloaded by the build script):

```bash
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python -m scripts.build_linux_appimage --build \
  --appimagetool /path/to/appimagetool --runtime-file /path/to/runtime-x86_64
```

The recipe freezes the existing application, runs an offscreen smoke test,
creates an AppDir with the desktop entry and icon, collects available wheel
notices and an ELF inventory, then packages it as an AppImage. The optional
`--max-glibc 2.35` compatibility gate rejects newer symbol requirements. No artifact is uploaded or published.
Use an older supported Linux build environment to avoid unnecessarily new
glibc requirements. The AppImage will still need compatible host desktop APIs
and optional wallpaper tools. A development x86_64 AppImage built on Debian 13 has been tested by the developer on Omarchy/Hyprland: startup, game discovery, artwork, wallpaper switching and restoration succeeded. This is not a public Linux release or a compatibility guarantee for older distributions. Before distributing it, inspect the exact bundled libraries,
licenses and corresponding source obligations, including the AppImage
runtime, and test native Wayland and X11 on multiple distributions.

See [Linux AppImage audit](LINUX_APPIMAGE_AUDIT.md) for the original GLIBC
2.39 package. The newer desktop candidate passed the GLIBC 2.35 check
and the Ubuntu 22.04 userspace smoke test offscreen.

### Development validation status

| Environment or feature | Status |
|---|---|
| Omarchy / Hyprland, swaybg | Developer-confirmed source, original and reduced 1.1 development AppImage operation |
| Responsive layout, login startup, forced termination on Omarchy | Developer-confirmed |
| Linux source suite | 383 tests reported, 2 skipped, no failures (including isolated GSettings tests) |
| Monitor hotplug | Not manually validated |
| Plasma, GNOME, Xfce | Simulated tests; GNOME also isolated GSettings CLI; real desktop validation pending |
| Windows regression after Linux changes | 22 Windows-specific unit tests on Linux, 1 skipped; real Windows smoke test pending |
| Exact Linux binary inventory and licensing review | Initial ELF audit completed; corresponding sources and licensing still pending |

### Validation checklist

- Run tests on both Windows and Linux; no release build required.
- Run the diagnostic on real native Wayland and X11 sessions.
- Test GNOME with one display and rejection with multiple displays; test Plasma
  and Xfce per-output isolation, session context changes and restoration.
- Test native and Proton games, multiple Steam libraries, Heroic Epic/GOG/Amazon, Battle.net,
  Lutris and Bottles (native and Flatpak), portrait and landscape.
- Confirm that a selected output changes, other displays remain unchanged, and
  the original returns when the game closes.
- Test opt-in autostart (including a session without a tray), forced termination
  and restarting with both matching and changed wallpaper/monitor conditions.
- Verify desktop-manager compatibility before adding or enabling further backends.
- Build and audit the Linux package once the source-level behavior is validated.

See [private beta readiness review](LINUX_BETA_REVIEW.md) for the licensing, source and security gates.
