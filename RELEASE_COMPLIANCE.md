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
- [x] Compare the official Qt Base, SVG and Image Formats source inventories
      with the retained version-pinned source trees and identify the binary
      supplier (see official binary and source-SBOM cross-check below).
- [x] Review PySide/Shiboken publisher source, binding-generation inputs and
      upstream build/packaging scripts. See final license assessment below
      for verified results and scope; no known missing required input has
      been identified in this review.
- [x] Retain the reviewed candidate's source archives and necessary build
      scripts privately under the owner's control (verified saved archive set).
- [ ] At publication, make the final binary's matching complete source ZIP
      available to recipients at no additional charge on the same release page.
      A temporary CI artifact or upstream URL alone is not the source offer.
- [x] Verify the reduced native bundle and runtime provenance (run
      52593604446): all 76 native file hashes matched the inventory; the
      optional Qt OpenSSL backend and both runner-supplied OpenSSL 3.5.9
      DLLs were removed; the retained OpenSSL 3.5.10 pair matches CPython.
      Source-built NumPy and minimal OpenCV passed the frozen smoke checks.
      No app-local Microsoft runtime is included; the official x64
      redistributable is a documented external prerequisite.
- [x] Review retained native licenses and attribution evidence, including
      Qt embedded components, Mesa/LLVM and Pillow codecs. Add Mesa Bison
      and LLVM MD5 supplemental notices. See final license assessment below.
- [ ] Verify the final candidate actually contains the reviewed notices,
      library inventory, source pairing and substitution smoke results.
- [ ] Verify the external Visual C++ runtime prerequisite on a clean Windows
      installation. No redistribution of Microsoft's runtime is planned;
      if app-local runtime files are reintroduced, review their redistribution
      eligibility separately.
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

These archives are temporary CI artifacts (the actual expiry depends on the run). Retaining them privately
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

The owner reported successful functional testing on their existing Windows
PC, including switching between Wallpaper Engine and Lively and restoring
the wallpaper. This is not a clean-system test and does not establish that
every item above was tested independently.

A private test build can be accepted without public publication. Do not tag or
publish a release, change repository visibility, or merge the experimental
branch automatically until the owner explicitly approves the release decision
after the outstanding gates above are reviewed.

## Qt and Mesa/LLVM correspondence review (2026-12-30)

