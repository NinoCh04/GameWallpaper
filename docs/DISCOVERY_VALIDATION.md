# Windows discovery acceptance check (private candidate)

Run these checks before merging the universal library discovery branch. A passing
fixture suite is not evidence that a specific real-world launcher layout works.

## 1. Read-only scan on a real Windows PC

From the candidate source checkout, using its Python environment:

```powershell
.\.venv\Scripts\python.exe -m scripts.validate_discovery
```

If testing from a separate worktree, the original checkout's existing Python
environment can also run the module from the candidate worktree. The script does
not open the GUI, start a game, change the wallpaper, download covers, write or
migrate settings, or change installation files. By default it reads the existing
per-user configuration, if available; otherwise it uses the defaults in memory.
Use `--config <path>` to read an existing exported configuration or `--defaults`
to ignore saved settings for that one invocation.

The default JSON output omits personal paths, game names, game IDs and raw
process details. It includes game counts by adapter, evidence source counts,
duplicate candidates, skip events, warnings and matched/unmatched configured
wallpaper associations. A missing association in this report may reflect a
disconnected drive or an uninstalled game; it is not automatically a regression.
For private local review, `--show-games` adds game names and IDs. Do not share that
output if titles or IDs are private.

Compare the displayed counts with the games actually installed in each enabled
launcher. Do not expect owned, uninstalled, cloud-only or unsupported protected
packages to appear. If a number differs, note the expected store/count and
whether the title is on a custom drive. Only stores installed on the test PC can
be validated; mark other stores not tested.

## 2. Compare saved associations and process detection

- Compare the recognized existing wallpaper associations with the previous
  known-good version; investigate unexpected reductions before merge.
- Start one already-installed game normally yourself, then run the scan with
  `--running`. It checks a single process snapshot (no game is launched by the
  script). The count should include the running game. For local identification,
  combine with `--show-games`.
- Close the game and run the same check again.
- Repeat on another available store, ideally Xbox/GDK or a non-Steam title.
- If an offline library is already configured, compare before and after
  reconnecting the drive. The script does not change the saved settings.

## 3. App smoke test on Windows

Only after the read-only check, use a candidate build or source checkout:

- [ ] Existing launcher preferences and game list survive startup and refresh.
- [ ] Steam and at least one other available launcher match the installed titles.
- [ ] A game from a secondary/custom volume is found, if available.
- [ ] Optional Xbox/Game Pass layouts are verified if present; otherwise mark not tested.
- [ ] Previously assigned wallpapers still apply to their games and restore on exit.
- [ ] Switching a store filter, refreshing libraries, and selecting a detected game work.
- [ ] A valid cached or imported reference image remains usable for a non-Steam game.
- [ ] Diagnostics show per-store results without exposing personal paths.

## 4. CI and merge readiness

- The Windows unit suite and packaged build must pass at the candidate commit.
- Verify the source archive collection and Qt replacement checks separately.
- The already documented dependency-audit exception is left unchanged; this
  checklist does not suppress the audit or claim every dependency is vulnerability-free.
- The real-hardware verification results must be recorded before merging.
- Do not interpret the private source candidate as a final release-compliance certification.
