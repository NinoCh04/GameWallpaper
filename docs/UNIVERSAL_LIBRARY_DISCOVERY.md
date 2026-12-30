# Universal game-library discovery

## Goal

GameWallpaper must discover installed games on different Windows PCs without depending on a developer's user name, drive letters, or one assumed installation directory. Discovery must remain read-only: do not launch executables, request store credentials, take ownership of protected folders, or scan arbitrary volumes recursively.

This document records the implementation contract for the library-discovery refactor. It does not claim that every launcher layout is currently supported.

## Current implementation audit (branch: feature/library-management)

The current code already avoids developer-specific home-directory paths in its library adapters:

- **Steam**: reads the registered Steam installation, `libraryfolders.vdf`, and app manifests. Its fallback derives Program Files roots from environment variables.
- **Epic**: reads launcher manifests under `%ProgramData%\Epic\EpicGamesLauncher\Data\Manifests` and matching uninstall registry entries. The ProgramData root is environment-derived.
- **GOG**: reads GOG registry registrations and uninstall metadata; optional user-selected roots support offline metadata.
- **Ubisoft**: reads Ubisoft Launcher install registry entries and Uplay uninstall records.
- **EA**: reads EA/Origin registry entries, uninstall metadata, and environment-derived Program Files fallback roots.
- **Battle.net**: reads uninstall registrations and checks build markers in selected or environment-derived standard roots.
- **Xbox**: enumerates local fixed/removable drive letters through Windows APIs and checks `<drive>:\XboxGames` for GDK `MicrosoftGame.config` files. It does not currently discover arbitrary renamed Xbox library roots automatically.
- **Independent games**: require an explicitly selected executable.

Therefore, the issue is not that every adapter hardcodes the current user's home directory. The real gap is uneven discovery coverage: some stores have authoritative registration metadata, some rely on conventional fallback folders, and Xbox currently assumes the conventional `XboxGames` directory at the root of each local volume. Windows Store/Xbox packages installed under protected `WindowsApps` are not generally enumerated as games.

## Design contract

### 1. Common discovery result

All adapters should emit the same validated record:

- stable store-qualified game ID;
- display name;
- canonical installation directory;
- optional exact executable paths;
- source/provenance (registry, manifest, package metadata, user-selected root);
- confidence level (authoritative, inferred, manual).

The existing `appid`, `name`, `path`, and `store` fields remain backward compatible during migration. New metadata must be optional and must not invalidate existing wallpaper mappings.

### 2. Discovery layers

Use a layered strategy, in this order:

1. **Authoritative store metadata**: launcher registry keys, official manifests, library databases and package metadata.
2. **OS registration metadata**: Windows uninstall registrations and supported package APIs. Filter to actual game packages; never treat every AppX package as a game.
3. **Known-location fallback**: derive paths from environment variables, registered launcher roots, Windows known folders, and enumerated local volumes. A conventional folder name is a fallback, not proof of installation.
4. **User-selected roots**: persist user-selected absolute paths per store and rescan only those roots.
5. **Manual executable registration**: explicit fallback for unsupported stores and independent games.

Do not recursively scan every drive or the whole WindowsApps directory. Use bounded directory depth, file-size limits, symlink/reparse-point checks, path containment checks, and timeouts/cancellation for potentially slow removable drives.

### 3. Windows path and volume handling

- Never embed a specific user profile path.
- Use `LOCALAPPDATA`, `ProgramData`, `ProgramFiles`, known-folder APIs, registry registrations, and Windows volume APIs as appropriate.
- Do not assume the system drive is C: or that games are installed on the system drive.
- Do not assume a launcher has only one library.
- Preserve offline user-selected roots in settings; an unavailable drive must not erase configuration or wallpaper associations.
- Treat access denied, disconnected drives, malformed manifests and unavailable registry views as partial discovery failures, not fatal application errors.
- Do not require administrator privileges for ordinary discovery.

### 4. Per-store adapter responsibilities

| Adapter | Preferred source | Fallback | Known limitation to handle |
| --- | --- | --- | --- |
| Steam | Registered Steam root + `libraryfolders.vdf` + app manifests | User-selected Steam library roots | Multiple Steam installations and library roots |
| Epic | Launcher .item manifests + registry registration | User-selected roots with conservative manifest/executable matching | Launcher may be installed per-user or machine-wide |
| GOG | GOG Galaxy registry/database metadata | `goggame-*.info` in selected roots | Offline installers and multiple Galaxy libraries |
| Ubisoft Connect | Ubisoft install registry metadata | Selected roots | Delegated installs also listed by another store |
| EA app | EA registry/install metadata | Installer marker in selected roots | EA Play titles and client-vs-game distinction |
| Battle.net | Blizzard product/install metadata and uninstall records | `.build.info` in selected roots | Avoid treating Battle.net client folders as games |
| Xbox / PC Game Pass | Gaming Services / supported package metadata and GDK metadata | Enumerated volumes plus user-selected roots | Protected WindowsApps packages, renamed Xbox library roots, package IDs vs display names |
| Independent | User-selected exact executable | None | Multiple executables in one folder must be explicitly selected |