The [official Qt LGPL guidance](https://www.qt.io/development/open-source-lgpl-obligations)
requires source correspondence even when the distributor has not modified the
libraries, replacement/relinking rights and notices. No commercial Qt license
is assumed. The four version-pinned archives collected by
`scripts/collect_qt_sources.py` cover Qt Base, SVG, Image Formats and the
PySide6/Shiboken source tree at 6.12.1. The archived upstream code, wheel
RECORD matches and replacement probes establish useful version/provenance
evidence. They do not establish which exact configuration, third-party
feature selections, generated bindings, patches and packaging inputs produced
the installed Windows wheels.

To finish correspondence for the retained Qt binaries, obtain and retain the
release-specific Qt/PySide build configuration and downstream changes, including
any necessary source-generation and wheel-packaging scripts. Compare these with
the actual retained binaries/plugins and their attributions. If exact vendor
build information cannot be established, the alternative is to build the
required Qt modules and PySide6/Shiboken from pinned source with a recorded
configuration and then verify the resulting Windows bundle and replaceability.
The [Qt build guide](https://doc.qt.io/qt-6/build-sources.html) and
[Qt for Python build guide](https://doc.qt.io/qtforpython-6/building_from_source/index.html)
are starting points, not proof of the wheel's exact build.

Qt's [Mesa attribution](https://doc.qt.io/qt-6/qt-attribution-llvmpipe.html)
identifies its optional Windows software renderer. The official
[MesaLlvmpipe build guide](https://wiki.qt.io/MesaLlvmpipe) confirms the older
renderer version family but currently describes a newer Mesa/LLVM build and
mentions patches; it is not an exact recipe for the retained Mesa 11.2.2 /
LLVM 3.6.2 binary. The existing pinned archives, version-specific notices and
PE comparison are retained; do not infer missing downstream changes from them.
The renderer is kept for compatibility with software rendering, for example
some VM and driver configurations. Do not remove it merely to mark a license
checkbox complete. If the exact renderer attribution cannot be established,
test an intentional renderer-free build separately or rebuild a documented
renderer from known sources and test it. Qt's
[Windows graphics documentation](https://doc.qt.io/qt-6.12/windows-graphics.html)
describes the fallback behavior. No renderer or GUI changes have been made.

The source collector now fails if a referenced upstream notice cannot be
resolved, and leaves a diagnostic report; this confirms paths, not legal
coverage of all embedded components.

### Candidate gating and archive retention

Run 52611986141 (private development run)
on a pull-request merge ref skipped the source-built NumPy/OpenCV steps, took
the default packaging path, and uploaded a 93,829,155-byte Windows artifact.
It is **not the reviewed native candidate** and must not be used for release.
The workflow is now source-only for pushes and pull requests; a private
binary candidate requires an explicit `workflow_dispatch` with
`private_candidate=true` in a private repository. All such builds run the
reviewed native pipeline (external Microsoft runtime, native Qt TLS,
source-built NumPy and minimal OpenCV), independent of branch name, and the
binary upload requires successful build, Qt substitution probe and upstream
source collection. The dependency audit remains mandatory and its findings
are not ignored. The new workflow is statically checked but its next Windows
candidate execution has not yet been verified.

For retention of the latest reviewed native-cleanup generation, the three
artifacts from private development run 52594856800
(commit `8080962ef7e7c35febe7d9b3ec1b4b1c2163ec1f`) are listed by GitHub as
unexpired on 2026-12-30 and expire on 2027-01-28 (verify the actual expiry
when downloading). GitHub reports these archive digests; preserve the
ZIPs unchanged and verify locally after download:

| Artifact | ID | GitHub-reported SHA-256 |
| --- | --- | --- |
| Windows ZIP | 18175123663 | `fd9d0c9c7d9d8971e6931fb888d79cbfd843a15d2a6b3b0809a9010e9eb52e96` |
| Source ZIP | 18174769171 | `81fa048918647db603c3adce22f65f749dcf6cef758ec501bf9fbf2819849691` |
| Audit ZIP | 18176272994 | `aad14efc1d5754b9a8511acf1813c29521998cb0c0ad5bfa928e6ba960163c56` |

The previous fully inspected evidence run 52593604446 has a **14-day**
retention window and expires on 2027-01-12, not 2027-01-28. Preserve that
set too if relying on its independent file/hash inspection. The three ZIPs from run 52594856800 have now been independently downloaded,
SHA-256 verified and retained together in the owner's private saved files.
This preserves the existing candidate; it is not a public source offer. When the exact final
candidate/source correspondence is verified and approved, make the binary
and matching source available together through a durable download location
under the distributor's control. Do not publish a temporary CI artifact as
if it were the final source offer. Do not merge or publish solely because
the workflow is gated.

## Consolidated pre-release review (2026-12-30)

All checks below were performed together, without triggering a new Windows
build or changing the application behavior.

| Check | Result |
| --- | --- |
| Tracked source snapshot | 107/107 file contents matched their Git blob IDs at `32b272bc8e7d55d119a201f367fa5931998c8ac4` |
| Source tests on available Linux/Python 3.12 environment | 298 total: 266 passed, 32 skipped; no failures. Windows-specific and dependency-dependent checks remain separate. |
| Source privacy screening | No recognized private-key/token patterns, hardcoded credential candidates or owner-specific Windows paths in tracked text; the only email-shaped match was an intentionally invalid test URL. No tracked local configuration, logs, game wallpaper folders or build outputs. Pattern screening is not a complete secrets audit. |
| Private Git history | 102 reachable commits examined; 89 carry at least one non-GitHub-noreply author/committer email. Do not make the private history public. This review did not scan every historical blob. |
| Existing private archive set (run 52594856800) | All three downloaded ZIP hashes and sizes match the GitHub metadata above; privately retained for recovery. |
| Frozen native inventory | All 76 native files and hashes matched; 52 wheel matches, 23 interpreter matches and one generated executable. No extra/missing native paths. |
| Upstream source and build files | 14 distinct files verified against archive manifests; all five duplicated manifests matched between source and Windows ZIPs. |
| Notices | 59 Qt/PySide/Mesa attribution references resolved; no unresolved references in additional native source report. |
| PySide build source | Actual 6.12.1 source archive contains setup.py, create_wheels.py, Coin build/test instructions, requirements-coin.txt and supporting build scripts. Exact wheel configuration and downstream changes are still not proven. |
| Frozen bundle privacy | 643 ZIP entries screened for common user configuration, credential, cache, wallpaper and log paths; none found. No claim is made that every binary was searched for embedded secrets. |
| Application source inside candidate | 103 files, no .git directory, ZIP comment matches commit `8080962ef7e7c35febe7d9b3ec1b4b1c2163ec1f`. |
| Dependency audit | 19 packages, one unresolved Pillow advisory; Qt/OpenSSL native observations recorded separately in SECURITY.md. |

This independently verifies the retained generation, not a frozen build
of the current support-development branch. Perform the next candidate build
only after any remaining source/license changes are ready, using the manual
private-candidate workflow with the full verified native pipeline. A source
only publication must use a clean, owner-approved snapshot with a new Git
history and no private CI artifacts; do not make the existing repository public.
The history privacy finding is addressed by this publication route, not by
rewriting or deleting the owner's private repository.

Current release gates: final candidate notice/source-pair verification,
durable recipient access to the actual final matching source, security decision,
clean Windows validation and owner approval. See the final license assessment
for the scope and limitations of the completed engineering review.
The current private backup is not a substitute for the final source offer.
A successful owner test on their existing PC is not a clean-system test.

## Official binary and source-SBOM cross-check (2026-12-30)

This check used the retained candidate from run 52594856800 (commit
`8080962ef7e7c35febe7d9b3ec1b4b1c2163ec1f`), not a newly built candidate.
Downloaded the official Qt 6.12.1 Windows MSVC2022 x64 installer packages
and the PyPI 6.12.1 Windows x64 ABI3 wheels. Each archive SHA-256 matched
the publisher's download metadata:

| Official archive | SHA-256 |
| --- | --- |
| Qt Base | `7e96dac9569f350c4e328be9f4a53ed18175ebfeec3e997cdd16832582ceb71e` |
| Qt SVG | `a45551f4e5876ad1b2cd8d969967f78f5040f3c31cf9991892a3da130b8ee739` |
| Qt Image Formats | `5f757033000aba6f7e60b0886333c2baf8fd81b94be0f4d7bd48e4732b094612` |
| Mesa renderer 11.2.2 | `0a3913ba2b7472043a5eb7cbb5d081cf8753ae76fea92856545e9b54c8a8b9ea` |
| PySide6 Essentials | `b5b31abbf2d5c64e8b756d81b198744ef62b0a3c47f0e33ca87523fdd369a9ea` |
| Shiboken6 | `2f1946526681a6b18c5cb9bc3dd40c30d1eb1e074d5ae092ab05ecdd9b50b8ff` |

- [Qt installer repository](https://download.qt.io/online/qtsdkrepository/windows_x86/desktop/qt6_6121/qt6_6121_msvc2022_64/),
  package generation `6.12.1-0-202611180427`.
- [PySide6 Essentials release](https://pypi.org/project/PySide6-Essentials/6.12.1/)
  and [Shiboken6 release](https://pypi.org/project/shiboken6/6.12.1/);
  selected files are the `cp310-abi3-win_amd64.whl` distributions.
- [Qt SBOM documentation](https://doc.qt.io/qt-6/sbom.html).

**Binary provenance:** all 32 retained DLL/PYD files under PySide6 and
shiboken6 matched the corresponding official PyPI wheel files byte for byte
(SHA-256). All 25 files also provided by the installer (24 Qt binaries/plugins
and the Mesa renderer) had identical PE section names, virtual addresses,
sizes, raw section SHA-256 digests and PE timestamps. None of these 25 had
identical whole-file hashes to the installer copies. This comparison does not
assert why the headers or non-section bytes differ. In particular,
`opengl32sw.dll` is exactly the official wheel copy and its executable
sections match the named official Mesa 11.2.2 installer package.

**Source correspondence:** the installer contains vendor-generated binary
SPDX/CycloneDX SBOMs and source SPDX files for the three Qt modules.
The source SPDX SHA-1 records were compared with the version-pinned tarballs
already retained in the source ZIP (Windows path separators normalized).
The results were:

| Module | SPDX file records | Exact SHA-1 | Match after CRLF/LF normalization | Different | Missing |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qt Base | 23291 | 6981 | 16271 | 1 | 38 |
| Qt SVG | 644 | 78 | 556 | 1 | 9 |
| Qt Image Formats | 506 | 102 | 404 | 0 | 0 |
| Total | 24441 | 7161 | 17231 | 2 | 47 |

All 47 missing records are `.gitignore` or `.gitattributes` files.
Both differing records are `.tag` metadata. The retained Qt Base and SVG
tarball `.tag` values independently match the full source commit in the
binary SBOMs: Qt Base `5af1a37e31a869cd6eb8a73d82e2c71a450e6634`
and Qt SVG `ce2d9787bf7c6e4d9ab79b33b99ebbcfec7aef00`.
The Qt Image Formats tarball reports commit
`032f617fbb10c3116e1cf23b630974f9f729efd1`; its binary SBOM identifies
6.12.1 without a commit hash, but all 506 source file records match exactly
or after line-ending normalization. There are also tarball-only records
(372 Base, 11 SVG, 12 Image Formats), including license and release
metadata; they are outside the source SBOM comparison. This provides
strong direct evidence for the three retained Qt source trees, including
the vendor's source modifications represented in those inventories; it
is not a reproducible build or proof of unlisted generated inputs.

**Build metadata:** the Qt binary SBOMs record CMake 4.3.2,
Ninja Multi-Config 1.10.2, MSVC 19.44.35227.0 and MSVC linker
14.44.35227.0. The official PySide/Shiboken wheels contain their own
SPDX/CycloneDX inventories and `_config.py` files: CPython 3.14.3
build input, CMake 4.3.2, Ninja 1.10.2, the same compiler/linker versions,
and 2026-11-27 build timestamps. These wheel SBOMs identify the
pyside-setup 6.12.1 source tree but do not record a commit or complete
configuration command. The seven retained binding DLL/PYD wheel files
match PyPI exactly, but the inspected vendor SBOM binary SHA-1 records
do not equal their packaged-file SHA-1 values. Do not equate these
inventories with a verified per-file source correspondence for the bindings.

**Remaining distinction:** the Qt Base/SVG/Image Formats source-provenance
check is now substantially resolved by publisher file checksums and commit
metadata. The exact PySide/Shiboken build/source-generation inputs and the
Mesa/LLVM downstream build recipe are still not established by this
evidence. The Mesa renderer's binary supplier is established, not its
complete source recipe or all embedded notices. Review the applicable
licenses separately rather than assume that every permissively licensed
component has the same source-offer requirements as LGPL Qt. Preserve
the matching sources and ensure durable recipient access when distributing
the final binary. None of these checks required a new Windows build.

## Final license assessment and release handoff (2026-12-30)

This assessment supersedes earlier open-ended requests for the exact private
vendor build configuration. The license review is complete for the **reviewed
dependency generation**, within the scope of the evidence below. It is not a
legal certification, a claim of bit-for-bit reproducibility, or permission to
publish a different build without checking it. No binaries have been rebuilt
or modified.

### Qt and Qt for Python

- The retained Qt Base, SVG and Image Formats source archive correspondence
  was checked against official source SBOM file hashes above. All 32 retained
  Qt/PySide/Shiboken native files matched the official PyPI wheel files.
- Independently retrieved the publisher SHA-256 metadata for the exact
  [Qt for Python 6.12.1 source release](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/).
  The privately retained `pyside-setup-everywhere-src-6.12.1.tar.xz` matches
  `0aa1cc6fccad1a3d326c01a793597d2c7cc9c81a9da2c2dd37e5d0bab04f2300`.
- The archive contains the binding generator and source templates, the
  PySide6 and Shiboken6 CMake projects, `setup.py`, `build_scripts/`,
  `create_wheels.py`, the Coin build/test scripts and requirements.
  The actual release-source `coin/instructions_utils.py` records the
  build options `--standalone --unity --build-tests --log-level=verbose
  --limited-api=yes`, `--shorter-paths` on Windows, the Qt paths and the
  package timestamp option. The wheel SBOM records compiler/tool versions.
- Compared the official PySide6 wheel's **64 XML files** with the corresponding
  source archive XML files, normalizing line endings and the directory prefix
  inside `load-typesystem` names. All 64 matched. The precise flattening
  transformation is documented and implemented in
  `sources/pyside6/cmake/Macros/PySideModules.cmake` in the same source
  archive; it is not an unexplained patch.
- The generator's public CLI supports `--module-subset` and
  `--limited-api`, and the retained build sources include the version,
  package initialization and configuration templates. Generated binding
  headers are build outputs, not necessarily independently authored inputs.
  No specific missing source or downstream source patch was identified.
  The internal Coin integration environment and exact invocation are not
  independently attested; this review does not prove that none ever existed.
- LGPLv3 section 4 and GPLv3 section 1 distinguish the corresponding sources
  and scripts needed to generate and modify the code from exact reproducible
  binaries. The binary provenance, official version-matched source
  distributions, source-generation/packaging scripts, LGPL notices and
  prior replacement probes provide the documented engineering basis for
  using the unmodified upstream libraries. Do not treat a bit-identical
  vendor rebuild as a separate LGPL requirement. If a necessary missing
  generated input or actual downstream change is discovered, obtain and
  include it before distribution.

The application uses replaceable shared libraries; application source and
replacement instructions are included. Keep the final LGPL and GPL notices,
the upstream sources and build scripts, and the same-version Windows
replacement tests. Rebuild documentation:
[Qt build guide](https://doc.qt.io/qt-6/build-sources.html),
[Qt for Python Windows build guide](https://doc.qt.io/qtforpython-6/building_from_source/windows.html).
No modified-source build was performed in this review.

### Mesa/LLVM

The official Qt software-renderer attribution lists MIT/Khronos and Boost
terms for `opengl32sw.dll`; the LLVM 3.6.2 release uses the University of
Illinois/NCSA license, including binary notice preservation. Those terms
do not by themselves require redistribution of a byte-identical build
recipe. The reviewed binary supplier is established by the official wheel
and installer comparisons above. Inspected the archived Mesa 11.2.2
license document and scanned its C/C++/header and build-related source files
for GPL/LGPL license references: the six identified source/header matches
are Bison-generated parsers containing the Bison special exception. The
archive also includes a historical LGPL COPYING document; this review does
not assert that every Mesa source file uses MIT or that all possible build
configurations have the same license composition. The supplier attribution
is specifically for the shipped Windows renderer, not every Mesa driver.

The existing binary candidate contains the Mesa license and referenced
Khronos/Boost headers, LLVM NCSA license, OpenBSD regex and ARM attribution
files and the other collected upstream notices. Added the exact upstream
Bison parser exception and LLVM MD5 notices in
`licenses/native/Mesa-11.2.2-LLVM-3.6.2-SUPPLEMENTAL-NOTICES.txt`.
The existing build copies this directory into each Windows distribution.
The full pinned Mesa and LLVM archives remain in the corresponding-source
candidate as a conservative additional measure.

The exact 2016 downstream renderer build command/patch set remains
unverified. Do not mark the recipe as proven; based on the supplier's
declared permissive licenses, this is no longer treated as an independent
source-offer blocker absent evidence of a source-disclosure obligation
for code actually present in the renderer. Preserve the renderer, its
notices and source archive and reopen this decision if contrary evidence
emerges. References: [Qt llvmpipe attribution](https://doc.qt.io/qt-6/qt-attribution-llvmpipe.html),
[Mesa license information](https://docs.mesa3d.org/license.html),
[LLVM 3.6.2 license](https://releases.llvm.org/3.6.2/LICENSE.TXT).

### Release publication procedure

1. Produce one final private Windows candidate using the existing manually
   dispatched pipeline. Keep its three ZIP archives from that same run,
   and record the commit, sizes and SHA-256 digests. Do not use the old
   archived generation as the source for a different final binary.
2. Before publication check that the Windows ZIP contains the LGPL/GPL
   license texts, third-party notices, new supplemental notices, the native
   inventory, and that the source ZIP contains the application source,
   official upstream archives, build/packaging scripts and matching
   source manifests. Retain the successful replacement test logs.
3. On the owner-approved public release page, attach the Windows ZIP
   **and** the complete matching source ZIP as separate downloadable assets
   (for example `GameWallpaper-1.0.0-windows.zip` and
   `GameWallpaper-1.0.0-corresponding-source.zip`). List both SHA-256
   digests and explicitly state that the second asset supplies corresponding
   library source at no additional charge. Do not substitute GitHub's
   automatically generated application-only source archive.
4. Verify both public download links without authentication and retain the
   corresponding source under the distributor's control for as long as
   required by the applicable license terms. Do not publish the binary if
   the source asset is unavailable.

No new Windows build was started by this license review. The only remaining
license-related action is verifying the actual final package and making its
matching source accessible alongside it at publication; any newly identified
missing source or changed dependency version must be reviewed. The review
does not remove the other release gates or authorize publication.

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

## Final release preparation — 2026-12-30

- [x] Reviewed the latest available supported dependency versions and the known native advisory applicability; see SECURITY.md. This is not a clean security scan.
- [x] Added packaging exclusions and a regression guard for unused Pillow ImageMath. Final Windows validation remains required.
- [x] Prepared the 1.0.0 README and release notes; see [publication checklist](docs/PUBLICATION_CHECKLIST.md).
- [ ] Build one final private Windows candidate and verify the actual notices, matching source, inventories, checksums and audit output.
- [ ] Test on a clean supported Windows system; explicitly review and accept residual security risks before distributing the binary.
- [ ] Approve the clean public source snapshot and its destination; keep existing private history private.
- [ ] Publish and verify the final binary and complete corresponding-source downloads together only after owner approval.

## 1.0.0 final release evidence (2026-12-30)

The final candidate was built from source commit `02738ce79e2a17a2586bedaad0137da13b353f41`. All 299 Windows tests passed. The three archives were independently SHA-256 verified; 76 native files matched their inventory, 14 distinct source/wheel/patch inputs matched their manifests, and all 59 attribution references were resolved. The owner confirmed successful first-run smoke testing in Windows Sandbox after installing the declared Microsoft Visual C++ x64 runtime, including settings, library refresh and reopening. The owner also explicitly accepted the documented residual dependency risks for 1.0.0, with security checks remaining active and future upstream updates planned. This is not a security or legal certification.

The complete matching corresponding-source archive is the unmodified archive from the final Windows build; this public Git tree adds documentation of that validation and removes obsolete private workflow hyperlinks. No application or build code was changed after the final build.
