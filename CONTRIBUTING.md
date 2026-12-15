# Contributing to FrameStat

Thanks for helping. Bug reports with a sample capture file are the most useful
contribution of all.

## Set up

```bash
git clone https://github.com/LathanTweaks/framestat
cd framestat
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e . pytest ruff mypy
```

## Before you open a pull request

```bash
ruff check .
ruff format --check .
mypy
pytest
```

All four run in CI on Linux, Windows and macOS.

## Guidelines

- Keep the runtime free of third-party dependencies.
- Add a test for every bug fix and every new input format. Real sample files go
  in `tests/fixtures/` with a note on where they came from and their license.
- Explain statistical changes in the pull request, with a reference if possible.
- Update `CHANGELOG.md` under "Unreleased".

## Releases

Maintainers bump `__version__` in `src/framestat/__init__.py`, move the
changelog entries under the new version, and push a `vX.Y.Z` tag. The release
workflow builds the package and creates the GitHub release.
