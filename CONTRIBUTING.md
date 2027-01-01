# Contributing to GameWallpaper

Thank you for considering a contribution to GameWallpaper. Bug reports, carefully scoped feature proposals, documentation improvements, translations and code contributions are welcome.

Please read this guide before opening an issue or pull request.

## Before you start

- Search [existing issues](https://github.com/NinoCh04/GameWallpaper/issues) and pull requests to avoid duplicates.
- For a bug, use the **Bug report** issue form and include the affected version, operating system, desktop session (Linux), steps to reproduce and relevant redacted logs.
- For a feature, use the **Feature request** form. Explain the problem and intended outcome before proposing an implementation.
- For substantial changes, open an issue first so the scope and approach can be discussed.

## Ways to contribute

You can help by:

- Reproducing and documenting bugs.
- Improving documentation, installation guidance and translations.
- Proposing or implementing focused features.
- Adding regression tests for fixed bugs.
- Testing supported Windows and Linux configurations and reporting the exact environment.

GameWallpaper is an independent project. Do not submit copyrighted game artwork, proprietary assets, credentials, API keys, personal data or logs containing secrets.

## Development setup

### Windows

1. Install Git and Python 3.14.
2. Clone the repository and create a virtual environment:
   ```powershell
   git clone https://github.com/NinoCh04/GameWallpaper.git
   cd GameWallpaper
   py -3.14 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements-build.txt
   ```
3. Run the test suite:
   ```powershell
   python -m unittest discover -s tests -v
   ```
4. For a local Windows application build, follow the instructions in the README and the release-compliance documentation. A passing test suite alone does not qualify a build for release.

### Linux

For Linux development, use the Linux beta tag and its technical guide as the reference for platform-specific setup. Install the Python version and dependencies documented for that revision, then run:

```bash
python -m unittest discover -s tests -v
```

Linux support is still evolving. Test and describe the actual desktop environment, session type, display server and wallpaper backend used. Do not describe an untested desktop/backend combination as supported.

## Making changes

1. Fork the repository.
2. Create a focused branch from the relevant base.
3. Keep changes scoped to one issue or concern where practical.
4. Add or update tests when behavior changes.
5. Update documentation when commands, options, platform support or user-visible behavior changes.
6. Run the relevant tests and inspect the final diff.
7. Push your branch and open a pull request against `main`.

Use clear commit messages and explain **why** a change is needed, not only what files it modifies.

## Pull request expectations

A pull request should:

- Describe the problem and the proposed solution.
- Link the related issue, if one exists.
- List the platforms and configurations actually tested.
- Include test results, or explain why tests could not be run.
- Include screenshots or short recordings for meaningful UI changes, without exposing personal information.
- Mention documentation, compatibility, security, licensing or migration implications.
- Avoid unrelated formatting changes and generated build output.

Do not include release binaries, local caches, virtual environments, credentials or private user data in a pull request.

## Security issues

Please do not report exploitable vulnerabilities in public issues. Follow [SECURITY.md](SECURITY.md) for responsible disclosure instructions.

## Project scope and review

GameWallpaper supports different platform-specific capabilities. A change that works on one operating system or desktop environment may not work on another. Maintainers may ask for additional evidence, tests or a narrower implementation before accepting a contribution.

Opening a pull request does not guarantee that it will be merged. Contributions are reviewed for correctness, maintainability, compatibility, security, licensing and fit with the project's goals.

By participating, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

Thank you for helping improve GameWallpaper.
