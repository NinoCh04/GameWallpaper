# GameWallpaper

GameWallpaper automatically changes the wallpaper on a selected monitor when you start a game and restores the previous wallpaper when the game closes. It supports portrait, landscape, square and ultrawide displays, discovers installed games across multiple launchers, and lets you assign matching artwork or your own wallpapers.

## Download

| Platform | Version | Download |
| --- | --- | --- |
| Windows 10 / 11 (x64) | [1.0.0 — Stable](https://github.com/NinoCh04/GameWallpaper/releases/tag/v1.0.0) | [Windows ZIP](https://github.com/NinoCh04/GameWallpaper/releases/download/v1.0.0/GameWallpaper-1.0.0-windows.zip) |
| Linux (x86_64) | [1.1.0-beta.1 — Beta](https://github.com/NinoCh04/GameWallpaper/releases/tag/v1.1.0-beta.1) | [Linux AppImage](https://github.com/NinoCh04/GameWallpaper/releases/download/v1.1.0-beta.1/GameWallpaper-1.1.0-beta.1-x86_64.AppImage) |

Windows is the stable release. Linux is an opt-in beta, with desktop-specific compatibility and limitations described below. macOS is not supported. Full release notes, checksums and corresponding-source archives are available on each release page. See [SECURITY.md](SECURITY.md) for Windows advisories and the Linux beta release notes for Linux-specific dependency risks.

<details><summary>Real-world gaming setup</summary>

<img src="docs/images/setup.webp" alt="Real gaming setup with ultrawide and portrait monitors">

</details>

## See GameWallpaper in action

Launch a game, enjoy a matching wallpaper on your selected monitor, and return to your previous wallpaper when the game closes.

| Before — desktop idle | After — Hades II running |
| :---: | :---: |
| ![Desktop with its original wallpaper](docs/images/desktop-idle.webp) | ![Hades II running with a matching portrait wallpaper](docs/images/hades-2-active.webp) |

### Live demonstration

<p align="center"><img src="docs/images/demo.gif" alt="Recorded demonstration of automatic wallpaper switching and restoration" width="720"></p>

## Interface overview

The screenshots and live demonstration show the Windows version; the Linux beta shares the interface but offers different wallpaper backends and launcher options.

Browse detected games, preview artwork and manage wallpaper associations from a single interface.

![GameWallpaper main interface](docs/images/main-interface.webp)

### Game libraries and display formats

<table><tr><td width="30%" valign="top"><b>Multiple game libraries</b><p>Filter installed games by launcher or add independent titles.</p><img src="docs/images/supported-libraries.webp" alt="Supported game libraries"></td><td width="70%" valign="top"><b>Flexible artwork resolutions</b><p>Choose automatic, preset or custom resolutions for portrait, landscape and other display formats.</p><img src="docs/images/artwork-resolution.webp" alt="Visual artwork resolution picker"></td></tr></table>

### Wallpaper backends (Windows screenshots)

On Windows, choose native static wallpapers, optional Wallpaper Engine integration, or experimental Lively Wallpaper support. On Linux, use the compatible backend for your desktop session. GameWallpaper manages one selected monitor at a time.

![Wallpaper backend options](docs/images/wallpaper-backends.webp)

<details><summary>View application settings</summary>

<img src="docs/images/settings.webp" alt="GameWallpaper settings">

</details>

## Features

- Unified game library with platform-specific store adapters, manually registered independent games, a platform filter, cached cover art and search by title or store.
- Automatic wallpaper switching and background monitoring.
- Browser-assisted image generation with ChatGPT or Gemini, localized prompts for the chosen display resolution, and preview/import. No built-in AI service or API key is required.
- Conventional cover fitting, without local AI models.
- Local files, wallpaper restoration, and small manual retouches; Steam Workshop integration with Wallpaper Engine on Windows.
- Native Windows static wallpapers, optional Wallpaper Engine integration and experimental Lively Wallpaper support; Linux static wallpaper backends for compatible desktops.
- Activity logging, single-instance protection and optional startup at login (subject to desktop support on Linux).
- Visual monitor-resolution picker with automatic, detected, preset and custom sizes; one target monitor at a time.
- Immediate language switching, English by default, Italian, and five preview translations. Optional system-language detection.
- Optional development support via GitHub Sponsors and Ko-fi (no paid features or payments inside the app).

## Platform comparison

| Feature | Windows 1.0.0 | Linux 1.1.0-beta.1 |
| --- | --- | --- |
| Automatic wallpaper switching and restoration | Supported | Beta; compatible desktop required |
| Portrait, landscape, square and ultrawide displays | Supported | Supported in beta; desktop restrictions apply |
| Browser-assisted ChatGPT / Gemini artwork, local images and retouching | Supported | Available in beta |
| Game discovery | Steam, Epic, GOG, Ubisoft, EA, Battle.net, Xbox PC Game Pass, independent games | Steam/Proton, Heroic/Legendary, EA, Ubisoft, Lutris, experimental Amazon/Battle.net/Bottles, independent games |
| Wallpaper Engine, Lively Wallpaper and Workshop | Available with compatible Windows backends | Not supported |
| Linux native / Wayland static wallpapers | Not applicable | Available with compatible backend |
| Responsive layout for tiling windows | — | Available |
| Startup at login | Supported | Optional XDG autostart, if honored by the desktop session |

## Support development

GameWallpaper is free, and supporting development is entirely optional. If you would like to support ongoing development, you can contribute through:

- [GitHub Sponsors](https://github.com/sponsors/NinoCh04)
- [Ko-fi](https://ko-fi.com/anch04) — also accessible from **Settings → Support development**.

All features remain available without contributing. Contributions are handled by the external providers, not by GameWallpaper.

No sponsorship account or payment is required to use GameWallpaper.

## Installation

### Windows executable

Download the [Windows ZIP](https://github.com/NinoCh04/GameWallpaper/releases/download/v1.0.0/GameWallpaper-1.0.0-windows.zip) from this repository's Releases page. Extract the entire ZIP into a folder of your choice and run `GameWallpaper.exe`. Keep all files together, including `_internal` and the accompanying notices.

**Windows runtime requirement:** Windows 10 or 11 (64-bit) with the latest compatible Microsoft Visual C++ v14 Redistributable (x64) installed. Download it from [Microsoft's official download page](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/). The Windows release requires the external Microsoft runtime; it does not include Microsoft's runtime installer. If it fails to start with a missing-runtime error, install or repair the official x64 package and try again. A packaged executable does not require a separate Python or Git installation.

### Linux AppImage (beta)

1. Download [GameWallpaper-1.1.0-beta.1-x86_64.AppImage](https://github.com/NinoCh04/GameWallpaper/releases/download/v1.1.0-beta.1/GameWallpaper-1.1.0-beta.1-x86_64.AppImage).
2. In a terminal opened in the download directory, make it executable and launch it:

```bash
chmod +x GameWallpaper-1.1.0-beta.1-x86_64.AppImage
./GameWallpaper-1.1.0-beta.1-x86_64.AppImage
```

If FUSE is unavailable, try:

```bash
./GameWallpaper-1.1.0-beta.1-x86_64.AppImage --appimage-extract-and-run
```

A separate Python or Git installation is not required for the AppImage. A compatible x86_64 Linux host and the appropriate desktop services or optional wallpaper tools are still required.

#### Linux initial setup

1. Open GameWallpaper and choose **Set up wallpapers**. The app detects compatible, ready backends and connected displays.
2. Select your monitor (a sole available monitor is preselected) and confirm **Get started**.
3. If no backend is ready, open **Compatibility and dependencies** and follow the guidance for your distribution. For example, compatible Wayland sessions may require a separately installed `swaybg`. The app does not install packages or start competing wallpaper services automatically.
4. Choose a game and assign artwork or a local static image. Launch the game to change the selected wallpaper; close the game to restore the previous background.

Optional **Start at login in the background** uses per-user XDG autostart. Keep the AppImage at its original path if you enable this option.

#### Linux desktop compatibility

Compatibility depends on the desktop environment and session, not just the distribution.

| Desktop / session | Backend | Status and limitations |
| --- | --- | --- |
| Omarchy / Hyprland (Wayland) | swaybg | Hands-on tested during development, including a development AppImage |
| Other compatible Wayland compositors | swaybg or awww | Experimental; compositor layering or a compatible running daemon required |
| KDE Plasma (Wayland / X11) | Plasma D-Bus | Experimental; one selected output, current activity, unambiguous display geometry |
| GNOME (Wayland / X11) | GSettings | Experimental; only one connected monitor is supported |
| Xfce (X11) | xfconf-query | Experimental; single-workspace, non-spanning background mode |
| Other X11 desktops | — | Automatic switching not supported |

Linux currently supports static wallpapers only. Wallpaper Engine, Lively Wallpaper and their animated projects are not Linux backends. When safe restoration cannot be confirmed, automatic switching may pause rather than overwrite an unrelated wallpaper. Real multi-desktop testing is incomplete; the final published candidate has not undergone a fresh interactive desktop test. The Linux release includes documented residual security and source-provenance limitations.

#### Linux game libraries

| Store / launcher | Linux beta status |
| --- | --- |
| Steam (native / Proton) | Tested game discovery and Proton switching |
| Epic Games via Heroic / Legendary | Heroic tested; other configurations experimental |
| GOG via Heroic | Tested |
| EA app and Ubisoft Connect via registered Lutris Wine prefixes | Tested with individual games |
| Lutris | Implemented; selected local installations tested |
| Amazon Games via Heroic/Nile | Experimental; real launcher validation pending |
| Battle.net via Wine | Experimental; synthetic tests only |
| Bottles gaming programs | Experimental; real launcher validation pending |
| Independent games | Manual executable registration |
| Xbox PC Game Pass | Not supported on Linux |

Discovery reads existing local installation metadata rather than store accounts. Native and conventional Flatpak metadata paths are supported where applicable; not all launcher versions or unusual Wine prefixes have been verified. See the [Linux technical guide at the beta tag](https://github.com/NinoCh04/GameWallpaper/blob/v1.1.0-beta.1/docs/LINUX_SUPPORT.md) for backend dependencies, customization, recovery and diagnostics. That guide documents the development implementation; the published [beta release notes](https://github.com/NinoCh04/GameWallpaper/releases/tag/v1.1.0-beta.1) are authoritative for distribution status, corresponding sources and current release limitations.

### Run from source (Windows)

The default branch contains the stable Windows source. For the Linux beta, check out the [v1.1.0-beta.1 tag](https://github.com/NinoCh04/GameWallpaper/tree/v1.1.0-beta.1) and follow its Linux technical guide.

Requirements: Windows 10 or 11 (64-bit), Git and Python 3.14 (3.14.11 is used in CI). Steam is only required to discover installed Steam games and use Steam features; the app can start without either Steam or Wallpaper Engine. All library discovery is local and does not require account sign-in. Wallpaper Engine is optional for static images and required for its animated wallpapers and Workshop scenes. Steam is located using its registry entry or standard installation paths; Wallpaper Engine is located through Steam's installed app manifest (app ID 431960) across the registered Steam installation, its library folders, and configured additional Steam libraries. A conventional installation folder is accepted as a fallback if the manifest is missing. Ambiguous multiple installations are not selected automatically. Additional game library folders are configurable.

Clone this repository using **Code → Clone**, then open PowerShell in its directory.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe build_icon.py
.\.venv\Scripts\python.exe launcher.py
```

### Change the interface language

Open **Settings → Language** (Italian: **Impostazioni → Lingua**) and choose a language.
The change is applied immediately, including the settings window, and is saved automatically.
No restart is required; the selected game, search, preview, monitor and background operations stay intact.

- **English** is the default. **System language** is optional and follows the operating system UI language at startup; unsupported languages fall back to English.
- **English and Italian** have complete application catalogs.
- **French, German, Spanish, Brazilian Portuguese and Simplified Chinese** are preview translations. Missing messages use English, including the AI wallpaper prompt where not yet translated.

Native system dialogs may still use the system language, and Steam game names/content are not translated.

#### Contribute a translation

Catalogs are UTF-8 JSON files under [`locales/`](locales/). Copy `en.json` to a new BCP-47 filename (for example `nl.json` or `es-MX.json`), set its native `name`, and translate the values in `messages`. Keep the Italian source keys and format placeholders such as `{v0}` and `{v1:,}` unchanged. Delete untranslated entries rather than copying English values. The language is discovered automatically on the next launch, and incomplete catalogs are labeled as previews. Regional codes use the closest available catalog (for example `en-GB` uses `en`), then English for missing messages. Run the tests before submitting a translation.

### Initial setup (Windows)

1. Launch GameWallpaper and open **Settings**.
2. Select **Windows native (static images)**, **Wallpaper Engine (optional)** or **Lively Wallpaper (experimental)** under **Wallpaper backend**.
3. Prepare the selected backend:
   - **Windows native:** exit Wallpaper Engine and Lively completely. Set Windows Personalization → Background to Picture (not Spotlight, slideshow or solid color) and avoid Span. Choose the target display by size and desktop coordinates.
   - **Wallpaper Engine:** close Lively, start Wallpaper Engine manually and set a valid wallpaper. Choose its monitor index, which may differ from Windows display numbering.
   - **Lively Wallpaper:** close Wallpaper Engine, start the installer version of Lively, enable independent wallpapers per monitor and assign an existing library wallpaper to the target display.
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

The default backend is Windows native, with no monitor selected. Choose a backend and target monitor in Settings. Each backend stores its monitor selection separately. Animated Wallpaper Engine wallpapers and Workshop associations are preserved but cannot be applied through the Windows native backend.

The native backend uses the documented Windows IDesktopWallpaper COM interface and does not change global wallpaper positioning, registry settings or other monitor selections. It currently manages one selected monitor at a time; JPEG, PNG, BMP and WebP are supported (WebP is converted to a persistent PNG). Artwork generation supports both portrait and landscape monitors, including ultrawide formats. Existing manually assigned wallpapers are preserved. It refuses to modify unsupported, unknown or shared/span background modes; Windows 11 may require setting Picture explicitly. The current Spotlight/background-type check is conservative and uses a read-only implementation-specific Windows registry value. A disconnected device does not fall back to another display. If a monitor disconnects during a game, reconnect it before restoring or switching backends. If the wallpaper is changed externally, the app avoids overwriting that new choice.

For normal game exit, backend change or app exit, the native backend attempts to restore the original static image if it still controls the current wallpaper. A private copy is saved under `%LOCALAPPDATA%\GameWallpaper\native-wallpaper` before applying an image and retained if the original file changes or restoration is uncertain. After a crash or forced termination, automatic recovery is not yet implemented; you can select the saved original image manually in Windows Personalization. Do not remove a backup or converted file while Windows still uses it.

Closing the window hides it in the system tray. Choose **Exit** from the tray icon menu to stop monitoring and restore the previous wallpaper.

## Game libraries (Windows)

For Linux, see [Linux game libraries](#linux-game-libraries) above.

- **Steam:** reads installed-game manifests and library folders, using numeric AppIDs to identify games and retain wallpaper associations. Locates Steam through its registry entry or standard paths.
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

Library discovery reports per-platform counts, sources, skipped records and warnings in the activity log (Settings → Diagnostics). For a read-only diagnostic report, run `.\.venv\Scripts\python.exe -m scripts.validate_discovery` from the source checkout. The default report omits game titles, IDs and installation paths. See [discovery validation](docs/DISCOVERY_VALIDATION.md).

### Lively Wallpaper (experimental)

The Lively 2.2.1.0 installer integration is experimental. Switching and restoring wallpapers, including switching back to Wallpaper Engine, have been tested on a Windows multi-monitor PC. Other installations and monitor configurations still need validation. Install and start [Lively Wallpaper](https://github.com/lively-community/lively/releases) yourself, close Wallpaper Engine, select independent wallpaper per monitor in Lively and assign the target monitor an existing wallpaper saved in its library. Select the Lively backend and the target display in GameWallpaper. The Microsoft Store variant is not enabled for automatic switching yet. The read-only probe `.\.venv\Scripts\python.exe -m scripts.validate_lively` also detects Store metadata.

GameWallpaper uses Lively's documented [command-line controls](https://github.com/lively-community/lively/wiki/Command-Line-Controls) and checks the current monitor identities against the saved layout before any command. The source project reference is retained for restoration, including supported existing animated projects. Game media can be JPEG, PNG, BMP, WebP, MP4, WebM or GIF; executable, web and Wallpaper Engine projects cannot be assigned directly through this backend. Media is copied into its own content-addressed GameWallpaper project in Lively's configured library (persistent, not automatically deleted); files can be removed in Lively when no longer needed. No Lively executable or library is bundled.

Switching is asynchronous and requires confirmation in Lively's saved layout. GameWallpaper never makes global layout changes or intentionally selects another display. If the monitor mapping, another screen's wallpaper, Lively process or layout changes, it stops sending commands rather than guessing; restore the original manually if necessary. After an interrupted session, the local state directory contains `lively-recovery.json` with the original project path. Manually restore it in Lively, exit GameWallpaper and delete that recovery file only after verifying the original is restored. On normal confirmed restoration the file is removed automatically. The CLI has no atomic per-device command or public readback API; concurrent external layout changes and hot-plug during a command cannot be made atomic. Do not change the Lively layout during automatic switching.

## Cover artwork

Game icons are cached separately from reference covers and generated wallpapers. The app can use local game artwork (including Xbox GDK logos), validated cover art or an unambiguous executable icon, with a generic icon as a fallback.

**Use cover** fits a cover image to the monitor without AI. The automatic option performs the same preparation when no wallpaper is assigned. Automatic resolution uses the selected native or Lively monitor when available. With Wallpaper Engine (whose monitor index is independent), it uses a sole display or a sole portrait display, otherwise falls back to 1080 × 1920. Choose the actual monitor resolution or a preset in Settings; generated artwork is cached separately by resolution. The visual resolution picker displays proportional monitor illustrations with their artwork resolution and aspect ratio. It includes automatic, detected and preset resolutions, plus an explicitly validated custom resolution. The illustrations show pixel proportions, not physical monitor size in inches; selecting a card does not change Windows display settings. Supported sizes have sides from 320 to 8192 pixels, at most 16 megapixels and a maximum aspect ratio of 4:1 (or 1:4). GameWallpaper still manages one monitor at a time.

| Mode | Behavior |
| --- | --- |
| Fill screen (crop, default) | Crops the image without stretching or borders. |
| Full image (blurred background) | Preserves the full composition and fills the remaining space with a blurred background. |

Prepared images are JPEGs, cached separately by fit mode and resolution. Changing these settings may update previously assigned standard fitted artwork, but not imported or retouched wallpapers.

## Online image generation: ChatGPT and Gemini

Available for selected games regardless of the cover fit mode. Works with ChatGPT and Gemini accounts subject to their plan limits and image-generation availability. No API key or local AI models are required.

1. Select a game and click **ChatGPT** or **Gemini** under **Generate with online AI**. Your default browser opens and the prompt, including your configured orientation, aspect ratio and resolution, is copied to the clipboard.
2. Paste the prompt into the chat without sending it. Drag the cover thumbnail from GameWallpaper into the chat, or click **Copy cover (image)** and paste it with Ctrl+V. Then send the request. Dragging attaches the original file, not the thumbnail. If the browser does not accept clipboard images, use **Copy path** in the browser's file picker. You can change the cover or copy the prompt again at any time.
3. Download the generated image. GameWallpaper detects new image files in the configured Downloads folder, which can be changed. You can also drop a local image onto the preview, choose it manually, or click **Paste image** (Ctrl+V in the window) after copying the image from the browser.
4. Review the preview and click **Assign wallpaper**. If several images were downloaded, select the desired result from the list. Cancelling leaves the current wallpaper unchanged.

Download monitoring runs only while the generation dialog is open, ignores unchanged pre-existing files, and waits for two stable checks before offering a new download. It cannot determine whether a file came from the selected provider: approval is always explicit. Your browser handles login, submission, and generation; GameWallpaper does not access provider accounts, cookies, or APIs. Images are sent to the provider only when you attach them yourself.

The preview shows the actual result at the configured resolution. If the aspect ratio differs, the app indicates this and applies a center crop without blurring or distortion. The approved image is saved as a separate PNG in the application data's `wallpapers` folder, preserving the original download and the previous wallpaper association. Automatic cover preparation is paused while this dialog is open.

### Image-generation refusals

ChatGPT may decline to generate or adapt certain game artwork because of its content policies. Gemini is also available as an alternative image-generation provider for requests permitted by its own policies. Results and availability may differ between providers; neither is guaranteed to generate every image. If a request is not permitted, choose a suitable alternative reference image or assign a local wallpaper instead.

## Workshop and manual wallpapers

- **Choose local file** assigns a static image, or a compatible Wallpaper Engine project when that backend is selected.
- **Search Workshop** is available with Wallpaper Engine and allows searching through the Steam Web API. Obtain a key from [Steam](https://steamcommunity.com/dev/apikey). The key can be stored in Windows Credential Manager on request; never share it or commit it to the repository.
- Workshop filters rely on available tags. Resolution and relevance must be verified manually. After downloading an item through Steam/Wallpaper Engine, you can assign it to a game.
- **Remove association** preserves the file and pauses automatic artwork for that game. **Re-enable automatic artwork** resumes it.

**Retouch wallpaper** is a local, non-generative editor for small repairs on static images. It saves a copy without changing the original. **Restore previous wallpaper** restores the previous association if its file still exists.

## Building from source and updating (Windows)

For Linux, consult the technical guide linked in the Linux installation section. Exit GameWallpaper completely from the system tray. After setting up the virtual environment:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\build_windows.ps1 -DesktopShortcut
```

The execution policy applies only to the current PowerShell session. This local development build installs dependencies, runs tests, and produces `dist\GameWallpaper\GameWallpaper.exe` with its notices and inventory. Keep the entire output folder together. The release packaging procedure, external runtime and verified native dependencies are documented in [release compliance](RELEASE_COMPLIANCE.md) and [third-party notices](THIRD_PARTY_NOTICES.md). A local build is not necessarily identical to the official release.

To update a source checkout, exit GameWallpaper from the tray, run `git pull` on the branch you use, install updated dependencies and launch again (or rebuild if using a locally built executable). For executable updates, extract the complete new ZIP into a separate directory. If automatic startup targets an older executable or source checkout, disable and re-enable it from the desired version. Per-user artwork and settings remain in `%LOCALAPPDATA%\GameWallpaper`.

### Distribution and Qt replacement

For each distributed Windows release, its matching corresponding-source archive must be available alongside the executable on the release page. See [third-party notices](THIRD_PARTY_NOTICES.md) and [release compliance](RELEASE_COMPLIANCE.md) for library replacement and build instructions.

## Data and privacy

Application data is stored in `%LOCALAPPDATA%\GameWallpaper` on Windows and `${XDG_DATA_HOME:-~/.local/share}/gamewallpaper` on Linux. Settings, cached artwork, wallpaper associations and assigned images are stored locally. Do not delete the `artwork` and `wallpapers` folders: they contain assigned images. No local AI model downloads, PyTorch or CUDA installation are required.

Steam credentials remain in Windows Credential Manager if you choose to save them. GameWallpaper does not read ChatGPT or Gemini credentials. Development support opens the external provider in your browser only when you click its button; GameWallpaper does not collect payment details or process contributions. External services have their own terms and privacy policies. Review and redact diagnostics or logs before sharing them.

## Troubleshooting

- **Linux AppImage does not start:** check executable permission, host compatibility and the FUSE fallback above.
- **No compatible Linux wallpaper backend:** open Compatibility and dependencies, check your desktop/session and install required optional tools manually. GNOME multi-monitor and unsupported X11 desktop switching are intentionally disabled.
- **Build WinError 5 / access denied:** exit from the tray and check that GameWallpaper is no longer running.
- **Wallpaper does not change:** check the detected game, assigned wallpaper, target monitor and selected backend. Reopen Settings to confirm the backend and monitor were saved using Apply; open the activity log from Settings → Diagnostics.
- **Wallpaper Engine or Lively does not respond:** start the selected engine manually, exit the other engine and confirm an existing wallpaper is assigned on the target display. Do not use shared/span layouts for the native or Lively per-monitor backend.
- **Missing Visual C++ runtime when starting the executable:** install or repair the official x64 Microsoft redistributable linked above. Keep all extracted files together.
- **Previous wallpaper is not restored after an interruption:** check the native backup or Lively recovery instructions above; do not delete recovery files until the original wallpaper is restored.
- **Support page does not open:** check the browser and internet connection, or use the GitHub Sponsors or Ko-fi links above.
- **A game is missing:** click Refresh libraries, then open Settings → Manage libraries and add the corresponding library or game folder. Make sure installation is complete and the correct store is selected. See [library discovery details](docs/GAME_LIBRARIES.md).
- **No cover available:** allow automatic artwork lookup to finish. Check your connection if online lookup is unavailable, or use Import cover or select a local wallpaper file. A generic icon may appear when neither validated artwork nor a usable local icon is available.
- **Incorrect shortcut or taskbar icon:** recreate the shortcut or unpin and re-pin GameWallpaper to the taskbar.
- **Some text remains in English:** preview translations fall back to English for missing entries. Windows dialogs and Steam content may retain their original language.

## Tests (Windows source)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Before a release, also verify Windows launch and build, game switching and restoration with each supported backend, tray behavior, monitor selection, image repair, Workshop, both online providers, fresh English defaults and live language switching. Check support links without making a payment. Automated tests cannot establish compatibility with every real-world monitor or library layout.

See [release compliance](RELEASE_COMPLIANCE.md), [native dependency review](docs/NATIVE_LICENSE_REVIEW.md), and [security policy](SECURITY.md) before approving public distribution. A passing source test job is not a binary release approval.

## Contributing and community

Contributions, bug reports and feature suggestions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and follow the [Code of Conduct](CODE_OF_CONDUCT.md). Use the [issue forms](https://github.com/NinoCh04/GameWallpaper/issues/new/choose) to report bugs, suggest features or share accessibility feedback. For security concerns, follow [SECURITY.md](SECURITY.md) and use the private reporting channel.

GameWallpaper's [Accessibility Statement](ACCESSIBILITY.md) describes the project's current accessibility goals and known limitations.

## AI-Assisted Development

GameWallpaper was developed with extensive assistance from artificial intelligence tools, primarily ChatGPT.

AI was used throughout the development process for software implementation, debugging, refactoring, testing, documentation, and interface design.

Human involvement included defining project requirements, establishing functional goals, making architectural decisions, reviewing implementations, and testing the application.

We believe in being transparent about the role of AI in software development. This project does not claim to be entirely human-written or independently security-audited. Contributions, reviews, and feedback are welcome.

## License

GameWallpaper's own source code is licensed under the [MIT License](LICENSE).
Third-party libraries remain subject to their own licenses. See [Third-party dependencies](THIRD_PARTY_NOTICES.md) for Windows distribution considerations. For Linux, consult the notices, inventory and corresponding-source archives attached to the [beta release](https://github.com/NinoCh04/GameWallpaper/releases/tag/v1.1.0-beta.1). Third-party game artwork and service assets are not covered by this license. GameWallpaper is an independent project and is not affiliated with the game stores, wallpaper engines, AI providers or payment platforms it supports.
