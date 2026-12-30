# Installed game library discovery

GameWallpaper reads local installed-game metadata and never requests store account credentials, reads access tokens, or enumerates owned-but-uninstalled titles.

## Automatic sources

| Store | Local source | Identity |
| --- | --- | --- |
| Steam | Registered Steam location, standard paths, libraryfolders.vdf, appmanifest ACF files | Existing numeric AppID |
| Epic Games | Launcher .item manifests; EpicGames-* uninstall subkeys in HKCU/HKLM, both registry views | Hash of AppName (or uninstall subkey suffix) |
| GOG | GOG.com Games registry keys; uninstall entries with numeric GOGGameID; offline goggame info metadata in selected folders | gog- followed by the numeric game ID |
| Ubisoft Connect | Ubisoft Launcher Installs registry keys; Uplay Install uninstall records | ubisoft- followed by numeric ID |
| EA app | EA Games/Origin Games keys, installerdata.xml, qualifying uninstall records | Hash of registry key, or local folder |
| Battle.net | Blizzard uninstall metadata with .build.info; build markers in standard/selected folders | Hash of product UID or fallback key/path |
| Xbox / PC Game Pass | GDK MicrosoftGame.config in selected folders, .GamingRoot / XboxGames, and registered AppX package locations | Hash of package identity and publisher |
| Independent | User-selected accessible executable | Hash of resolved executable path |

Only existing absolute installation directories are included. Manifest entries are preferred to Epic registry fallback entries at the same path. Duplicate IDs and duplicate installation paths within a store are suppressed. A fallback identifier may differ from a later manifest ID; stored wallpaper mappings are retained rather than deleted.

## Settings and manual folders

Open Settings → Manage libraries. Each store has an automatic discovery setting and a list of additional absolute paths. Save and refresh applies both settings immediately. The sidebar refresh uses the saved settings. Offline directories remain configured, so reconnecting a drive and refreshing can restore its games.

Steam custom folders need their normal Steam metadata. Epic/GOG/Ubisoft/EA/Battle.net custom discovery scans only the selected directory and immediate child directories. It ignores common installer and helper executables; absent metadata, exactly one top-level executable must be identifiable. Its ID is a hash of the resolved installation folder, and process matching requires the exact executable. Ambiguous games are not guessed. Moving a fallback installation can change its ID.

Game detection uses process executable paths, not process names alone. No executable is started by GameWallpaper during discovery. Some launchers install or start games through another store. A delegated game can therefore be listed by the actual installer; when multiple stores identify the same directory, the wallpaper session can match an association for either store. These local sources do not indicate entitlement or ownership.

Xbox modern flat-file installation metadata follows Microsoft's [GDK MicrosoftGame.config](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/system/microsoftgameconfig/microsoftgameconfig-schema) and [flat-file install](https://learn.microsoft.com/en-us/gaming/gdk/docs/features/common/packaging/packaging-flatfileinstall) documentation. The adapter checks the Gaming Services .GamingRoot marker (an undocumented format), then the conventional XboxGames folder on local fixed/removable drives. It also queries current-user Main package registrations via Microsoft's [Get-AppxPackage](https://learn.microsoft.com/en-us/powershell/module/appx/get-appxpackage), with a five-second timeout. A package is accepted only if its accessible GDK manifest matches its registered identity and publisher and declares a valid PC executable. It never enumerates the contents of WindowsApps or considers ordinary AppX registrations to be games by themselves. Existing filesystem matches take priority over duplicate package registrations to retain the previous installation path and ID. Renamed or inaccessible roots that cannot be discovered can still be configured in Settings when accessible. It matches the executable paths listed in the GDK config. It does not take ownership of WindowsApps, request administrative rights, parse authentication data, enumerate the cloud catalog, or guarantee support for protected older UWP titles. EA Play titles delivered through EA app can be discovered there.

Registry layouts for Ubisoft, EA and Battle.net are integration heuristics, not stable manufacturer APIs. Ubisoft paths are described by the [Vortex game-detection documentation](https://github.com/Nexus-Mods/Vortex/wiki/LEGACY-Tutorial-Game-detection); EA installer metadata by [PCGamingWiki](https://www.pcgamingwiki.com/wiki/EA_app). Registry field layouts can change; manual selection is available for any accessible executable.

For an independent or unsupported title, select Independent games and Add game. Pick the actual running executable (not a shortcut or generic launcher) and enter a display name. Multiple games in the same folder can have different IDs. Deleting a list entry or disconnecting a drive does not delete its stored wallpaper association. Native wallpaper and Wallpaper Engine are independent of the store.

## Testing

Regression tests simulate missing Epic manifests, per-user uninstall keys, registry views, path deduplication, manual folders, process matching, persisted preferences and live list refresh. Additional fixtures cover Ubisoft, EA, Battle.net, Xbox manifest validation and manual registrations, including exact process matching and shared install paths. Windows CI additionally exercises the packaged build. Real-world launcher installations must be validated on Windows, especially cross-launcher titles.

## Discovery diagnostics

After application startup or a library refresh, open Settings → Diagnostics → Open activity log. The log contains one `Discovery` summary per adapter with accepted unique games, duplicate candidates, source counts, skipped candidate reasons, warning codes and scan status. The shared uninstall-registry query reports records read separately. These summaries do not contain personal installation paths or game names. Missing optional folders and filtered non-games are normal skip events; a `partial` status indicates a reported provider/read warning and can coexist with successfully discovered games. The source and confidence fields are optional metadata and do not change game IDs or wallpaper associations.

If an installation is on a different drive, registered paths and launcher metadata take precedence over conventional folders. Program Files and ProgramData fallbacks use the current system volume rather than a fixed drive letter. When no Steam client or Epic manifest root can be identified, manually configured libraries are still checked. Steam VDF/ACF and GOG offline manifest reads are bounded; unusually large or invalid files are skipped and recorded in the discovery report.

For a read-only check on a real Windows PC, see [Windows discovery acceptance check](DISCOVERY_VALIDATION.md). The optional validation command produces a shareable count-only JSON report by default, without starting the app or modifying saved settings.
