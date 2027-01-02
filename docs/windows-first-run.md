# Guided wallpaper setup — Windows development version

This feature is proposed for a future Windows release. Windows 1.0.0 does
not include this dialog.

When starting the development version normally, a guided setup opens if
the configured backend cannot be created or its selected monitor is missing
from the configuration. You can also open **Configure wallpapers** in the
main window at any time.

1. Choose a ready backend. The native Windows backend requires a static
   picture and no competing wallpaper manager. Wallpaper Engine must be
   running with a restorable project. Lively requires the installer edition,
   independent per-monitor wallpapers and no pending recovery.
2. Select the target monitor. The only ready monitor can be suggested;
   multiple monitors are not guessed for new configurations. Wallpaper Engine
   indices are independent of Windows display numbering.
3. Press **Apply backend and monitor** to verify readiness again and save the
   selection. Use **Detect again** after a display or backend change.
4. **Later** closes setup without applying the proposed selection. Game
   associations are preserved. Automatic switching stays inactive if a
   monitor has not been configured.

The dialog does not install, launch, stop, or modify wallpaper applications.
If an existing wallpaper session must be restored, that follows the
existing restoration behavior when explicitly applying a different target.

Startup with the minimized flag does not display the wizard automatically.
Existing configured users are not forced to change their target.

Before release, test the actual Windows desktop with static wallpapers,
Wallpaper Engine and Lively, with one and multiple monitors, keyboard-only
navigation, display scaling and Narrator/NVDA where supported. Automated
tests mock the backend and do not establish real desktop compatibility.
