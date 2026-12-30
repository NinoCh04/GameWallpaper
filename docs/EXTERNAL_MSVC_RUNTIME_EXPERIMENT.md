# External Microsoft runtime — private experiment

This is a test candidate, not an approved release. The standard build remains
unchanged. The experiment removes only the 54 specifically reviewed app-local
runtime paths from the previous main artifact (when present): 10 standard
Visual C++ DLL copies and 44 UCRT/API-set files. Unexpected Microsoft runtime
paths fail the experiment rather than being silently removed.

The renamed NumPy DLL `msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll` stays in
the bundle. Both NumPy's _multiarray_umath and _pocketfft_umath Windows
extensions import it by that exact name in the previous artifact. The build
records normal and delay PE import references in `EXTERNAL_MSVC_RUNTIME.json`.
This is still a Microsoft redistribution review item.

## Prerequisites and testing

- Windows 10 or 11 x64; install the current compatible Microsoft Visual C++
  v14 x64 Redistributable directly from [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
  The installed redistributable must support the toolset versions used by the
  dependencies. No installer is shipped or automatically installed.
- Build with `.\build_windows.ps1 -ExternalMsvcRuntime` from a prepared venv.
  On the `experiment/external-msvc-runtime` and `experiment/release-compliance`
  branches only, private Windows CI uses that switch.
- The frozen smoke test exercises Qt, OpenCV, NumPy FFT and checks the actual
  loaded standard runtime module paths against the Windows system directory.
  The existing Qt replacement probe also exercises the Windows platform.
- Inspect the new native inventory and external-runtime report. Then test
  normal startup and wallpaper switching on a clean Windows system with the
  redistributable installed. A CI runner is not a clean end-user environment.

No runtime DLL is modified, and no Windows system files are changed. This does
not resolve the remaining NumPy DLL redistribution question or any other
release-compliance gate. The audit and normal build remain unchanged.
