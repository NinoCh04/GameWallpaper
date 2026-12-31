# Release compliance checklist — private candidate

This is a technical checklist, not a legal opinion or a certification of the
software. GameWallpaper's original source remains MIT-licensed. Redistribution of
the frozen Windows bundle requires additional review.

## Candidate evidence

- The build records the exact Python package versions, Python/OpenSSL interpreter
  version, native file SHA-256 values, wheel/interpreter file matches and PE
  version resources. Wheel matches do not establish embedded library licenses.
- Qt Essentials 6.12.1 and Shiboken6 6.12.1 are the reviewed version pair. Update
  the reviewed Qt source manifest, the pin, and native plugin allowlist together.
- The standalone OpenCV FFmpeg video backend is excluded. The build checks
  static and delay imports and the frozen smoke test exercises image inpainting.
  No claim is made about every third-party component linked into OpenCV itself.
- Qt/PySide/Shiboken remain dynamically loaded, separate DLL/PYD files.
- CI obtains the Qt base, SVG, imageformats and PySide upstream sources and
  verifies them using the recorded official sizes and SHA-256 hashes. It
  also collects the upstream Mesa 11.2.2 source and source-provided license and attribution files, and archives the
  application code/build scripts from the same commit separately. The source
  candidate is temporary and not yet the final complete corresponding source.
  Transient download failures are retried up to two times. For Mesa 11.2.2,
  the LibreELEC source mirror is an alternate transport only: the official
  expected size and SHA-256 remain mandatory and the requested download URL
  is recorded in the manifest. Failed integrity checks are not retried or ignored.
- CI runs pip-audit in a separate environment independently of the source and
  replacement checks. Read [SECURITY.md](SECURITY.md) for known unresolved issues.

### Software renderer provenance (previous Windows artifact)

