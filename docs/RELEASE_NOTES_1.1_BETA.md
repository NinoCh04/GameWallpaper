# GameWallpaper 1.1 Linux Beta — release notes draft

**Private draft — publication pending native-license and security review.**

This beta introduces experimental Linux support alongside the existing
Windows release. The Windows 1.0 stable download remains available.

## What's new

- Linux x86_64 AppImage with no separate Python setup.
- Installed game discovery for Steam and Proton, Heroic (Epic, GOG, Amazon),
  Legendary, Lutris, Bottles, EA app, Ubisoft Connect and experimental Battle.net
  through supported Wine registrations. Independent executables can be added manually.
- Native desktop backends, automatic monitor detection and guided first-run setup.
- Temporary static wallpaper switching and guarded restoration on game exit.
- Responsive layout for narrow and tiled windows, optional per-user autostart,
  and more Linux compatibility diagnostics.
- Shared artwork, browser-based image generation, local image import and retouching.

## Compatibility

| Environment | Status |
|---|---|
| Omarchy/Hyprland with swaybg | Developer-tested switching and restoration |
| GNOME | Experimental, real isolated GSettings tests; one connected monitor only |
| KDE Plasma | Experimental, simulated tests; current activity and one selected output |
| Xfce | Experimental, simulated tests; X11 single-workspace static wallpaper |
| Other native Wayland | Experimental, requires compatible swaybg or awww |
| Other X11 desktops / macOS | Unsupported |

Steam/Proton, Epic, GOG, EA app and Ubisoft Connect were manually tested
in development. Amazon, Bottles and Battle.net have automated coverage;
real installations are not verified. Linux uses static wallpapers.
Wallpaper Engine, Lively Wallpaper, and Xbox PC Game Pass discovery are
Windows features. The beta does not certify every distribution or setup.

## Installation (once published)

Download the Linux x86_64 AppImage, make it executable, and launch it.
Use the final asset name from the release. If FUSE is unavailable, run with
`APPIMAGE_EXTRACT_AND_RUN=1`. No desktop wallpaper service is installed
automatically. Follow the first-run compatibility guidance, select a monitor
and confirm setup. Assign an image, launch a game, close it and verify restoration.
Keep the original wallpaper file available for native desktop recovery.

Report reproducible issues with distribution/version, desktop/session,
selected backend, monitor count and sanitized diagnostic details. Do not
include account information, private paths, credentials or copyrighted covers.
The final release must include the checksums, license/source archive links
and any current unresolved security findings.

## Candidate publication details

Asset: `GameWallpaper-1.1.0-beta.1-x86_64.AppImage` (80,026,000 bytes).
SHA-256: `ff1a16225684fc3081365e54a0f7cb399a3f3aa727fbb0e7575eac2d5c320138`.
Mark tag `v1.1.0-beta.1` as prerelease, not latest stable. Preserve Windows v1.0.0 and public README media. Publish only a clean source snapshot, never private Git history. Attach matching source/notice and relink materials and checksums; verify uploaded assets. Known dependency findings remain documented in SECURITY.md. Earlier development builds were desktop-tested; the final rebuilt runtime was checked automatically but not on a real FUSE desktop. No additional manual test is required by the owner. Publication remains pending approval of residual risks and assembly of the public source package.
