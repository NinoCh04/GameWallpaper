# GameWallpaper 1.0.0

First public version of GameWallpaper for Windows.

## Highlights

- Automatically change the wallpaper of a selected monitor when a game starts and restore the previous wallpaper on normal game exit.
- Discover games across Steam, Epic Games, GOG, Ubisoft Connect, EA app, Battle.net and Xbox PC Game Pass; add independent titles manually.
- Choose native Windows static wallpaper, Wallpaper Engine or experimental Lively Wallpaper integration.
- Visual resolution picker with portrait, landscape, square, ultrawide and custom formats; localized image-generation prompts for ChatGPT and Gemini.
- Cached artwork, manual image import, Steam Workshop integration and local image retouching.
- English by default, Italian and five preview translations, with immediate language switching.
- Optional startup, tray monitoring and development support via Ko-fi. All application features are free.

## Requirements and installation

Windows 10 or 11 x64 and the [Microsoft Visual C++ v14 Redistributable x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/). Extract the complete Windows ZIP and run GameWallpaper.exe. Python is not required for the packaged app. Wallpaper Engine and Lively are optional.

For external wallpaper backends, start the chosen engine, assign an existing wallpaper to the target display, select the backend and monitor in GameWallpaper, then click Apply.

## Known limitations

Lively integration is experimental and tested with the installer edition; automatic switching for the Microsoft Store variant is not enabled. The native backend supports static images, not animated projects. Only one target monitor is controlled at a time. Forced termination can require manual wallpaper recovery. Linux and macOS are not supported. See the [README](../README.md) for setup and [security policy](../SECURITY.md) for known unresolved dependency advisories.

## Downloads and licensing

The Windows package and its complete corresponding-source package must be attached together to the release page, with verified SHA-256 digests. The project is MIT-licensed; see [third-party notices](../THIRD_PARTY_NOTICES.md) for bundled components. Source for the distributed libraries is available at no additional charge through the matching corresponding-source package when the binary release is published.
