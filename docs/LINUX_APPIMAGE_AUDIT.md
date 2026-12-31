# Linux AppImage: initial native inventory and compatibility review

Status: **development only; not approved for public binary release**.
This review concerns the exact 146,479,608-byte x86_64 AppImage built from
commit `e605d731a6c83447305ba561d6138a6f024e6b0c` on Debian 13.
SHA-256: `40545fcf73310024b8d5c12aa327009903c127f0c16b5a1f66d9b6b4a763db39`.
The original package was not modified.

## Measured compatibility

The extracted AppDir has 267 regular ELF files (symlinks excluded). The
largest required numeric GLIBC symbol version in the payload is **2.39**
(`libsystemd.so.0`); 29 bundled files require versions greater than 2.35.
This is a conservative whole-payload bound, not proof that all those plugins
load at startup. The first AppImage passed its offscreen smoke test and
contains Qt Wayland and XCB platform plugins; real desktop operation was
reported on Omarchy/Hyprland. Other desktops are not certified.

| Target | Status for this exact AppImage |
| --- | --- |
| Omarchy / Arch Hyprland | Developer reported successful real use |
| Debian 13 | Offscreen package smoke passed |
| Ubuntu 24.04 / Mint 22 (GLIBC 2.39 base) | ABI version potentially compatible; real test pending |
| Debian 12 (GLIBC 2.36), Ubuntu 22.04 / Mint 21 (GLIBC 2.35) | Whole-payload GLIBC gate not met; do not advertise support |
| Fedora, openSUSE | Check installed ABI and test desktop; not validated |
| Musl-based distributions / ARM | Outside this initial x86_64 glibc target |

The AppImage still resolves host libc, libm, loader, EGL, GL, DRM, XCB and
Wayland libraries, among other system interfaces. The audit lists DT_NEEDED
names not found in the payload; this is not a loader-resolution proof and
does not cover libraries loaded with dlopen. FUSE or extract-and-run is
required to start the package.

Target GLIBC 2.35 for an older-base future build, aiming at Ubuntu 22.04
and newer (not a compatibility promise). Use a clean x86_64 build system
with that glibc generation and Python >=3.12 (NumPy 2.6.0 requires it;
the distribution's default Python might be too old). Do not copy newer
host system libraries into the older environment. Build inputs, toolchain
and package versions must be recorded, and the final candidate must pass the
ABI gate and real GNOME, Plasma, Xfce and Hyprland tests as appropriate.

## Exact payload provenance and licensing

128 ELF files match installed wheel bytes, 55 match files in the CPython
3.12.16 runtime, 83 match host libraries by hash, and the generated
PyInstaller executable has no exact whole-file match (it contains the
application archive). The build's dpkg database did not identify the host
library packages; matching their bytes is not enough to identify source
packages, downstream patches or exact licenses.

| Component | Evidence and remaining work |
| --- | --- |
| Qt/PySide6/Shiboken 6.12.1 | Wheel byte matches; LGPL/GPL terms and full corresponding source, module/plugin attribution, replacement/relink instructions still required. Wheel notice collection returned zero files for PySide6 and Shiboken. |
| CPython 3.12.16 | Interpreter/dynamic module byte matches; capture exact interpreter distribution build provenance, PSF and embedded third-party notices. |
| NumPy 2.6.0 | Wheel includes OpenBLAS and associated native runtime. Verify exact source/build and notices, including any GCC runtime exceptions. |
| OpenCV 4.14.0.94 | Default Linux wheel contains FFmpeg, codec libraries, OpenSSL and build info indicates IPP/ITT and other unused components. A reduced source build with only core/imgproc/photo/Python should be investigated and validated on Linux, using the existing Windows experiment as guidance, not assuming its Windows-specific script works on Linux. |
| Pillow 13.0.0 | Wheel license is available, but bundled codec provenance, attribution and the recorded advisory still require review. |
| Host libraries | 83 byte matches; includes libsystemd, GTK, GLib, graphics, crypto and other packages. Build in an environment with complete package/source metadata; retain required notices and corresponding source where applicable. |
| AppImage type-2 runtime | Exact supplied runtime SHA-256 `617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46`. Runtime source is MIT-style; statically linked dependencies have separate obligations. Capture the precise runtime build and its dependency notices/sources. |
| Other Python packages and PyInstaller | Collect exact installed distribution notices, PyInstaller bootloader exception, and remaining embedded/transitive components. |

The initial package includes only base notices and some automatically
collected wheel notices; it is **not** a complete third-party distribution
notice bundle. A subsequent build now collects available notices from the
runtime dependency closure and PyInstaller, adds the GPL/LGPL texts, and
embeds an ELF inventory and supplied runtime hash. Zero-notice entries and
unknown origins remain explicit; they are not approvals.

## Reproduce the checks locally (no GitHub Actions)

Run from the root of the repository, using a build venv with binutils/readelf:

```bash
# Audit an already extracted candidate, without running any payload executable.
.venv/bin/python -m scripts.audit_linux_appimage /path/to/squashfs-root \
  --compare-build-inputs --max-glibc 2.35 > native-audit.json

# Future older-base development build (trusted local tooling, no network in script).
.venv/bin/python -m scripts.build_linux_appimage --build \
  --appimagetool /path/to/appimagetool --runtime-file /path/to/runtime-x86_64 \
  --max-glibc 2.35
```

The existing package correctly fails the 2.35 check and passes the numeric
2.39 check. The new build audit was run against its extracted files:
available notices were collected and the 2.35 rejection was exercised; no
new AppImage was produced. The embedded report is at
`usr/share/doc/gamewallpaper/NATIVE_INVENTORY.json` in future candidates.

The remaining public release gates are exact corresponding-source and
notice completeness, independent runtime license review, older-base build,
native desktop testing, Windows regression testing, security review and
explicit publication approval.

References:
- https://docs.appimage.org/reference/best-practices.html
- https://www.qt.io/development/open-source-lgpl-obligations
- https://github.com/AppImage/type2-runtime
- https://packages.ubuntu.com/noble/libc6
- https://packages.debian.org/bookworm/libc6
