# Changelog

All notable changes are listed here. This project follows
[Semantic Versioning](https://semver.org/) and the format of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Trim warm-up and shutdown by elapsed capture time with `--trim-start` and
  `--trim-end`. Reports record the trim window and how many frames it kept.

### Fixed
- Expand wildcard inputs when the shell does not, so the quick start also
  works on Windows.
- Reject capture files reused within or across comparison groups instead of
  counting them as independent runs.
- Reject non-finite comparison settings and use the stated significance cutoff
  when the p-value exactly equals alpha.

## [0.1.0] - 2026-12-15

### Added
- `summary` and `compare` commands, plus `metrics` to list metric names.
- Readers for PresentMon CSV (current, 1.x and 2.x columns), CapFrameX session
  JSON, MangoHud CSV, plain lists, and gzip-compressed versions of these.
- Metrics: average FPS, 1% and 0.1% lows, P1 FPS, median and P99 frame time,
  stutter percentage.
- Run-level comparison with an exact or Monte Carlo permutation test and a
  bootstrap confidence interval; "not enough runs" when significance is impossible.
- Self-contained HTML reports and JSON output.
- `--fail-on-regression` for CI use.
