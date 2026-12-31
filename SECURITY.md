# Security policy

GameWallpaper is a community project and has not undergone an independent security audit. Windows 1.0 is the public stable release. Linux 1.1 is in private beta development.

## Reporting vulnerabilities

Use the repository's private vulnerability reporting feature if available. Do not post credentials, personal file paths, private logs, or exploitable vulnerability details in public issues. If private reporting is unavailable, open an issue requesting a private contact channel without including sensitive details.

## Local data and external services

- Steam API keys are optionally stored in Windows Credential Manager and are not written to the application configuration or intentionally logged.
- Steam artwork and Workshop searches contact Steam endpoints. ChatGPT and Gemini open in the user's browser; images are only uploaded when the user explicitly attaches them there.
- Local logs may contain game identifiers or activity. Review and redact logs before sharing them.
- Workshop content is third-party content. Review items before assigning them; GameWallpaper does not certify third-party projects.

## Dependency checks

CI audits the exact versions recorded in `dist/GameWallpaper/BUILD_DEPENDENCIES.txt`
using pip-audit in a separate environment. It uploads the JSON audit even when
vulnerabilities fail the workflow. The private build artifact is produced first
for inspection, not approved for redistribution. Do not merge a failing audit
without reviewing the findings and documenting an explicit release decision.

A clean dependency scan does not guarantee that the application is free of
vulnerabilities or that bundled native libraries have been audited.

### Known dependency advisory (reviewed 2026-12-28)

Pillow 13.0.0 is affected by [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). As of this review, no patched version has been published. The issue concerns specific integer ImageMath division or modulo operations on untrusted image data; GameWallpaper does not call ImageMath, based on a review of its source. This is a preliminary applicability assessment, not an assertion that Pillow is vulnerability-free. Do not ignore the advisory in automated scans. Reassess the issue when updating Pillow or when introducing new image-processing operations, and upgrade to a fixed release once available.

### Native dependency review (2026-12-28)

