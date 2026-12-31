# Linux x86_64 desktop AppImage (private development)

This profile targets desktop systems with GLIBC up to 2.35 required by
the payload. It uses the host's desktop stack and keeps Python, PySide,
Qt and wheel-specific libraries in the AppImage. A GLIBC check alone is
insufficient. An intermediate wheel built with GCC 14 passed the GLIBC
check but failed to load on the Ubuntu 22.04 userspace because it needed
CXXABI_1.3.15. The desktop profile also enforces CXXABI 1.3.13 and
GLIBCXX 3.4.30 ceilings. These are maximum required symbol versions,
not claims of support for every distribution.

## Trying the candidate

Make the downloaded file executable and run it from its directory.

```bash
chmod +x GameWallpaper-1.1-dev-x86_64.AppImage
./GameWallpaper-1.1-dev-x86_64.AppImage
```

If FUSE is unavailable, prefix the launch command with
`APPIMAGE_EXTRACT_AND_RUN=1`. Run with `--smoke-test` for a headless check.
Test with a supported wallpaper backend already installed. No Python
environment is required by the end user. The host still needs graphics,
font, XKB, Wayland or X11 libraries and an appropriate wallpaper service.
For X11 include libxcb-cursor, libxcb-icccm, libxcb-image, libxcb-keysyms,
libxcb-render-util and libxkbcommon-x11. Optional GTK integration uses GTK 3.
See the extracted inventory for the precise direct dependencies.

## Local build

Use a fresh disposable build venv with Python 3.12, binutils, a C/C++
toolchain and zlib development headers. Prefer a native Ubuntu 22.04
builder with the required Python version and headers. The development
experiment uses Debian 13 with GCC/G++ 11.2.0 from Jammy for OpenCV
and a Jammy sysroot for compiler and linker flags. It is not a fully
isolated or bit-reproducible Ubuntu build.

Run from the repository root. Set TOOLS to the absolute directory holding
trusted appimagetool and type-2 runtime executables, and NATIVE_SOURCES to
the absolute directory containing the reviewed native source archives. Use a new work
directory for each build. Do not reinstall the stock OpenCV wheel after
building the minimal one.

```bash
set -eu
python3.12 -m venv .build-linux
. .build-linux/bin/activate
work="$(mktemp -d)"
python -m pip install -r requirements-build.txt cmake==3.31.10 ninja==1.13.2 \
  scikit-build==0.19.1 wheel==0.48.0 setuptools==84.2.1
# Only for the sysroot experiment, set JAMMY to a prepared absolute path.
if [ -n "${JAMMY:-}" ]; then
  export CC="$JAMMY/usr/bin/gcc-11" CXX="$JAMMY/usr/bin/g++-11"
  export CFLAGS="--sysroot=$JAMMY" CXXFLAGS="--sysroot=$JAMMY" LDFLAGS="--sysroot=$JAMMY"
fi
python -m scripts.build_linux_cv "$work/cv"
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests
mkdir "$work/qt"
python - "$work/qt" <<'PY'
from pathlib import Path
import sys
from scripts.collect_qt_sources import get_archive
from scripts.linux_portable import desktop_qt_archives
for item in desktop_qt_archives():
    get_archive(Path(sys.argv[1]), *item)
PY
curl -fsSL https://raw.githubusercontent.com/AppImage/type2-runtime/fedfad5/LICENSE \
  -o "$work/qt/runtime-fedfad5.txt"
# Copy the reviewed archives from the private source collection.
# Their SHA-256 values are checked during packaging.
for archive in fuse-3.15.0.tar.xz squashfuse-0.5.2.tar.gz icu4c-73_2-src.tgz; do
  cp "$NATIVE_SOURCES/$archive" "$work/qt/"
done
image="$work/GameWallpaper-1.1-dev-x86_64.AppImage"
APPIMAGE_EXTRACT_AND_RUN=1 python -m scripts.build_linux_appimage --build \
  --appimagetool "$TOOLS/appimagetool-x86_64.AppImage" \
  --runtime-file "$TOOLS/runtime-x86_64" --max-glibc 2.35 \
  --desktop-sources "$work/qt" --output "$image"
python -m scripts.verify_linux_desktop "$image"
if [ -n "${JAMMY:-}" ]; then
  python -m scripts.verify_linux_desktop "$image" --sysroot "$JAMMY"
fi
```

The sysroot must include the dynamic loader, development headers,
toolchain and desktop runtime dependencies. Keep symlinks inside that
tree, including the loader under lib64. The verifier executes the supplied
image and loader. Only use trusted local builds and sysroots. It checks
ELF hashes and version requirements after extraction, inspects dependency
resolution with the selected loader and runs the frozen executable offscreen.
The host kernel, CPU, filesystem and configuration remain active. This does
not test FUSE, a real compositor, the system tray or a running game.

## Review before release

Keep the OpenCV source archive, patch, wheel and build record from the
work directory. Preserve the five Qt/PySide archives and runtime provenance. See [the beta review](LINUX_BETA_REVIEW.md) for the additional source archives and remaining issues.
The embedded desktop-profile.json and NATIVE_INVENTORY.json under
usr/share/doc/gamewallpaper record the removed host libraries, source
notice checks, Python package notices and binary inventory. These checks
do not establish exact source correspondence for downstream builds.
Review Qt, ICU, NumPy, Pillow, Python and static runtime dependencies,
provide the required sources and notices, and complete security and real
desktop testing before public distribution.

## Candidate verification, 2026-12-31

- GameWallpaper-1.1-dev-x86_64.AppImage, 79,972,856 bytes.
  SHA-256 `09aa5a9b9ee3d1ccce107e1ae39aadccc58bf6b3173e99961655550290fb266c`.
- Python 3.12.16 and PyInstaller 6.22.3. Minimal OpenCV 4.14.0.94 wheel
  SHA-256 `f5de99e0b2b229698021d003cb0864f93e1daf8d16b09bf6d7438043992d1ef2`.
  Nonempty mask inpainting passed. No OpenCV RPATH or RUNPATH.
- 83 host libraries removed from staging. 59 Qt/PySide references resolved
  across the four archives. PySide6 Essentials and Shiboken lack individual
  wheel notices. Keep the upstream source notices under review.
- 168 ELF hashes matched. Maximum requirements GLIBC 2.35,
  GLIBCXX 3.4.30, CXXABI 1.3.13. Ubuntu 22.04 loader checked 167 dynamic
  dependency lists and 114 library initializations during offscreen startup.
- Normal launch with an empty temporary home reached the expected missing
  wallpaper backend warning and remained active until the eight-second timeout.
  A disposable extracted copy also loaded a marked copy of Qt Core. This only
  checks loading a modified file, not a rebuilt Qt distribution.
- Developer subsequently confirmed startup, game discovery and artwork, retained associations and settings, automatic switching and restoration with this reduced candidate on Omarchy. Other desktop sessions remain unverified.
