# Support diagnostics — Windows development version

The **Settings → Diagnostics → Open diagnostics and report** action is a
proposed development feature, not part of Windows 1.0.0.

The report shows a point-in-time summary of the configured wallpaper
backend, whether it can be created, the number of enumerated targets and
whether the configured target is listed. It also checks the Windows picture
mode, whether external wallpaper managers are running, a possible Lively
recovery marker and counts from the last local game-library scan.

These are deliberately read-only checks. An enumerated target does **not**
prove that a wallpaper can be changed or restored. Unknown checks are
reported as unknown (JSON null or an explicit status), not as successful.
No wallpaper manager is launched; the active session, game associations and
configuration are left unchanged.

The exact JSON is visible before copying or saving. The report uses an
explicit allowlist of safe fields: version, platform, fixed backend/adapter
codes, statuses, booleans and counts. It does not contain raw logs, game
titles, game/monitor identifiers, user paths, registry values, command
output, environment variables, credentials or exception messages. It is not
a comprehensive anonymity guarantee: counts and system information are
still disclosed. Review it before sharing.

There is no automatic upload or transmission. The **Copy report** and
**Save JSON report** buttons are explicit local actions; saving refuses to
overwrite an existing file. **Refresh diagnostics** replaces the snapshot,
not the saved configuration. The existing activity log remains separately
available; it is not included in the exported report.

Before release, verify actual monitor enumeration and external wallpaper
manager combinations on Windows, keyboard navigation and display scaling.
The automated tests use backend doubles and do not establish full desktop
compatibility.