Registry and filesystem heuristics are not official stable APIs unless documented as such. Keep them isolated in adapters and cover them with fixtures.

### 5. Duplicate and delegated installations

Deduplicate by normalized canonical installation path plus store identity. Do not silently discard cross-store registrations: one physical installation may be surfaced by more than one launcher. Preserve each store-qualified ID and allow the wallpaper session to match an association for any recognized registration of that same installation.

Avoid changing existing IDs during this refactor. If a stronger ID becomes available, add an alias/migration mapping rather than deleting the old association.

### 6. Refresh and diagnostics

- A manual Refresh must re-run all enabled adapters and update the UI without restarting.
- Optional periodic refresh must be rate-limited and must not repeatedly traverse slow/offline drives.
- Report per-adapter counts and concise warnings (e.g. access denied, missing metadata, unavailable root) without exposing personal paths in routine logs.
- One failing adapter must not block other stores.
- Users must be able to disable automatic discovery and manage additional roots independently per store.

## Implementation sequence

1. Introduce a shared discovery context for environment, registry, known folders, local volumes, selected roots, and cancellation/scan limits. Keep it injectable for deterministic tests.
2. Migrate each adapter to consume that context while retaining its current source precedence and stable IDs.
3. Improve Xbox package discovery using supported Windows package/Gaming Services metadata; do not enumerate all AppX packages as games and do not bypass WindowsApps permissions.
4. Add per-adapter diagnostics and path provenance to the common result model.
5. Add fixture tests for different usernames, non-C system drives, multiple library roots, per-user/machine registry views, disconnected drives, access denied, duplicate paths, and malformed metadata.
6. Run the full test suite and Windows packaged build. Validate with real installations from more than one launcher and at least one Xbox GDK/Store title before merging.

## Acceptance criteria

- No user-specific absolute path appears in source defaults, tests, or documentation examples.
- No adapter relies solely on a single hardcoded drive letter.
- Registered library locations on non-system drives are discovered.
- User-selected paths persist across restarts and remain configured while offline.
- Existing Steam detection and wallpaper associations remain compatible.
- Protected WindowsApps content is not recursively scanned or modified.
- All adapters fail independently and expose actionable diagnostics.
- Tests cover portable path discovery and are green on CI before merge.


## 7. Game identity artwork and AI reference images

Artwork retrieval is a first-class part of discovery, not a Steam-only convenience. A game can be correctly detected and still be unusable in the AI wallpaper workflow if GameWallpaper cannot obtain a suitable reference image.

### Distinguish two asset types

- **UI icon**: small square/logo asset used to identify a game in lists and menus. It must remain legible at small sizes.
- **AI reference artwork**: a sufficiently large, high-quality cover/capsule/key-art image that can be attached to the image-generation workflow. A tiny executable icon is not an acceptable substitute.

Store these as separate asset roles with source URL/path, dimensions, format, retrieval timestamp and validation status. Never overwrite one role with the other.

### Provider and fallback strategy

Introduce a provider-based artwork resolver keyed by store and stable game identity:

1. Reuse a valid GameWallpaper cache entry.
2. Read local launcher artwork metadata/cache where available (including Steam library cache and launcher-provided assets).
3. Query a supported public metadata/artwork provider using the game's store ID or a carefully normalized title plus platform. Keep provider integrations replaceable; do not make one third-party endpoint a hard dependency.
4. Allow the user to select/import an image when automatic lookup is unavailable or ambiguous.
5. Keep the game visible and wallpaper generation available even when no artwork provider returns a match.

Do not infer that a game's artwork is unavailable merely because its ID is non-numeric. Store-qualified IDs must be mapped to provider-specific identifiers explicitly; never pass a hashed internal ID as if it were a public catalog ID.

### Matching and quality safeguards

- Prefer official store artwork or publisher-provided key art when legally and technically available.
- Match on store ID first; use title/platform matching only as a fallback and expose ambiguous matches for user confirmation.
- Validate downloaded content (allowed image formats, byte/pixel limits, successful decode) before caching it.
- Reject placeholder images, launcher logos, blank/error responses and assets below the minimum useful dimensions for AI reference.
- Preserve attribution/licensing metadata and respect provider terms, rate limits and caching rules.
- Use deterministic cache filenames based on the stable internal game ID and asset role; write atomically.
- Do not silently substitute a different game's artwork.

