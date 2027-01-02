# Accessibility Statement

GameWallpaper aims to make its interface and documentation usable by as many people as reasonably possible.

## Current commitment

The project considers accessibility when changing the interface, including readable text, clear labels, understandable feedback, keyboard interaction where supported by the underlying UI framework, and avoiding unnecessary visual complexity.

These are development goals, not a claim of full conformance with WCAG or any other accessibility standard.

## Keyboard navigation (Windows development version)

- Use Tab and Shift+Tab to move between controls in visual order. Disabled controls and hidden library pages are skipped.
- Use Ctrl+F in the main window to focus the game search and select the existing query.
- Use the arrow keys in game lists and selectors, and Space to activate a focused button or checkbox.
- A contrasting focus border distinguishes the active control from an ordinary selected item or hovered button.
- Escape closes or cancels standard dialogs; it does not exit the main application.

These improvements are incremental and do not imply that every workflow or assistive technology has been verified. Linux-specific integration and real desktop accessibility testing are tracked separately.

## Supported environments and limitations

GameWallpaper is a desktop application. Accessibility behavior may vary with the operating system, desktop environment, display scaling, theme, input method and assistive technology.

The project has not undergone an independent accessibility audit. We do not currently publish a verified compatibility matrix for screen readers, magnification tools, high-contrast modes or other assistive technologies. Some third-party wallpaper tools and desktop services may have their own accessibility limitations outside this application's control.

## Reporting an accessibility barrier

If you encounter an accessibility problem:

1. Open a [GitHub issue](https://github.com/NinoCh04/GameWallpaper/issues/new/choose) and select **Accessibility feedback** if available, or open a general issue.
2. Describe what you were trying to do and what happened.
3. Include the GameWallpaper version, operating system, desktop/session and relevant assistive technology or settings, if you are comfortable sharing them.
4. Suggest an alternative interaction if you have one.

Please do not include passwords, private information or unredacted diagnostic logs.

We welcome actionable feedback and will consider accessibility improvements alongside correctness, usability and platform compatibility.