The previous Windows candidate (PR #6, commit b8dee058) contained CPython
3.13.17 and two OpenSSL DLL pairs with PE version 3.5.9. The Python SSL and
hash extensions import the Python-named pair. Qt can load its own OpenSSL
backend. A Python package audit does not cover these native components.

- CPython [3.13.18](https://www.python.org/downloads/release/python-31318/)
  is a security-only, source-only release. The candidate CI targets
  [3.14.11](https://www.python.org/downloads/release/python-31411/), for which
  Windows installers are published. Its official
  [Windows SBOM](https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe.spdx.json)
  records OpenSSL 3.5.10. The Windows candidate built on 2026-12-27 was checked: CPython 3.14.11
  and its libssl/libcrypto pair are 3.5.10. The Qt-side OpenSSL x64 pair
  remains 3.5.9. This is a risk reduction, not a complete fix.
- The [OpenSSL 3.5 advisories](https://www.openssl-library.org/news/vulnerabilities-3.5/index.html)
  include fixes after 3.5.9, and December advisories list 3.5.11 as a fixing
  version. Review each retained native OpenSSL DLL in the actual artifact
  independently, including any Qt-provided copies. Do not swap arbitrary DLLs.
- [Qt CVE-2026-124650](https://www.qt.io/blog/security-advisory-cve-2026-124650-qt)
  affects Qt 6.12.1; the app does not import untrusted font files or register
  application fonts. This is a limited applicability observation, not a fix.
  Reassess upon a new Qt release and update the reviewed source manifest.
- The inspected Windows candidate did not contain `PIL/_imagingmath` and the
  app does not call ImageMath. Keep the existing Pillow audit failure and
  upgrade only when a published fixed version is verified.

The candidate's Windows tests and build succeeded, while pip-audit still
reported one unresolved advisory in 19 packages. No audit exceptions are used.
Source-only publication, if approved, is separate from distributing an executable;
the public source workflow does not upload frozen Windows binaries.
Do not publish binaries while security findings are unreviewed. A passing package audit
does not clear the native inventory or the manual release gate.

### Private Windows RC follow-up (2026-12-29)

Run 52593604446 removed the runner-provided OpenSSL 3.5.9 pair and Qt's optional
OpenSSL backend. The frozen smoke confirmed Windows Schannel and CPython
OpenSSL 3.5.10 initialization; the remaining two OpenSSL DLLs match the build
interpreter. The minimal source-built OpenCV omits FFmpeg and IPP; the NumPy
source wheel includes no app-local Microsoft runtime. This does not resolve
other native advisories or imply an independent security audit. The exact
pip-audit output for this run reports one unresolved advisory, Pillow
CVE-2026-137940, with no fix listed. The scan remains enabled and fails on that
finding. The owner previously elected to continue private testing despite the
known advisory; final public release approval remains a separate decision.

## Linux beta candidate review (2026-12-31)

The private reduced Linux AppImage uses Python 3.12.16 and a minimal source-built OpenCV 4.14.0.94 without bundled FFmpeg. Its 168 ELF files were inventoried and checked against the Ubuntu 22.04 userspace loader. This is a compatibility check, not a vulnerability scan. The Python dependency audit checked 18 distributions and reported the previously reviewed Pillow advisory. ImageMath was absent from the application source, frozen module archive and native payload. Retain the finding in audit output; do not block development solely on this previously reviewed advisory.

The Linux native security review remains incomplete. Windows-specific Schannel and DLL findings must not be extrapolated to Linux. Review the actual final ELF inventory, including Qt, ICU, CPython, OpenSSL, NumPy/OpenBLAS, Pillow codecs and the AppImage runtime, against vendor advisories before distribution. See [the private beta review](docs/LINUX_BETA_REVIEW.md). Host-provided desktop libraries are maintained by the user's distribution. Recheck the final packaged artifact after rebuilding.

### Linux wheel and native TLS follow-up (2026-12-31)

The frozen `_ssl.cpython-312-x86_64-linux-gnu.so` and
`cryptography/hazmat/bindings/_rust.abi3.so` match their build
environment files byte for byte. Neither ELF declares a dynamic
libssl/libcrypto dependency. The matching environment reports OpenSSL
3.5.10 for CPython and OpenSSL 4.1.1 for cryptography. Updating a host
OpenSSL package alone does not replace these two embedded copies.

The vendor's [29 December 2026 advisory](https://www.openssl-library.org/news/vulnerabilities-4.1/index.html)
lists low-severity CVE-2026-107495 as affecting both versions, fixed in
3.5.11 and 4.1.2 respectively. No application source directly uses the
affected CCM API; this does not establish that all dependency paths are
unaffected. The PyPI metadata checked on 31 December still reports
cryptography 51.0.1, Pillow 13.0.0 and PySide6 Essentials 6.12.1 as latest.
No fixes are claimed. Recheck exact interpreter and wheel availability,
update as compatible releases appear, and reassess the final binary.

Upstream wheel SBOMs are now preserved and hash-checked by the Linux
build and verification tooling. They supplement the actual native
inventory, not replace it. The unchanged development executable is
not the final beta. See [wheel provenance](docs/LINUX_WHEEL_PROVENANCE.md).

### Targeted prepublication review (2026-12-31)

The vendor's December 22/29 OpenSSL advisories also cover specialized DTLS, RSA X9.31 and other uncommon API paths. See https://openssl-library.org/news/secadv/20261229.txt and https://www.openssl-library.org/news/vulnerabilities-4.1/index.html . The vendor explicitly excludes normal TLS from the CCM issue. This reduces concern for ordinary HTTPS artwork downloads but does not establish blanket non-reachability. PyPI still lists cryptography 51.0.1 and PySide6 6.12.1 at review time. No binary patch or full native vulnerability clearance is claimed. Update embedded OpenSSL through compatible upstream builds when available. The final candidate retains the known findings; release approval must explicitly acknowledge residual risk. The owner waived further manual desktop tests, not security or license obligations.
