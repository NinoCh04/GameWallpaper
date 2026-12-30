# Third-party dependencies and distribution

The MIT license in this repository applies only to GameWallpaper's original source code. It does not relicense third-party software, game artwork, wallpapers, Steam, Wallpaper Engine, ChatGPT, or Gemini.

## Direct dependencies

The following packages are declared directly by this project. Their transitive dependencies may introduce additional notices and license terms.

| Dependency | Purpose | Upstream license information |
| --- | --- | --- |
| psutil | Process and system information | [Source and license](https://github.com/giampaolo/psutil) |
| PySide6-Essentials / Qt for Python | GUI and Qt runtime | [Qt for Python licensing](https://doc.qt.io/qtforpython-6/), [Qt open-source obligations](https://www.qt.io/development/open-source-lgpl-obligations) |
| keyring | Windows Credential Manager integration | [Source and license](https://github.com/jaraco/keyring) |
| Pillow | Image loading and processing | [Source and license](https://github.com/python-pillow/Pillow) |
| opencv-python-headless | Image processing | [Source and license](https://github.com/opencv/opencv-python) |
| NumPy | Image processing support | [Source and license](https://github.com/numpy/numpy) |
| PyInstaller | Build/packaging tool; its bootloader is included in packaged applications | [License and bootloader exception](https://pyinstaller.org/en/stable/license.html) |
| pip-audit | Separate CI-only dependency scanner, not bundled | [Source and license](https://github.com/pypa/pip-audit) |

## Contents of the Windows candidate

The build includes this notice, GameWallpaper's MIT LICENSE, the full GPLv3 and
LGPLv3 texts, CPython's license, and available copyright and license files from
the exact installed wheels under `licenses/`. `THIRD_PARTY_LICENSES.md`
distinguishes the runtime requirement closure from build/environment packages;
PyInstaller also contributes bootloader and runtime code under its
[distribution exception](https://pyinstaller.org/en/stable/license.html).
`BUILD_DEPENDENCIES.txt` records versions for security auditing and
`BUNDLED_NATIVE_FILES.txt` records the actual retained native files.
`NATIVE_LICENSE_INVENTORY.json` includes each native file's size, SHA-256,
component hint, matching installed-wheel RECORD and interpreter-installation entries, and PE file versions where available. `BUILD_RUNTIME.json` records the build interpreter and its OpenSSL version.
A match does not establish licensing of code linked into the binary.

GameWallpaper uses Qt Core, Gui, Widgets and Network. Qt's SVG, OpenGL and
platform/image/network plugins may also be present. We choose the LGPLv3 option
for eligible Qt/PySide6/Shiboken6 components. Qt Virtual Keyboard is GPLv3 or
commercial only and is not required: the build excludes it, unused PDF/QML/Quick
components and rejects unreviewed Qt binaries. See
[Qt licensing](https://doc.qt.io/qt-6/licensing.html) and
[Qt third-party licenses](https://doc.qt.io/qt-6/licenses-used-in-qt.html).
Qt and the bindings are copyright their respective contributors. No restriction
on modifying or replacing LGPL libraries, or reverse engineering for debugging
such modifications, is imposed by GameWallpaper. Keep the separately located
DLLs replaceable and compatible with the executable; users may also rebuild the
MIT-licensed application from source against compatible modified Qt libraries.

Native binaries may include OpenSSL, OpenBLAS, libffi, Pillow's compiled codecs,
Qt's bundled libraries (including Mesa's software renderer), and Microsoft C/C++
runtime. The standalone OpenCV FFmpeg video backend is excluded because this
application uses OpenCV for image inpainting, not video. This does not establish
that the remaining OpenCV extension contains no third-party code.
See the exact wheel notices where supplied and the upstream
[CPython license](https://docs.python.org/3/license.html),
[OpenSSL license](https://www.openssl.org/source/license.html),
[OpenCV licenses](https://github.com/opencv/opencv-python),
[NumPy license](https://github.com/numpy/numpy),
[FFmpeg legal information](https://ffmpeg.org/legal.html), and
[Microsoft redistribution terms](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files).
These components retain their own license terms. The build includes the
version-specific LLVM 3.6.2 license from the observed Mesa software renderer
and the upstream OpenSSL 3.5.9/3.5.10 license texts (byte-identical).
The supplemental Mesa/LLVM notices in
`licenses/native/Mesa-11.2.2-LLVM-3.6.2-SUPPLEMENTAL-NOTICES.txt` preserve the
Bison-generated parser exception and the LLVM MD5 source notices. The
published Qt renderer attribution identifies MIT/Khronos and Boost terms;
the retained LLVM release license requires preservation of notices and
disclaimers in binary distribution.
The CI source collection includes the upstream Mesa source and its notices.
See RELEASE_COMPLIANCE.md for the previous binary's provenance evidence.
The upstream notice report records resolved and unresolved attribution paths;
resolution is not a certification of all native license obligations.

## Additional attribution

This software is based in part on the work of the Independent JPEG Group.
Portions of this software are copyright © 2026 The FreeType Project
(https://freetype.org). All rights reserved.

Pillow's exact installed wheel license includes separate notices for its
bundled codecs, including Brotli, FreeType, HarfBuzz, Little CMS, libavif,
libjpeg-turbo, libpng, libwebp, OpenJPEG, TIFF, XZ Utils and zlib-ng.
The CPython installer license includes bzip2, libffi and other embedded-code
notices. The exact upstream OpenSSL 3.5.9/3.5.10 license texts are preserved.
The source-built NumPy wheel notices include its internal fallback routines.
PyInstaller's distribution exception permits packaging MIT application code;
it does not alter dependency license terms.

The private native-license-cleanup experiment collected additional pinned
upstream sources and verified a minimal source-built OpenCV with IPP and
FFmpeg disabled in run 52589523764. The OpenCV source and packaging patch
are preserved in the private source candidate. The same run traced the extra
OpenSSL 3.5.9 copies to the Windows runner's MySQL installation. The subsequent
candidate removes those copies with Qt's optional OpenSSL backend, while
retaining CPython's OpenSSL 3.5.10 and testing the Windows Schannel backend.
Run 52593604446 verified this change in the frozen candidate and confirmed
that all 76 native files match the inventory; see the native review. Earlier
and current candidates are not approved for public redistribution.

## Distribution gate — not yet a public release

The generated inventory and copied wheel texts are evidence, not certification.
Before public binary distribution:

- Review every retained native binary, including embedded third-party code and
  any packages whose wheel supplies no license text. Preserve the reviewed
  exact-version notices in the final candidate and inspect the resulting
  bundle. The official Mesa/LLVM supplier and attribution review is recorded
  in RELEASE_COMPLIANCE.md. The Microsoft runtime is an external prerequisite;
  review its redistribution rights separately only if it is bundled later.
- Verify LGPL replacement/relinking in the actual bundle.
- Make the complete corresponding sources and necessary build scripts available
  under the distributor's control, including any bundled LGPL native libraries
  (e.g. Qt and PySide6/Shiboken6). The generated
  DEPENDENCY_SOURCES.md identifies exact Qt/PySide6 upstream sources; upstream
  links alone are not a source offer. CI also collects hash-verified upstream
  archives and source notices. The official Qt/PySide source and build-script
  review is recorded in RELEASE_COMPLIANCE.md. For release, attach the matching
  complete source ZIP from the same build to the same public download page as
  the Windows ZIP, at no additional charge. Do not distribute the binary until
  that ZIP is available and its integrity has been checked.
- Review the dependency audit and outstanding security advisories.
- Confirm that no game artwork, user data or credentials are bundled.

See [Qt's LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations).
The MIT source license does not change any third-party terms.

For a candidate rebuild or replacement test, see [RELEASE_COMPLIANCE.md](RELEASE_COMPLIANCE.md)
in the source repository and distributed package. The CI test uses modified copies
of the loadable modules only; it is not legal certification or a test of every
compatible modified library.