### AI workflow requirements

- The AI wallpaper prompt must be accompanied by the selected **AI reference artwork**, not merely the game's name or its small UI icon.
- The UI should show the exact image that will be supplied and let the user replace it before opening the AI provider.
- If no valid reference artwork exists, explain that clearly and offer manual import/search; do not open the AI workflow pretending an image is attached.
- Preserve the current prompt templates and localization while adding the artwork selection/attachment step.
- Generated wallpaper output and source artwork must remain separate files and cache roles.

### Artwork acceptance criteria

- Every supported store adapter can request both UI icon and AI reference artwork independently of Steam AppID format.
- Non-Steam games do not get skipped by the artwork downloader solely because their IDs are strings or hashes.
- A game with no cover remains detectable and can receive a manually imported reference image.
- The exact image shown in the preview is the image passed to the AI workflow.
- Invalid, tiny, mismatched or placeholder images are rejected rather than silently used.
- Artwork retrieval failure never blocks game detection, manual wallpaper assignment or the native wallpaper backend.


## 8. Artwork implementation status (increment 1)

The first implementation increment adds `game_artwork.py` and routes the launcher's artwork worker through `GameArtworkManager`.

Currently implemented:

- Reuses the existing GameWallpaper cover cache and legacy cover caches.
- Reuses valid local Steam artwork through the existing Steam artwork discovery helper.
- Checks a small, fixed set of conventional image filenames in the detected game's own installation root.
- Uses the public Steam Store search endpoint as a cross-store fallback, but only accepts one exact normalized title match; it never sends a hashed/non-numeric GameWallpaper ID to Steam CDN URLs.
- Validates downloaded files and writes them atomically to the existing per-game cover cache.
- Generates a separate 256×256 PNG UI icon from a valid reference cover.
- Keeps generated wallpaper output separate from reference-cover and icon assets.

Known limitations (not yet complete):

- Steam is currently the only remote catalog provider. A game absent from Steam, or a title with no unique exact Steam match, needs another provider or manual image import.
- The conventional local image filename scan is intentionally narrow and does not search arbitrary game folders.
- Manual artwork import/selection in the UI is not implemented by this increment.
- Provider attribution, provider-specific matching and caching policy still need to be implemented before adding more catalog integrations.

Validation required before calling this increment complete:

- Run `python -m unittest tests.test_game_artwork tests.test_steam_artwork -v` and the full `python -m unittest discover -s tests -q`.
- Build the Windows package and verify Steam, Epic, GOG and Xbox examples, including a title that has no Steam listing.
- Confirm the exact cached reference image is the image passed to ChatGPT/Gemini.


## 9. Shared discovery context (implementation increment 1)

The first context increment introduces `discovery_context.py` and passes one context instance from `GameDetector` to the store adapters.

The context currently centralizes:
- injectable environment variables and derived Program Files roots;
- configured roots per store, preserving offline paths and removing duplicates;
- injectable local-volume enumeration for Xbox's conventional `XboxGames` fallback;
- injectable registry-subkey reads, while retaining the existing native Windows registry implementation by default;
- manifest/XML byte limits and a cooperative cancellation callback;
- a bounded scan-depth setting for subsequent adapter migrations.

Steam, Epic, GOG, Ubisoft, EA, Battle.net and Xbox adapters now receive the same context. Steam roots, Epic's ProgramData manifest location, registry-based discovery, selected fallback roots, EA/Battle.net standard roots and Xbox volume roots consume it. Existing constructor arguments remain supported for compatibility.

This is an incremental foundation, not a claim that every adapter already observes cancellation or that the scan-depth setting is enforced everywhere. Those behaviors will be migrated in subsequent increments.


## 10. Xbox discovery (implementation increment 2)

The Xbox adapter now supports three complementary metadata sources:

- A bounded, read-only parser for the observed Gaming Services .GamingRoot marker on local fixed/removable volumes. The parser recognizes the RGBX header, count and null-terminated UTF-16LE relative paths; unknown, malformed, oversized or inaccessible markers are ignored. Paths escaping the volume are rejected. This is an undocumented filesystem heuristic, not a supported API; see [observed format and fixtures](https://github.com/Adam-Dickinson/Trophy-Locker/blob/main/docs/PROVIDERS.md).
- Existing user-selected roots and the conventional XboxGames fallback, preserving operation when the marker is missing.
- Current-user Main AppX package registrations via the documented [Get-AppxPackage](https://learn.microsoft.com/en-us/powershell/module/appx/get-appxpackage) command. The query has a five-second timeout, uses the system Windows PowerShell path and no administrator access, and does not enumerate installed-package directories. Each registered location is checked directly for an accessible [MicrosoftGame.config](https://learn.microsoft.com/en-us/gaming/gdk/docs/features/common/game-config/microsoftgameconfig-overview) matching the registered name and publisher, plus a valid PC executable declaration. A package registration alone never identifies a game.

The ID remains the same hash of GDK Identity Name and Publisher. Existing filesystem matches win over duplicate package registrations so previous paths and wallpaper associations are preserved. The package provider is injectable; disabling Xbox automatic discovery or supplying explicit standard paths skips automatic package enumeration. Cancellation is checked between volume, folder and package candidates.

Limitations: this increment does not infer a game's category from arbitrary AppX manifests, support every older UWP title, access protected WindowsApps manifests without permission, or verify Game Pass entitlement. The live Windows package query, renamed Xbox libraries and protected-package behavior require validation on real Windows game installations. A slow package query can add up to five seconds to a refresh; the existing filesystem discovery remains available if it fails.

## 11. Discovery diagnostics and provenance (implementation increment 3)

Every refresh produces a `DiscoveryReport` per adapter (including independent games). The report records whether automatic discovery is enabled, accepted unique games, suppressed duplicate candidates, source counts, categorized skip events, warning codes and scan status (`ok`, `partial`, `failed`, or `cancelled` when an adapter observes cancellation). Shared uninstall registry enumeration has its own report, including the number of records read; these are not game counts.

Each accepted game now optionally carries `source` and `confidence` alongside its existing record. Sources identify the evidence used (Steam/Epic/GOG manifests, store registry, uninstall registration, selected folder, EA installer, Blizzard marker, GDK or registered AppX game, or manual executable). Confidence is `authoritative` for direct store/game metadata, `inferred` for fallback heuristics, or `manual` for user registration; these labels describe evidence quality, not entitlement or launch success. Xbox GDK evidence does not distinguish the root hint (.GamingRoot, conventional folder or user selection). The validated canonical installation path, appid and deduplication rules remain compatible.

Reports are available as `GameDetector.discovery_reports` and logged locally through the existing rotating activity log. No UI redesign, telemetry, user paths, game names, registry values or exception text is required. Skip counters count probe/candidate events, not necessarily distinct games (for example a normal AppX application lacking a GDK manifest). A missing conventional root or filtered non-game entry is not itself a scan failure; a provider timeout or access warning signals partial coverage even when useful games were found. Some lower-level OS/filesystem errors cannot be distinguished from unavailable files; this is categorized reporting, not a complete trace of every filesystem operation. The report resets when an adapter is scanned again.

Fixture tests verify source counts, deduplication, ignored malformed manifests, unavailable folders, package mismatch/timeout, cancellation, report reset, shared registry accounting and path-free logging. The full Windows build and validation of real multi-launcher installations remain required before merging.

## 12. Portability and bounded discovery validation (implementation increment 4)

Steam and Epic no longer default to a fixed drive letter when their standard environment variables are unavailable. The context derives fallback Program Files / ProgramData roots from the identified system volume. If neither registration nor an environment-derived location is available, a missing Steam client path or Epic manifest root is represented by None; detection of explicitly configured libraries, local/imported artwork and Workshop lookup remain functional (local Steam-cache lookup is skipped when no client location is known).

The Steam libraryfolders and appmanifest reads and GOG offline metadata reads now use bounded reads; a too-large file is skipped without preventing other valid records from being processed. Relative and whole-volume selected roots are rejected at the context boundary; Steam VDF paths must be absolute. Custom-folder scans remain capped at one immediate child level and honor a zero-depth limit. Cancellation is checked at adapter boundaries, in the Steam metadata loop and selected-root scans, and between yielded candidates; it does not interrupt an already-running filesystem or OS operation.

Fixtures cover a relocated system volume, Windows drive-letter syntax, Steam registry precedence, separate Steam library folders, malformed relative VDF paths, offline library persistence and reconnection with an existing wallpaper association, absence of the Steam client, a metadata byte limit and zero-depth scans. These are synthetic fixtures, not a substitute for checking installed games on actual Windows PCs. A Windows-specific drive-letter test runs on Windows CI.

## 13. Windows acceptance validation (implementation increment 5)

`python -m scripts.validate_discovery` runs the same detector against the current saved configuration (or in-memory defaults), without launching the GUI, changing game installations, migrating settings, or applying wallpapers. Its default report is path-, name- and ID-free; it includes per-adapter counts, evidence sources, scan warnings and how many configured wallpaper associations match detected IDs. Optional local title review and one-shot running-game detection are explicitly enabled by command flags. See [the Windows acceptance checklist](DISCOVERY_VALIDATION.md) for the real-PC scenarios that must still be verified.
