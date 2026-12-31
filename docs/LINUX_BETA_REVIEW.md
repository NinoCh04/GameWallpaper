# Linux 1.1 beta readiness (private)

Candidate assessed: `GameWallpaper-1.1-dev-x86_64.AppImage`, 79,972,856 bytes,
SHA-256 `09aa5a9b9ee3d1ccce107e1ae39aadccc58bf6b3173e99961655550290fb266c`.
This is the developer-tested Omarchy binary, not a released beta.

## Evidence and remaining work

| Area | Evidence | Remaining work |
|---|---|---|
| Application | Omarchy developer confirmed discovery, artwork, associations, switching and restoration; 388 source tests, 2 skipped, no failures (after SBOM tooling changes) | No full KDE/GNOME/Xfce desktop run; GNOME real isolated GSettings CLI checks pass |
| Native compatibility | 168 ELF files; 167 dependency lists; Ubuntu 22.04 userspace offscreen smoke test; GLIBC 2.35, GLIBCXX 3.4.30, CXXABI 1.3.13 | Other real sessions and optional host dependencies |
| Qt/PySide | Qt base, SVG, image formats and PySide upstream sources and 59 references previously resolved; Qt Wayland archive now obtained and one additional reference resolved; 73 candidate wheel ELF paths match the published PySide6 Essentials wheel; its SPDX refs identify QtBase and QtSvg commits matching the 6.12.1 tags | Confirm remaining downstream wheel build recipes and any patches; review compositor-side plugins and applicable terms; include new notices in final artifact |
| ICU | Bundled u_getVersion_73 returned 73.2.0.0; upstream 73.2 archive and license retained | Confirm exact wheel build provenance |
| OpenCV | Source archive SHA-256 matched pinned manifest; local patch and GCC 11/Jammy build record retained; minimal source-built wheel hash f5de99e0b2b229698021d003cb0864f93e1daf8d16b09bf6d7438043992d1ef2 | Preserve dependencies and build recipe for final artifact |
| NumPy | 2.6.0 upstream sdist matches PyPI digest; bundled scipy-openblas version 0.3.34.481.7 from NumPy build config; wheel notices include OpenBLAS, LAPACK and GCC runtime exception | Exact scipy-openblas source commit and downstream recipe retrieved; confirm remaining compiler runtime source and redistribution terms |
| Pillow | 13.0.0 source matches pinned PyPI digest; 18 retained wheel paths match the official wheel byte for byte; upstream SBOM and dependency manifest recovered | Verify remaining static/transitive library provenance and vulnerability status |
| CPython | 3.12.16 upstream source archive retained; CPython license embedded | Exact interpreter vendor build provenance, bundled ncurses and other statically linked components |
| AppImage | Runtime fedfad5 source with build recipe and libfuse patch; libfuse 3.15.0 and squashfuse 0.5.2 archives match hashes in upstream recipe | Exact Alpine musl, zstd, zlib, mimalloc and other linked build inputs; confirm static-link redistribution/relink mechanism, including LGPL 2.1 libfuse; obtain original build provenance |
| Security | pip-audit 2.10.1 checked the 18 pinned Python distributions in the frozen inventory; CVE-2026-137940 in Pillow 13.0.0 (no fix reported); no ImageMath in application source, frozen module archive, or extracted native payload | Embedded CPython OpenSSL 3.5.10 and cryptography OpenSSL 4.1.1 match build files; CVE-2026-107495 applies to both versions; further native vulnerability review remains pending; retain the known Pillow finding without blocking work solely on that advisory; no audit suppression |
| Windows regression | 22 Windows-specific unit tests on Linux, 1 skipped | Actual Windows 10/11 packaged smoke test, native backend and optional WE/Lively integration checks |

The source archive is a *private evidence collection*, with upstream archive
hashes, source snapshot, actual local OpenCV build inputs, candidate inventory
and available notices. It is not a certified complete corresponding-source
offer. Do not treat the Qt and ICU upstream source downloads as proof of
downstream source correspondence. The current executable predates the new
notice-packaging changes and has not been repackaged. A disposable extracted copy
was checked with all five source reports, five native notices and ten upstream wheel SBOMs:
168 ELF hashes and version requirements still matched. The updated verifier rejects
the original incomplete profile.

The Pillow advisory is not known to be reachable in this specific packaged
candidate; the missing affected module is additional evidence, not a blanket
security certification. Keep the audit failure visible and reassess on rebuild.

See [native wheel provenance](LINUX_WHEEL_PROVENANCE.md) for exact matching evidence
and remaining limitations. The upstream SBOMs are not a complete frozen-payload SBOM.

## Final packaging and distribution

Use the existing separate private branch. For the next desktop AppImage use
the revised Linux-only Qt source manifest (five archives) and the libfuse,
squashfuse and ICU notice archives. See LINUX_DESKTOP_BUILD.md.
Keep valid paths for replacing Qt libraries in the extracted AppDir, including
the original license notices; document extraction, rebuild and replacement.
Provide source archive(s) under the distributor's control alongside the
binary, with hashes and exact build provenance. Qt's own
[LGPL obligations guide](https://www.qt.io/development/open-source-lgpl-obligations)
and the [runtime source](https://github.com/AppImage/type2-runtime/tree/fedfad5)
are reference points for the remaining review. The license of the application
itself remains MIT.

Do not upload the developer binary as a public beta. Complete the remaining
native redistribution checks, review the security findings, build and test
the final candidate, with the displayed version now set to 1.1.0-beta.1 in the development source. The existing AppImage still contains the old version. Confirm the public source snapshot contains no private
history, personal paths or credentials. A Linux prerelease should not replace
Windows 1.0 or be marked as the latest stable release.
