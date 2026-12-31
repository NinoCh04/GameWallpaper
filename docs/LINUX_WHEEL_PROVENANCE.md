# Linux native wheel provenance — private beta evidence

Inspected candidate: SHA-256 `09aa5a9b9ee3d1ccce107e1ae39aadccc58bf6b3173e99961655550290fb266c`.
This is not a new binary or a security/redistribution certification.

## Binary matches

The following CPython 3.12 / Linux x86_64 wheels were downloaded from PyPI
and their complete SHA-256 digests checked against PyPI metadata:

| Wheel | SHA-256 | Candidate matching native paths |
|---|---|---|
| numpy 2.6.0 | `9c1737987e8ec612b39a357447e3a6a4d5dbb385b05aa234ea913b2dacd3ecf4` | 14 identical, 0 different, 7 not found |
| Pillow 13.0.0 | `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca` | 18 identical, 0 different, 8 not found |
| PySide6 Essentials 6.12.1 | `a00502f8690532b30eb5a40fc2b9268cb43448c668030812f29b542c09f5cec2` | 73 identical, 0 different, 197 not found |
| scipy-openblas64 0.3.34.481.7 | `a2bb279dc2f188659ef0d47c2acffafbf34bd75332079e6b4ac17d9b961d3f4a` | See OpenBLAS comparison below |

Counts refer to wheel paths with a shared-object filename and a corresponding
file at the frozen relative path or root basename; they do not count unique
ELFs. PyPI publication attestations for NumPy, Pillow and scipy-openblas64
were retrieved; their stated subject digests match the downloaded wheels.
Their signatures and transparency proofs were not independently validated.
The Qt attestation endpoint returned 404.

## OpenBLAS

The renamed NumPy OpenBLAS library has the same GNU Build ID
`29ed6cdf6b1473cf8b427f70000869c93ed34d47` as the scipy-openblas64 wheel library.
The two extracted ELF `.text` sections also have identical SHA-256
`4150f333b85fcc6e2d67fac7acac04e977251f65367e59bad17a8ec8cd0336a6`.
This is corroborating code provenance, not whole-file equality.

- [Downstream recipe and patches](https://github.com/MacPython/openblas-libs/tree/baefb0f45e9e2c75bcb6afbd3037bdae31c4f5db),
  release v0.3.34.481.7, archive SHA-256
  `ce4b656c638599d71afc4bb084418113517a4086541edd39cead2c16a9378252`.
- Its pinned upstream [OpenBLAS commit](https://github.com/OpenMathLib/OpenBLAS/tree/5137bb62b4ca24fa88873809b845ffc18e601256)
  resolves v0.3.34-481-g5137bb62. Source archive SHA-256
  `915a2f341e45f603df21ff0c45f59dcd04a4e855824163f83862b99cad8f37ce`.
- Both source archives collected. Compiler/runtime source and full
  build correspondence remain to be checked.

## Qt

All four installed PySide6 Essentials SBOMs match the published wheel.
The upstream SPDX document references QtBase `5af1a37e+HEAD` and QtSvg
`ce2d978+HEAD`. GitHub commit resolution confirms that these match the
v6.12.1 tag commits:
[QtBase](https://github.com/qt/qtbase/tree/5af1a37e31a869cd6eb8a73d82e2c71a450e6634)
and [QtSvg](https://github.com/qt/qtsvg/tree/ce2d9787bf7c6e4d9ab79b33b99ebbcfec7aef00).
The published upstream archive references are therefore better supported;
this does not rule out downstream patches or establish QtWayland,
QtImageFormats or ICU build correspondence. The upstream SBOM also
includes components not present in the frozen payload.

## Pillow and package SBOM collection

Pillow's wheel ships CycloneDX dependency records. The release tag also
includes `.github/dependencies.json` and the wheel build workflow. These
identify, among others, libjpeg-turbo 3.2.0, libtiff 4.7.2, libwebp 1.6.0,
libavif 1.4.2, Little CMS 2.19.1, OpenJPEG 2.5.4 and zlib-ng 2.3.3.
This is upstream wheel-level evidence; static and transitive dependencies
still need checking against the actual retained payload.

The Linux packaging script now retains upstream SPDX 2.x and CycloneDX
JSON documents from wheel dist-info directories (Pillow, cryptography,
PySide6 Essentials and Shiboken6). It records relative paths and SHA-256
in the native inventory. The desktop verifier checks required wheel
evidence, exact file set and hashes; it rejects missing, altered and
unexpected documents. On a disposable extracted candidate, the updated
verifier validated 168 ELF files and ten SBOM documents. Full source
suite: 388 tests, 2 skipped, 0 failures. The previous candidate remains
unchanged. No release approval follows from this work alone.
