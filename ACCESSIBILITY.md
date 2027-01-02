# Accessibility — Linux beta development

GameWallpaper aims to be usable with keyboard navigation and assistive
technologies. This is an incremental development effort, not a certification
or a claim of full accessibility.

## Keyboard navigation

- Tab and Shift+Tab move between controls, including **Configure wallpapers**,
  settings and **Compatibility and dependencies**.
- Ctrl+F focuses the game search and selects the current query.
- Use arrow keys in game lists and selectors and Space to activate a focused
  button or checkbox.
- A contrasting focus border distinguishes keyboard focus from selection.
- In the resolution picker, Escape cancels a previewed choice without saving it.
- In initial wallpaper setup, choose a backend and monitor before confirming;
  the **Later** action dismisses setup without applying the selection.

## Validation and limitations

Qt offscreen tests exercise keyboard events, accessible widget names,
language changes and the configuration workflow using mocked backends.
They do not establish actual assistive-technology compatibility.

Before declaring these changes ready for a Linux release, verify keyboard
navigation and visible focus on the actual desktop at normal and increased
display scaling, including the compact layout, and test with Orca where
the desktop environment supports it. Confirm that wallpaper associations
and the existing setup and recovery behavior remain intact.

The long-term roadmap is tracked in [issue #2](https://github.com/NinoCh04/GameWallpaper/issues/2).
