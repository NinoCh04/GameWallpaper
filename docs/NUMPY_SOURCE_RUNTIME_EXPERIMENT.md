# NumPy source runtime — isolated private experiment

The external-runtime experiment at commit 0d38198170b7923372190b73e9d553478e758372
(run 52499120800) successfully built and ran the frozen executable and Qt
replacement probes. Independent inspection verified 81/81 native file hashes,
55 wheel matches, 23 interpreter matches and 3 unmatched files (the executable
and two OpenSSL copies). Exactly 53 MSVC/UCRT files were removed. The only
remaining Microsoft runtime is NumPy's renamed msvcp140 DLL, version
14.40.33810.0, imported by _multiarray_umath and _pocketfft_umath. The
dependency audit still flags Pillow 13.0.0, CVE-2026-137940.

This separate branch attempts to eliminate that remaining app-local runtime
without modifying any binary or removing image repair. CI builds the same
NumPy 2.6.0 version from its PyPI source distribution, verifying its size and
SHA-256 against PyPI release metadata. Meson is requested to use MSVC and
NumPy's built-in fallback instead of external BLAS/LAPACK. Build configuration,
source archive, wheel and their hashes are retained in the private source
candidate on success. No patched NumPy sources or Microsoft binaries are
distributed by this procedure. The upstream release digest is obtained at
build time, not independently pinned; review and pin the digest and build
tool versions before reproducible public packaging.

The official wheel may rely on optimized external BLAS; the experimental
build could be slower for linear algebra. GameWallpaper's repair uses array
operations, patch matching and OpenCV inpainting rather than explicit BLAS
calls, but performance and all normal features still need validation.

The existing full Windows test, build, smoke, Qt substitution, corresponding
source collection and dependency audit remain enabled. The strict post-build
check rejects all app-local Microsoft runtime filenames and hashed runtime PE
imports, and verifies that the two affected frozen extensions match the
locally built wheel byte-for-byte. Any unknown native runtime path still fails
closed in the existing pruning logic. The build remains private and may fail;
do not change main or release based on this experiment alone.

References:
- https://numpy.org/doc/stable/building/
- https://numpy.org/doc/stable/building/blas_lapack.html
- https://mesonbuild.com/meson-python/how-to-guides/meson-args.html
- https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files

A successful CI run is not a clean Windows test or legal approval. The
current compatible Microsoft Visual C++ v14 x64 Redistributable is still
required on the user's system; other native third-party rights and matching
source obligations remain unresolved.
