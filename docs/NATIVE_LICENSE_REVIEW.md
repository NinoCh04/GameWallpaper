# Native dependency review — 2026-12-29

> **Current status (2026-12-30):** This document preserves the historical native candidate audit. The later [final license assessment](../RELEASE_COMPLIANCE.md#final-license-assessment-and-release-handoff-2026-12-30) records the verified official Qt/PySide source and build evidence, Mesa/LLVM supplemental notices, remaining evidence limitations, and the final-source publication procedure. Use that assessment for current release gates rather than historical open items below.

Scope: private Windows x64 candidate from experiment/numpy-source-runtime,
commit c2d40389da1ad1f61b65ce12fa26c82173a8398d, Actions run 52508457482,
Windows artifact 18138688570. This is technical evidence, not legal approval.
The existing candidate was tested successfully by the owner on their PC,
not on a clean Windows installation.

## Native binary findings

The frozen ZIP contains 79 native files: 53 exactly match wheel RECORD
digests, 23 exactly match files from the build interpreter, and three
have neither match. The latter are GameWallpaper.exe (the generated
PyInstaller executable) and the two OpenSSL 3.5.9 x64-suffixed DLLs.
The inventory groups the files as follows:

| Group | Files | Review |
| --- | ---: | --- |
| Qt/PySide6 and Shiboken6 | 32 | LGPL notices and replacement probes; upstream source verified, exact downstream correspondence outstanding |
| CPython extensions / interpreter and libffi | 21 | Interpreter provenance and bundled PSF/third-party notices; versioned source collection added |
| NumPy | 13 | Source-built wheel validated against frozen files; no private OpenBLAS/GCC runtime copies remain |
| Pillow | 5 | Installed wheel LICENSE includes bundled codec attribution; explicit IJG and FreeType credits added |
| OpenSSL | 4 | PE versions 3.5.9.0 (two x64-suffixed DLLs) and 3.5.10.0 (two interpreter matches); exact origin of 3.5.9 DLLs outstanding |
| OpenCV | 1 | Original wheel match; minimal source build is being tested separately |
| Mesa renderer | 1 | Mesa 11.2.2 / LLVM 3.6.2 provenance; exact downstream patch/build information outstanding |
| PyInstaller executable | 1 | Bootloader distribution exception; retain PyInstaller notices |
| psutil | 1 | Wheel provenance and BSD notice |

The confirmed source-built NumPy 2.6.0 archive SHA-256 is
`6fcc9ec1756182441386a98badcdda90f3f4146b80732bbb8dd0f46e2e5ac42f`.
The verified build excludes app-local Microsoft runtime DLLs; users install
the official compatible Visual C++ Redistributable independently. Neither
Microsoft redistributable rights nor clean-system operation are inferred
from the CI runner.

## Pillow and OpenCV

The inspected Pillow 13.0.0 wheel LICENSE contains notices for Brotli,
FreeType, HarfBuzz, Little CMS, libavif, libjpeg-turbo, libpng, libwebp,
OpenJPEG, TIFF, XZ and zlib-ng. These notices are retained, and explicit
credits for IJG and FreeType were added to THIRD_PARTY_NOTICES.md. This
does not establish the build configuration or exact correspondence of
every embedded third-party library. The Pillow advisory is still recorded
and the audit remains enabled.

The inspected OpenCV 4.14.0.94 binary contains build information naming
Intel IPP 2026.0.0, Intel ITT, zlib, JPEG, WebP, PNG, TIFF, OpenJPEG,
OpenEXR, protobuf and FlatBuffers, among other components. Its bundled
third-party notice refers to a different IPP release; this discrepancy
needs clarification, not an assumption that all redistribution is forbidden.
The standalone FFmpeg backend was already removed, but this alone does
not establish that every embedded component is covered.

GameWallpaper uses OpenCV only for inpainting (cv2.inpaint and
cv2.INPAINT_TELEA). The experiment builds only core, imgproc, photo and
Python bindings, switches off IPP/ITT and unnecessary video/image codec
backends, and checks runtime build information, actual inpainting and
the frozen extension hash. This is a new candidate, not an approved
replacement until Windows CI and functional verification succeed.

## Additional upstream archives

The new collector pins SHA-256 values for CPython 3.14.11, LLVM 3.6.2,
OpenSSL 3.5.9/3.5.10, Pillow 13.0.0 and the OpenCV Python headless
4.14.0.94 source distribution. It verifies downloads and writes an archive
manifest and source notices to the private candidate. Version changes
fail closed. CPython and PyPI pins are taken from their release metadata;
LLVM's historical hash is recorded in FreeBSD port distinfo and the
official LLVM index confirms the archive size. OpenSSL release hashes
were cross-checked against independently published package metadata;
the source downloads are from the upstream project release URLs.

- [CPython release](https://www.python.org/downloads/release/python-31411/)
- [LLVM 3.6.2 archives](https://releases.llvm.org/3.6.2/)
- [OpenSSL releases](https://github.com/openssl/openssl/releases)
- [Pillow source distribution](https://pypi.org/project/pillow/13.0.0/)
- [OpenCV source distribution](https://pypi.org/project/opencv-python-headless/4.14.0.94/)
- [PyInstaller license and exception](https://pyinstaller.org/en/stable/license.html)

An archive hash proves integrity against the recorded expected bytes,
not that the binary was built from unmodified upstream sources. The
source archives will be temporary private CI artifacts (14 days), not a
permanent source offer. Before public binary distribution, retain complete
corresponding sources and necessary build scripts under distributor control,
including any required Qt/PySide/Shiboken or software-renderer downstream
changes; verify attribution against the final binary, and run a clean
Windows test. See RELEASE_COMPLIANCE.md for remaining release gates.

## Follow-up Windows run

Run 52578317978 successfully compiled and installed NumPy, but OpenCV's
build backend failed before compilation because scikit-build no longer
exposes CMaker. The OpenCV-only isolated build now pins scikit-build 0.19.1,
which retains this API; the build constraint is retained with the source
candidate and recorded in its manifest. This is not a runtime dependency
change. A new Windows build is required to verify the result.

The native review now also records selected OpenSSL and Mesa input files
from PyInstaller's Analysis-00.toc in NATIVE_BUILD_INPUTS.json. It records
sanitized relative origins and compares file hashes. This can establish
where the frozen build obtained its DLLs, but cannot certify exact source
correspondence or redistribution rights by itself.

## Packaging correction and native build cache

Run 52586584180 compiled and installed NumPy and completed the selected OpenCV
C++ modules, but the upstream Python packaging step still required the removed
FFmpeg DLL. Tag 94 also expects outputs from omitted object detection and typing
modules. The experiment now applies a narrowly scoped packaging-only patch
allowing those exact missing outputs; it retains all other required output checks,
keeps FFmpeg disabled, and records the patch alongside the unmodified upstream
archive. No dummy DLL or placeholder module is included. The final wheel must
still pass the inpainting smoke test, module checks and frozen extension hash.

Each source candidate now has an independent private Actions cache keyed by
Python version, OS, architecture, hosted runner image/Visual Studio version and
relevant build scripts. A successful individual build is saved immediately,
independently of subsequent steps. Only exact cache hits are reused; the source
and wheel hashes, reviewed configuration and runtime smoke tests are checked
again before continuing. The NumPy source digest is now pinned as well. A cache
is a performance optimization, not a permanent source offer or an independent
signature. It can expire or be invalidated by a runner/toolchain change.

## Successful full Windows candidate and provenance follow-up

Run 52589523764 (commit b83ca0dbac14519291669d2087e4b5221267e046) completed
287 tests, the Windows frozen smoke, both Qt replacement probes and all source
collection steps. Both native caches were saved. The audit failed solely on the
previously recorded Pillow 13.0.0 advisory CVE-2026-137940 (no fix reported).
The private Windows artifact 18173299593 has SHA-256
`3576b69966302a6660a0a4ce99c439f46c62f3684d8f82c37dc43945a6758344`.
All 79 native file hashes were independently compared to the ZIP inventory;
53 match wheel records and 23 match interpreter files. All 59 referenced Qt
attribution paths were resolved. Six additional upstream source archives were
collected with verified hashes. No user configuration, credentials or artwork
were identified in the archive file listing. The source candidate artifact
18175386217 is temporary, not a durable corresponding-source offer.

The reduced OpenCV wheel is verified in the frozen executable: core, imgproc,
photo and Python bindings only; IPP and FFmpeg are disabled. The original source
and packaging patch are archived with the build. Its CMake log lists zlib as the
remaining third-party build dependency. The source-built NumPy wheel is also
verified. The bundle contains no app-local Microsoft runtime.

The build-input report establishes that OpenSSL 3.5.9 x64-suffixed binaries came
from the runner's installed MySQL Server 8.4 bin directory, not PySide6 or
CPython. Both hashes match the frozen DLLs. The separate 3.5.10 non-suffixed
OpenSSL files exactly match the CPython DLLs. The next candidate removes the
optional Qt OpenSSL TLS plugin and those two runner DLLs, checks retained static
and delay imports, and exercises Schannel and Python SSL initialization in the
frozen smoke. Only CPython's 3.5.10 upstream OpenSSL archive is then required by
the source collector. See [Qt TLS backend selection](https://doc.qt.io/qtforpython-6/PySide6/QtNetwork/QSslSocket.html).
The native Qt TLS change is still pending Windows verification. The existing
OpenCV cache is eligible for one-time migration only with the same runner/
Visual Studio key and unchanged OpenCV build script; reuse runs the same
integrity checks and inpainting smoke before the new key is saved.

Still open for public binary release: complete exact Qt/PySide/Shiboken and
Mesa/LLVM downstream source/build correspondence, durable corresponding-source
access where required, documented remaining security risk, final clean Windows
functional test, and explicit owner approval. Do not equate passing CI tests
or source archive availability with legal certification.

## Final native verification before private Windows 1.0 RC

Run 52593604446, commit b48be5d644b53c275f8696c3936bae8b88c3e8e8, passed
289 tests, Windows frozen smoke (including Schannel and CPython SSL checks),
both Qt replacement probes and source collection. NumPy and OpenCV both reused
verified cached wheels. The OpenCV cache migration succeeded and future runs
require an exact cache hit; caches are not authoritative source archives.

Independently downloaded and reviewed the following private artifacts:

| Artifact | ID | ZIP SHA-256 |
| --- | --- | --- |
| Windows candidate (60,572,311 bytes) | 18176705354 | ca30d37a2db9b4cda3fbc071ad5d095958ad5a732cc737ec8a30b441af446032 |
| Source candidate (344,189,607 bytes) | 18176535804 | 47e2b52aed3c3f8b16a03608fe6852d79223428f814ec02a8289b6d04c2550ec |
| Dependency audit | 18175782984 | df2270c06c0c2d9f8c58ca44902d97b428148aed2990c08ba9646ea45a89da7b |

All 76 native files in the frozen archive match their inventory hashes. Every
native file except the generated GameWallpaper.exe matches an installed wheel
or interpreter file. Both MySQL-derived OpenSSL DLLs and the optional Qt
OpenSSL plugin were removed; only CPython's 3.5.10 pair remains. The Qt native
TLS report and Windows tests confirm Schannel. All 59 Qt attribution references
were resolved. Independently hash-verified 14 source/build files in the source
candidate (11 upstream source archives, two locally produced wheels and the
OpenCV packaging patch) against the manifests in the Windows ZIP. No obvious
user settings, credentials or artwork paths were found in the ZIP listing.
The dependency audit remains failing solely on Pillow 13.0.0 CVE-2026-137940.

The next private 1.0 release candidate contains no functional application
changes relative to this run. It records this evidence and removes the
one-time cache migration. Private artifacts are retained for 30 days; download
and preserve the final binary, source and audit artifacts together outside CI.
The runtime/test validation is successful but complete exact downstream
Qt/PySide/Shiboken and Mesa/LLVM source correspondence has not been independently
established; a public binary release is not authorized by this review.