The previous artifact contained Mesa 11.2.2 and LLVM 3.6.2 version strings in
`opengl32sw.dll`. The SHA-256-verified Qt prebuilt archive
[opengl32sw-64-mesa_11_2_2-signed_sha256.7z](https://download.qt.io/development_releases/prebuilt/llvmpipe/windows/opengl32sw-64-mesa_11_2_2-signed_sha256.7z.mirrorlist)
contains a DLL whose eight PE sections and PE timestamp match the prior bundle,
although the complete file SHA-256 differs:

- Previous bundle DLL SHA-256: `f1bc949f81f758f4c22357cf157e30409caf104d3c6b7293c15bd27c79434b9b`
- Qt signed prebuilt DLL SHA-256: `b04de4541863bc7d8879040a78889c4849c1b1da2784c4630f734c146c2998ce`

The [Mesa upstream source checksum](https://docs.mesa3d.org/relnotes/11.2.2.html)
was verified. The [LLVM 3.6.2 license](https://releases.llvm.org/3.6.2/LICENSE.TXT)
is included, not substituted with a newer LLVM license. This is strong
component/version evidence, not proof of the exact build's patches or complete
third-party attributions; preserve and review the software fallback.

### Windows candidate inspection (2026-12-28)

The Windows build for commit `d48517df33f52dc8037f5c55d0cc38363cfea113`
passed 131 tests and both modified-library probes (offscreen and Windows).
The binary ZIP SHA-256 was
`d3071ba0ae497a049ade37b6f76079fbe1b1e14e315020b95fb962cb2899fb33`.
Its 134 native files match the inventory; 63 match installed wheel records
and 24 match the interpreter installation. The remaining 47 still require
provenance/rights review. No game artwork, credentials files or local
configuration were identified in the inspected archive. The dependency
audit continues to fail on Pillow; see SECURITY.md for other native findings.

The upstream collection now follows exact LicenseFile(s) and CopyrightFile(s)
references and emits UPSTREAM_NOTICE_REPORT.json. All 59 unique attribution
references in the five verified upstream archives were resolved in the
local review; the next Windows CI build must verify the corrected package.

### Native dependency review (2026-12-29)

See [Native dependency review](docs/NATIVE_LICENSE_REVIEW.md) for the
79-file candidate inspection, source-built NumPy and external Microsoft
runtime evidence, Pillow codec notices, OpenCV minimal-build experiment
and additional pinned upstream source collection. The experiment is not
approved until Windows CI, exact-source review and clean-system checks
are completed. The previously tested candidate remains available.

## Rebuild and library replacement

GameWallpaper does not require original hashes, signatures or original vendors
for compatible Qt libraries and imposes no prohibition on debugging changes to
LGPL libraries. Windows policies outside this application may impose their own
requirements. A changed library may not preserve the original vendor signature.

To test a compatible modified library without risking your working installation:

1. Exit GameWallpaper from the tray, including any running monitoring instance.
2. Copy the complete `dist/GameWallpaper` directory to a separate test directory.
3. Locate DLLs, Python extensions and plugins under `_internal/PySide6` and
   `_internal/shiboken6`. Replace the corresponding files in the test copy with
   your compatible x64 Windows builds. Use a coordinated Qt/PySide/Shiboken
   version set, matching architecture, Python ABI and toolchain. Do not mix
   arbitrary versions or replace unrelated system DLLs.
4. From PowerShell, run the test executable:
   ```powershell
   $p = Start-Process .\GameWallpaper.exe -ArgumentList '--smoke-test' -PassThru -Wait
   $p.ExitCode
   ```
   A zero status indicates the limited Qt, image processing and translation smoke
   test succeeded. Then start the test copy normally if desired; check the
   Windows platform plugin and actual wallpaper switching. Do not run both
   copies of the application simultaneously.
5. To rebuild with modified bindings, use the complete matching library sources,
   follow their upstream build instructions and install your compatible wheels in
   a fresh Windows virtual environment. Install the other runtime/build
   requirements without replacing your modified Qt wheels, then run
   `python -m unittest discover -s tests -q`. Build via the PyInstaller command in
   `build_windows.ps1` (which otherwise installs the reviewed upstream versions).
   Preserve the build scripts and any source changes made to your library build.

See [Qt for Python building instructions](https://doc.qt.io/qtforpython-6/building_from_source/index.html)
and [Qt build instructions](https://doc.qt.io/qt-6/build-sources.html).

The automated `scripts/verify_qt_substitution.py` test appends an inert marker
to DLL/PYD files in a disposable copy, runs the offscreen and Windows platform
smokes, and checks the actual loaded module paths and marker. This tests that
the application's loader is not tied to original hashes; it does not prove
that a behavior-modified Qt source rebuild works or that every replacement is
ABI-compatible. The distributed artifact itself is not altered by that test.

## Remaining public distribution gates

- [x] Inspect the 2026-12-27 Windows candidate, dependency audit JSON,
      native inventory and build/replacement smoke outcomes.
- [x] Repeat the Windows inspection after the notice-collection correction
      (run 52589523764: 79 native hashes, 287 tests, 59 attribution references,
      both replacement probes; see the native review).
- [ ] Compare the official Qt/PySide sources to the exact wheel build
      configuration, downstream patches and build/rebuild scripts; add any
      additional source necessary for complete correspondence.
- [ ] Retain matching complete sources under the distributor's control, with
      build instructions, for recipients under the applicable license terms.
      A temporary CI artifact and upstream links are not enough. When
      distributing binaries publicly, make the matching source available
      with them, as appropriate to the chosen license route.
- [ ] Resolve outstanding attribution/redistribution items: exact Mesa/LLVM
      (software rendering fallback), OpenSSL copies, Qt embedded components,
      Pillow/OpenCV codecs and NumPy/OpenBLAS/GCC runtime exceptions. Preserve
      CPython's actual license. Review upstream source notices against the
      code that is distributed rather than assuming coverage from metadata.
- [ ] Confirm Microsoft Visual C++ redistribution rights and REDIST-list
      membership for retained files, or use a tested external runtime
      installation with no app-local redistribution. Microsoft license
      eligibility and acceptance are not inferred from a CI runner.
- [ ] Review all unresolved advisories in SECURITY.md, including the Pillow
      package report and the native components. Do not hide advisory findings.
- [ ] Verify on a clean Windows system with Steam/Wallpaper Engine; audit
      the bundle for user data/artwork and the repository history for
      credentials, personal email addresses and identifying paths. Do not
      expose the private development history merely to publish the app.
- [ ] Only after explicit project-owner approval: decide whether the release
      gates are satisfied and whether to publish a repository or a release.

## Private 1.0 RC — owner acceptance and source retention

Run 52593604446 passed the technical Windows build and 289 tests; both native
wheel caches were reused, all 76 native file hashes and 14 source/build files
were independently verified, and 59 upstream attribution references resolved.
The audit remains failing on the previously documented Pillow advisory. See
[the native review](docs/NATIVE_LICENSE_REVIEW.md) for precise evidence.

For the next private candidate, download the Windows ZIP, corresponding-source
ZIP and dependency-audit ZIP from the **same workflow run**. Keep the unmodified
archives together with their commit identifier and SHA-256 values outside
GitHub Actions. Check with PowerShell:

```powershell
Get-FileHash .\GameWallpaper-windows-*.zip -Algorithm SHA256
Get-FileHash .\GameWallpaper-source-candidate-*.zip -Algorithm SHA256
Get-FileHash .\dependency-audit-*.zip -Algorithm SHA256
```

These archives are temporary CI artifacts (30 days). Retaining them privately
preserves the reviewed upstream evidence but is not, by itself, a public
corresponding-source offer. Complete exact downstream source correspondence and
durable recipient access must still be established before a public binary release.

For final owner testing on Windows, exit the existing GameWallpaper instance,
extract the entire candidate to a separate directory, and start its executable.
Do not overwrite the working installation. No separate Python or Git
installation is needed; install the official compatible x64 Microsoft Visual
C++ Redistributable if necessary. Check:

- [ ] Launch and exit, tray behavior, and saved configuration.
- [ ] Discover the installed games and display their icons.
- [ ] Select the monitor and resolution, switch to a game and restore the
      prior wallpaper when the game closes.
- [ ] Repeat switching/restoring with Wallpaper Engine and Lively separately.
- [ ] Image repair, English default on a fresh user profile, language switching
      and localized prompts; existing user preferences should remain intact.
- [ ] Test on a clean Windows system with the documented runtime prerequisite.

A private test build can be accepted without public publication. Do not tag or
publish a release, change repository visibility, or merge the experimental
branch automatically until the owner explicitly approves the release decision
after the outstanding gates above are reviewed.

## Source-only publication

A clean, owner-approved source snapshot can be considered separately from
a binary release. Keep private history and past build artifacts in the
private development repository. The public source CI runs tests but does
not build/upload executables or corresponding-source candidate archives.
This avoids automatically distributing the unapproved binary when a new
public source repository is created. Do not copy the existing private
repository's history or expose its prior Actions artifacts.

## Primary references

- [Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations)
- [Qt open-source licensing FAQ](https://www.qt.io/faq/qt-open-source-licensing)
- [Qt third-party licenses](https://doc.qt.io/qt-6/licenses-used-in-qt.html)
- [LGPLv3 text](https://www.gnu.org/licenses/lgpl-3.0.html)
- [Qt software rendering](https://doc.qt.io/qt-6/qt-attribution-llvmpipe.html)
- [Microsoft redistribution instructions](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)
- [Microsoft redistributable downloads](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
- [OpenSSL license](https://openssl-library.org/source/license/)
- [Python license](https://docs.python.org/3/license.html)
