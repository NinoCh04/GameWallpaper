# GameWallpaper — 1.1 development

GameWallpaper is a Windows and experimental Linux wallpaper manager designed for a selected monitor in portrait, landscape, square or ultrawide format. Wallpaper Engine and experimental Lively Wallpaper support are optional. It detects installed games from multiple PC libraries, including Steam, Epic Games, GOG, Ubisoft Connect, EA app, Battle.net and Xbox PC Game Pass, applies the wallpaper assigned to the running game, and restores the previous wallpaper when the game closes.

## Features

- Unified game library with seven store adapters, manually registered independent games, a platform filter, cached cover art and search by title or store.
- Automatic wallpaper switching and background monitoring.
- Image generation with ChatGPT or Gemini in your browser, with preview and import.
- Conventional cover fitting, without local AI models.
- Local files, Steam Workshop, wallpaper restoration, and small manual retouches.
- Native Windows static wallpapers on a selected monitor, optional Wallpaper Engine integration, Windows startup, activity logging, and single-instance protection.
- Live language switching, automatic system-language detection, English and Italian, and five preview translations.

## Support development

GameWallpaper is free, and supporting development is entirely optional. You can support the project with a voluntary contribution on [Ko-fi](https://ko-fi.com/anch04), also accessible from **Settings → Support development**. All features remain available without contributing. Contributions are handled by the external provider, not by GameWallpaper.

GitHub Sponsors will be added once the profile is approved.

## Linux (in development)

Linux support is being developed on a separate branch. See [the Linux development and test guide](docs/LINUX_SUPPORT.md) for the Steam/Proton, Heroic (Epic, GOG, Amazon), Legendary (Epic), EA app, Ubisoft Connect and experimental Battle.net through Lutris Wine prefixes, Lutris and Bottles integrations and experimental Wayland, Plasma, GNOME and Xfce/X11 support. The development guide also describes opt-in autostart, dependency guidance, guarded crash recovery and the experimental local AppImage recipe. The public 1.0 release remains Windows-only.

A development x86_64 AppImage has been tested on Omarchy/Hyprland. Plasma, GNOME and Xfce remain experimental pending real desktop validation. Linux packaging compliance is still under review.

## Installation

The stable Windows 1.0 executable is available from the [public release](https://github.com/NinoCh04/GameWallpaper/releases/tag/v1.0.0). This development branch targets 1.1; its Linux AppImage is not yet a public release. See [SECURITY.md](SECURITY.md) for known unresolved dependency advisories.
A public source repository runs tests without uploading executable artifacts.

**Windows runtime requirement:** Windows 10 or 11 (64-bit) with the latest compatible Microsoft Visual C++ v14 Redistributable (x64) installed. Download it from [Microsoft's official download page](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/). The experimental external-runtime package does not include Microsoft's runtime DLLs or installer. If it fails to start with a missing-runtime error, install or repair the official x64 package and try again. A packaged executable does not require a separate Python or Git installation.

For running from source, requirements are Windows 10 or 11, Git, and Python 3.14 (the release candidate CI uses 3.14.11; Python 3.13 was used during development). Steam is only required to discover installed Steam games and use Steam features; the app can start without either Steam or Wallpaper Engine. All library discovery is local and does not require account sign-in. Wallpaper Engine is optional for static images and required for its animated wallpapers and Workshop scenes. Steam is located using its registry entry or standard installation paths; Wallpaper Engine is located through Steam's installed app manifest (app ID 431960) across the registered Steam installation, its library folders, and configured additional Steam libraries. A conventional installation folder is accepted as a fallback if the manifest is missing. Ambiguous multiple installations are not selected automatically. Additional game library folders are configurable.

```powershell
git clone https://github.com/NinoCh04/GameWallpaper.git
cd GameWallpaper
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe build_icon.py
.\.venv\Scripts\python.exe launcher.py
```

For changes not yet merged into main, use the branch specified in the relevant pull request.

### Change the interface language

Open **Settings → Language** (Italian: **Impostazioni → Lingua**) and choose a language.
The change is applied immediately, including the settings window, and is saved automatically.
No restart is required; the selected game, search, preview, monitor and background operations stay intact.

- **English** is the default for new installations and older configurations without a language preference. **System language** is optional and follows the operating system UI language at startup; unsupported languages fall back to English. Previously saved language choices remain unchanged.
- **English and Italian** have complete application catalogs.
- **French, German, Spanish, Brazilian Portuguese and Simplified Chinese** are preview translations. Missing messages use English, including the AI wallpaper prompt where not yet translated.

Native system dialogs may still use the Windows language, and Steam game names/content are not translated.

#### Contribute a translation

Catalogs are UTF-8 JSON files under [`locales/`](locales/). Copy `en.json` to a new BCP-47 filename (for example `nl.json` or `es-MX.json`), set its native `name`, and translate the values in `messages`. Keep the Italian source keys and format placeholders such as `{v0}` and `{v1:,}` unchanged. Delete untranslated entries rather than copying English values. The language is discovered automatically on the next launch, and incomplete catalogs are labeled as previews. Regional codes use the closest available catalog (for example `en-GB` uses `en`), then English for missing messages. Run the tests before submitting a translation.

### Initial setup

On the first launch, **Set up wallpapers** detects compatible, ready wallpaper backends and lists their available displays. Choose a monitor and confirm **Get started** (a single available display is preselected). Nothing is installed or started automatically, existing selections are kept, and the same setup can be reopened from the main window. On Windows, native wallpaper requires Picture mode; external managers must already be running with a restorable wallpaper. The manual Settings workflow below remains available.

1. Launch GameWallpaper and open **Settings**.
2. Select **Windows native (static images)**, **Wallpaper Engine (optional)** or **Lively Wallpaper (experimental)** under **Wallpaper backend**.
3. For Windows native, exit Wallpaper Engine and Lively completely and set Windows Personalization > Background to Picture (not Spotlight, slideshow or solid color) and avoid Span in the fit options. Choose the target display by size and desktop coordinates; no display is selected automatically. For Wallpaper Engine, close Lively, start Wallpaper Engine manually, set a valid wallpaper in that app and select its monitor index (which may differ from Windows display numbering).
4. Select the target monitor for the chosen backend, then click **Apply**. Assign a wallpaper to a game, or leave automatic cover artwork enabled.
5. Start and close the game to verify switching and restoration; check that other monitors remain unchanged.

#### Switching wallpaper software

1. Close any running game and let GameWallpaper restore the previous wallpaper before switching.
2. Close the previous wallpaper engine completely; run only the new wallpaper engine (if using Wallpaper Engine or Lively).
3. Open **Settings** and select the new **Wallpaper backend**.
4. Select the display you want GameWallpaper to manage in the **Target monitor** menu. Each backend uses its own monitor identity, so the monitor selection must be checked again.
5. Click **Apply** next to the monitor menu and confirm the change when prompted.
6. Reopen Settings to confirm the backend and monitor were saved, then launch a game to test.

Selecting a different backend in the menu alone does not save it. If you close Settings without clicking Apply, the previous backend and monitor are retained. No application restart is required after a successful Apply. If Apply is disabled, verify that the new engine is running (where required) and a supported monitor is available.

GameWallpaper does not start Wallpaper Engine automatically. If you close its player, wallpaper changes and restoration wait until you start it manually. GameWallpaper keeps the selected backend until you explicitly change it in Settings.

New configurations default to Windows native, with no monitor selected. Existing configurations retain Wallpaper Engine and their previous index until the user explicitly changes the backend. The three backend monitor identifiers are stored separately. Existing animated wallpapers and Workshop associations are preserved but not applied using the native backend.

The native backend uses the documented Windows IDesktopWallpaper COM interface and does not change global wallpaper positioning, registry settings or other monitor selections. It currently manages one selected monitor at a time; JPEG, PNG, BMP and WebP are supported (WebP is converted to a persistent PNG). Artwork generation supports both portrait and landscape monitors, including ultrawide formats. Existing manually assigned wallpapers are preserved. It refuses to modify unsupported, unknown or shared/span background modes; Windows 11 may require setting Picture explicitly. The current Spotlight/background-type check is conservative and uses a read-only implementation-specific Windows registry value. A disconnected device does not fall back to another display. If a monitor disconnects during a game, reconnect it before restoring or switching backends. If the wallpaper is changed externally, the app avoids overwriting that new choice.

For normal game exit, backend change or app exit, the native backend attempts to restore the original static image if it still controls the current wallpaper. A private copy is saved under `%LOCALAPPDATA%\GameWallpaper\native-wallpaper` before applying an image and retained if the original file changes or restoration is uncertain. After a crash or forced termination, automatic recovery is not yet implemented; you can select the saved original image manually in Windows Personalization. Do not remove a backup or converted file while Windows still uses it.

Closing the window hides it in the system tray. Choose **Exit** from the tray icon menu to stop monitoring and restore the previous wallpaper.

## Game libraries

- **Steam:** reads installed-game manifests and library folders, preserving existing numeric AppIDs and wallpaper associations. Locates Steam through its registry entry or standard paths.
- **Epic Games:** reads installed title manifests from `%ProgramData%/Epic/EpicGamesLauncher/Data/Manifests`. Incomplete installs and non-launchable manifest entries are skipped. Also checks Windows uninstall entries with the EpicGames- prefix (including per-user registrations) so games without a manifest can be found.
- **GOG:** reads installed-game registrations and uninstall entries with a numeric GOG game ID in the Windows registry (32-bit and 64-bit views, machine and user). Additional folders can also be scanned for local GOG game metadata.
- **Ubisoft Connect:** reads registered Ubisoft installation IDs and matches the corresponding Uplay uninstall entries.
- **EA app / Origin:** checks game-specific registry entries and local installer metadata in standard or selected folders.
- **Battle.net:** checks Blizzard uninstall registrations and game build metadata in standard or selected folders.
- **Xbox / PC Game Pass:** reads local GDK MicrosoftGame.config files in XboxGames folders, additional roots identified by supported `.GamingRoot` markers on fixed/removable drives, and selected Xbox installation folders. Automatic discovery also checks current-user registered AppX packages with accessible, matching GDK metadata, without elevation. Older UWP games or protected installations with inaccessible manifests, cloud gaming and titles delegated to another launcher may not be detected by this adapter.
- **Independent games:** add any accessible Windows game executable explicitly, using a local path and display name.

### Configure paths and refresh

1. Open **Settings → Manage libraries**.
2. Select a platform in the dropdown and leave **Automatic discovery** enabled unless you want to use only your additional folders.
3. Choose **Add folder** to select a library directory or an individual game directory. Remove unwanted entries with **Remove folder**.
4. To add an independent or unrecognized title, select **Independent games**, click **Add game**, choose its executable and enter a name.
5. Choose **Save and refresh libraries**. The settings are saved per user, and the list refreshes without restarting. Use **Refresh libraries** in the sidebar after installing a game. Select a specific platform or All libraries to filter the list.

For Steam, choose the library root containing the steamapps folder (or steamapps itself). For Epic/GOG/Ubisoft/EA/Battle.net, the fallback scan checks the selected folder and its immediate subfolders only. A candidate without reliable metadata must have exactly one recognizable top-level game executable after common installers and crash handlers are excluded. For a game with deeper or ambiguous executable layouts, select its executable's parent folder; for complex layouts use Independent games and select the exact executable instead. Xbox folder discovery requires GDK metadata rather than guessing executables. No whole-disk recursive scan is performed and nothing in a game folder is executed by discovery.

GameWallpaper matches running executable paths to registered game directories (or the exact executable for fallback-only games). Store metadata takes precedence over custom folders to avoid duplicates. IDs for registry-free games depend on their folder path; moving one or changing from a registry fallback to a different store identifier may require reassigning its wallpaper. Refreshing does not erase stored associations. No store accounts, credentials or owned-but-uninstalled libraries are requested. A title delegated to another launcher may appear under that launcher, rather than the store where it was purchased. If discovery finds the same installation in multiple stores, the assigned wallpaper can match either detected entry. Different titles sharing a directory and some helper processes can be ambiguous; detection still needs real-launcher testing.

Cover artwork is retrieved automatically across libraries where available. GameWallpaper reuses validated cached images and local artwork, queries the public Epic storefront for Epic titles, and can search the Steam catalog by an unambiguous normalized title for non-Steam games. Store-qualified IDs are never treated as Steam AppIDs. Artwork lookup requires no additional API key, but catalog availability and matching are not guaranteed. Choose **Import cover** to save a local JPG, PNG or WebP to the application cache when automatic lookup is unavailable or unsuitable. Then use **Use cover**, or open ChatGPT/Gemini with that reference. You can also assign a ready-made wallpaper with **Choose local file**. Importing a new cover does not replace the associated wallpaper until you explicitly apply it (or automatic artwork is enabled and no wallpaper exists).

Library discovery reports per-platform counts, sources, skipped records and warnings in the activity log (Settings → Diagnostics). For a read-only diagnostic report, run `.\\.venv\\Scripts\\python.exe -m scripts.validate_discovery` from the source checkout. The default report omits game titles, IDs and installation paths. See [discovery validation](docs/DISCOVERY_VALIDATION.md).

### Lively Wallpaper (experimental)

Lively 2.2.1.0 installer integration is experimental and needs live Windows testing. Install and start [Lively Wallpaper](https://github.com/lively-community/lively/releases) yourself, close Wallpaper Engine, select independent wallpaper per monitor in Lively and assign the target monitor an existing wallpaper saved in its library. Select the Lively backend and the target display in GameWallpaper. The Microsoft Store variant is not enabled for automatic switching yet. The read-only probe `.\.venv\Scripts\python.exe -m scripts.validate_lively` also detects Store metadata.

GameWallpaper uses Lively's documented [command-line controls](https://github.com/lively-community/lively/wiki/Command-Line-Controls) and checks the current monitor identities against the saved layout before any command. The source project reference is retained for restoration, including supported existing animated projects. Game media can be JPEG, PNG, BMP, WebP, MP4, WebM or GIF; executable, web and Wallpaper Engine projects cannot be assigned directly through this backend. Media is copied into its own content-addressed GameWallpaper project in Lively's configured library (persistent, not automatically deleted); files can be removed in Lively when no longer needed. No Lively executable or library is bundled.

Switching is asynchronous and requires confirmation in Lively's saved layout. GameWallpaper never makes global layout changes or intentionally selects another display. If the monitor mapping, another screen's wallpaper, Lively process or layout changes, it stops sending commands rather than guessing; restore the original manually if necessary. After an interrupted session, the local state directory contains `lively-recovery.json` with the original project path. Manually restore it in Lively, exit GameWallpaper and delete that recovery file only after verifying the original is restored. On normal confirmed restoration the file is removed automatically. The CLI has no atomic per-device command or public readback API; concurrent external layout changes and hot-plug during a command cannot be made atomic. Do not change the Lively layout during automatic switching.

## Cover artwork

Game icons are cached separately from reference covers and generated wallpapers. The app can use local game artwork (including Xbox GDK logos), validated cover art or an unambiguous executable icon, with a generic icon as a fallback.

**Use cover** fits a cover image to the monitor without AI. The automatic option performs the same preparation when no wallpaper is assigned. Automatic resolution uses the selected native or Lively monitor when available. With Wallpaper Engine (whose monitor index is independent), it uses a sole display or a sole portrait display, otherwise falls back to 1080 × 1920. Choose the actual monitor resolution or a preset in Settings; generated artwork is cached separately by resolution. The visual resolution picker displays proportional monitor illustrations with their artwork resolution and aspect ratio. It includes automatic, detected and preset resolutions, plus an explicitly validated custom resolution. The illustrations show pixel proportions, not physical monitor size in inches; selecting a card does not change Windows display settings. Supported sizes have sides from 320 to 8192 pixels, at most 16 megapixels and a maximum aspect ratio of 4:1 (or 1:4). GameWallpaper still manages one monitor at a time.

| Mode | Behavior |
| --- | --- |
| Fill screen (crop, default) | Crops the image without stretching or borders. |
| Full image (blurred background) | Preserves the full composition and fills the remaining space with a blurred background. |

Prepared images are JPEGs, cached separately by fit mode and resolution. Changing these settings may update previously assigned standard fitted artwork, but not imported, retouched, or legacy locally generated wallpapers.

## Online image generation: ChatGPT and Gemini

Available for selected games regardless of the cover fit mode. Works with ChatGPT and Gemini accounts subject to their plan limits and image-generation availability. No API key or local AI models are required.

1. Select a game and click **ChatGPT** or **Gemini** under **Generate with online AI**. Your default browser opens and the prompt, including your configured orientation, aspect ratio and resolution, is copied to the clipboard.
2. Paste the prompt into the chat without sending it. Drag the cover thumbnail from GameWallpaper into the chat, or click **Copy cover (image)** and paste it with Ctrl+V. Then send the request. Dragging attaches the original file, not the thumbnail. If the browser does not accept clipboard images, use **Copy path** in the browser's file picker. You can change the cover or copy the prompt again at any time.
3. Download the generated image. GameWallpaper detects new image files in the Windows Downloads folder, which can be changed. You can also drop a local image onto the preview, choose it manually, or click **Paste image** (Ctrl+V in the window) after copying the image from the browser.
4. Review the preview and click **Assign wallpaper**. If several images were downloaded, select the desired result from the list. Cancelling leaves the current wallpaper unchanged.

Download monitoring runs only while the generation dialog is open, ignores unchanged pre-existing files, and waits for two stable checks before offering a new download. It cannot determine whether a file came from the selected provider: approval is always explicit. Your browser handles login, submission, and generation; GameWallpaper does not access provider accounts, cookies, or APIs. Images are sent to the provider only when you attach them yourself.

The preview shows the actual result at the configured resolution. If the aspect ratio differs, the app indicates this and applies a center crop without blurring or distortion. The approved image is saved as a separate PNG in `%LOCALAPPDATA%\GameWallpaper\wallpapers`, preserving the original download and the previous wallpaper association. Automatic cover preparation is paused while this dialog is open.

### Image-generation refusals

ChatGPT may decline to generate or adapt certain game artwork because of its content policies. Gemini is also available as an alternative image-generation provider for requests permitted by its own policies. Results and availability may differ between providers; neither is guaranteed to generate every image. If a request is not permitted, choose a suitable alternative reference image or assign a local wallpaper instead.

## Workshop and manual wallpapers

- **Choose local file** assigns a static image, or a compatible Wallpaper Engine project when that backend is selected.
- **Search Workshop** is available with Wallpaper Engine and allows searching through the Steam Web API. Obtain a key from [Steam](https://steamcommunity.com/dev/apikey). The key can be stored in Windows Credential Manager on request; never share it or commit it to the repository.
- Workshop filters rely on available tags. Resolution and relevance must be verified manually. After downloading an item through Steam/Wallpaper Engine, you can assign it to a game.
- **Remove association** preserves the file and pauses automatic artwork for that game. **Re-enable automatic artwork** resumes it.

**Retouch wallpaper** is a local, non-generative editor for small repairs on static images. It saves a copy without changing the original. **Restore previous wallpaper** restores the previous association if its file still exists.

## Windows build and updates

Exit GameWallpaper completely from the system tray. After setting up the virtual environment:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\build_windows.ps1 -DesktopShortcut
```

The execution policy applies only to the current PowerShell session. The script installs dependencies, runs tests, generates the icon, builds the application with PyInstaller at `dist\GameWallpaper\GameWallpaper.exe`, checks the packaged application, removes unneeded Qt components, and writes license texts, runtime/build inventories and native file lists to `dist\GameWallpaper`. Private CI audits the exact build dependency versions with pip-audit and retains the JSON report. It also checks separately loaded Qt libraries using a disposable modified copy of the bundle, and collects SHA-256-verified upstream Qt source archives and notices. This probe does not establish compatibility with arbitrary rebuilt Qt libraries. Known vulnerabilities fail the audit; a build artifact is a private candidate, not an approved release. Keep all files in that folder together. Review the inventory and the [third-party redistribution notes](THIRD_PARTY_NOTICES.md) before redistributing a binary.

To update, run `git pull` on the branch you use and rebuild. If automatic startup pointed to the source version, disable and re-enable it from the EXE version.

### Distribution and Qt replacement

The Windows build is not yet a public release. The source-candidate CI artifact
contains the reviewed upstream Qt/PySide6 sources and application source for
the same commit; retain the final matching sources and build instructions
under the distributor's control before public distribution. The CI artifact
expires and is not itself a public source offer. See [RELEASE_COMPLIANCE.md](RELEASE_COMPLIANCE.md)
for the remaining gates, the rebuild/replacement procedure and version evidence.

## Data, privacy, and migration

Application data is stored in `%LOCALAPPDATA%\GameWallpaper`. Existing settings are read without changing wallpaper associations or history; obsolete local-model settings are ignored. Legacy FLUX fit mode is converted to Fill screen for future Steam artwork preparation only. No existing wallpaper files or downloaded models are automatically deleted.

Local AI generation, the FLUX/SDXL worker, Real-ESRGAN, and OCR diagnostics have been removed. PyTorch, CUDA, and AI model downloads are no longer required. Previously downloaded environments and model weights are not part of the application and remain on disk until you choose to remove them. Do not delete the `artwork` and `wallpapers` folders: they contain assigned images.

Steam credentials remain in Windows Credential Manager if you choose to save them. GameWallpaper does not read ChatGPT or Gemini credentials.

## Troubleshooting

- **Build WinError 5 / access denied:** exit from the tray and check that GameWallpaper is no longer running.
- **Wallpaper does not change:** verify the monitor, Wallpaper Engine, the initial wallpaper, and game detection. Open the activity log from Settings.
- **A game is missing:** click Refresh libraries, then open Settings → Manage libraries and add the corresponding library or game folder. Make sure installation is complete and the correct store is selected. See [library discovery details](docs/GAME_LIBRARIES.md).
- **No cover available:** allow automatic artwork lookup to finish. Check your connection if online lookup is unavailable, or use Import cover or select a local wallpaper file. A generic icon may appear when neither validated artwork nor a usable local icon is available.
- **Old icon after updating:** recreate the shortcut or unpin and re-pin GameWallpaper to the taskbar.
- **Some text remains in English:** preview translations fall back to English for missing entries. Windows dialogs and Steam content may retain their original language.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Before a release, also verify the Windows launch and build, switching and restoring wallpapers with two games, tray behavior, monitor selection, Workshop, both online providers, and switching between Italian and English.

## AI-Assisted Development

GameWallpaper was developed with extensive assistance from artificial intelligence tools, primarily ChatGPT.

AI was used throughout the development process for software implementation, debugging, refactoring, testing, documentation, and interface design.

Human involvement included defining project requirements, establishing functional goals, making architectural decisions, reviewing implementations, and testing the application.

We believe in being transparent about the role of AI in software development. This project does not claim to be entirely human-written or independently security-audited. Contributions, reviews, and feedback are welcome.

## License

GameWallpaper's own source code is licensed under the [MIT License](LICENSE).
Third-party libraries remain subject to their own licenses. See [Third-party dependencies](THIRD_PARTY_NOTICES.md) for links and distribution considerations. Game artwork, Steam, Epic Games, GOG, Wallpaper Engine, ChatGPT and Gemini are not covered by this license. GameWallpaper is an independent project and is not affiliated with these services.
