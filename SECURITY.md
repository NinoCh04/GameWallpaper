# Security policy

GameWallpaper is a community project and has not undergone an independent security audit. Use the latest available release and check this page for known issues.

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

### Security review — 2026-12-30

The latest reviewed Windows candidate uses Pillow 13.0.0, PySide6 Essentials and Shiboken6 6.12.1, and CPython 3.14.11 with OpenSSL 3.5.10. On this date the reviewed Pillow and Qt for Python package series had no newer published Windows wheels, and the CPython 3.14 Windows installer had not incorporated OpenSSL 3.5.11. Recheck before publication.

| Component | Known findings | Applicability and mitigation |
| --- | --- | --- |
| Pillow | [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), no fixed release listed | ImageMath integer arithmetic; no direct calls in GameWallpaper. The inspected executable did not contain the native _imagingmath extension. The packaging script now explicitly excludes ImageMath and checks that its native extension is absent. This guard must also pass in the final Windows build. |
| Qt 6.12.1 | [CVE-2026-124632, CVE-2026-124650, CVE-2026-149259 and CVE-2026-149248](https://www.qt.io/security-advisories) | The first two affect font rendering. No direct arbitrary font registration/loading was identified, but Qt GUI is present and the risk is not eliminated. Remote Objects and Interface Framework (the latter two findings) are not shipped in the inspected executable. |
| OpenSSL 3.5.10 | [CVE-2026-136763, CVE-2026-107495, CVE-2026-133887, CVE-2026-72896, CVE-2026-120664 and CVE-2026-95690](https://www.openssl-library.org/news/vulnerabilities-3.5/index.html); fixed in 3.5.11 | Findings concern specific GOST server renegotiation, CCM, explicit X9.31 RSA padding, RFC3779 certificate processing and DTLS configurations. No direct use of these specialized paths was identified in the application. The app uses outbound HTTPS with normal certificate verification; Qt uses Windows Schannel rather than bundling a second OpenSSL pair. |

References: [Pillow releases](https://pypi.org/project/Pillow/), [PySide6 Essentials releases](https://pypi.org/project/PySide6-Essentials/), [CPython 3.14.11](https://www.python.org/downloads/release/python-31411/), [official Windows SBOM](https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe.spdx.json).

These observations describe the inspected artifacts and direct code use; they are not proof that indirect dependency paths cannot be exploited. The retained audit reports one unresolved Pillow finding across 19 audited packages. Package scans do not cover all native libraries. The audit remains enabled and fails on the finding; no exceptions have been introduced. Native issues remain disclosed even if the Python scan passes. Use verified upstream updates, not arbitrary DLL replacement.

The reviewed versions may be retained for private candidate validation. Public binary distribution remains subject to explicit risk acceptance, final inventory and scan review, corresponding-source availability, and clean Windows validation. Reopen this assessment if a dependency changes or a fix is published. GameWallpaper has not received an independent security audit.
