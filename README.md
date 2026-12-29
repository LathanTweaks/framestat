# FrameStat

**Did that tweak actually make your game smoother, or was it noise?**

FrameStat reads frame-time captures from PresentMon, CapFrameX, MangoHud and
plain CSV files, computes the numbers people care about (average FPS, 1% and
0.1% lows, 99th percentile frame time, stutter), and compares runs *before*
and *after* a change with statistics that treat each run as one sample.

[![CI](https://github.com/LathanTweaks/framestat/actions/workflows/ci.yml/badge.svg)](https://github.com/LathanTweaks/framestat/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

```text
$ framestat compare -b before_*.csv -c after_*.csv
Baseline: 5 run(s)   Candidate: 5 run(s)

Average FPS: 107.35 -> 114.60 fps (+6.7%, 95% CI +4.6% to +9.0%, p=0.008)  [better: improved]
99th percentile frame time: 10.49 -> 9.94 ms (-5.2%, 95% CI -7.1% to -3.4%, p=0.008)  [better: improved]
Stutter frames: 0.43 -> 0.36 % (-16.2%, 95% CI -33.8% to +4.3%, p=0.262)  [same: no detectable change]
```

*(Output from the synthetic demo runs in `examples/`, not from a real game.)*

## Why this exists

Performance advice for PC games is full of single before/after screenshots:
"+12 FPS after this registry tweak". Two runs of the same game on the same PC
routinely differ by several percent, so one run each way cannot tell a real
gain from luck.

Existing capture tools are excellent at *recording* (PresentMon, CapFrameX,
MangoHud, FrameView) and CapFrameX can chart runs side by side. What is missing
is a small, scriptable tool that answers the yes-or-no question with honest
statistics, works on any operating system, and can fail a CI job when
performance regresses.

FrameStat:

- **Uses runs, not frames, as samples.** Frames inside a run are highly
  correlated, so per-frame statistics are wildly over-confident. FrameStat
  reduces each run to one number per metric and compares the groups with an
  exact permutation test and a bootstrap confidence interval.
- **Refuses to guess.** With too few runs to ever reach significance (for
  example 3 vs 3 at alpha 0.05), it says so and tells you how many runs to record.
- **Reads what you already have.** PresentMon 1.x and 2.x CSV, CapFrameX
  session JSON, MangoHud logs, gzip-compressed files, or one number per line.
- **Has no dependencies.** Python standard library only.
- **Writes a self-contained HTML report** with frame-time charts and the
  comparison table; no scripts, no external requests.

## Install

```bash
# Install from the actual GitHub repository:
git clone https://github.com/LathanTweaks/framestat.git
cd framestat
python -m pip install .
```

Python 3.10 or newer. When a versioned release is available, its wheel and
source archive will be on [GitHub Releases](https://github.com/LathanTweaks/framestat/releases).
PyPI is not yet a published install source for this project. CI tests it on
Linux and Windows with Python 3.10, 3.11,
3.12 and 3.13.

## Desktop app (no terminal needed)

**Windows:** with Python 3.10+ (including Tcl/Tk) installed, download or clone
this repository and double-click `FrameStat.pyw`. You can also open the
installed `framestat-gui` application from Python's Scripts folder. On Linux
and macOS, run `framestat-gui` or `python -m framestat.desktop` from an installed
copy. Some Linux distributions package Tkinter separately (for example `python3-tk`).

Choose **Summary** to inspect one or more captures, or **Compare before / after**
to add separate baseline and candidate recordings. Optionally filter by
application or exclude warm-up and shutdown time, then click **Analyze recordings**.
Read the verdict and input warnings, copy the results, or save a standalone HTML
or JSON report. The app does not record game footage and does not upload your data. Desktop
exports require a new filename and never overwrite an existing file. JSON
reports include source paths; review them before sharing.
The command-line interface below remains available for scripts and automation.

## Quick start

1. Record **at least 4 runs** (5 is better) of the same scene before your change,
   and the same number after. Keep everything else the same. See
   [docs/capturing.md](docs/capturing.md) for tips.
2. Compare:

```bash
framestat compare -b "before_*.csv" -c "after_*.csv" --html report.html
```

Quoted wildcards work on Windows and Unix shells.

3. Read the verdict for each metric: **improved**, **regressed**,
   **no detectable change** or **not enough runs**.

Try it without a game:

```bash
python examples/make_demo_runs.py demo
framestat compare -b "demo/before_*.csv" -c "demo/after_*.csv" --html demo/report.html
```

An example report is in [docs/example-report.html](docs/example-report.html).

## Commands

| Command | What it does |
| --- | --- |
| `framestat summary FILE...` | Metrics for each run. `--json` and `--html FILE` available. |
| `framestat compare -b FILES... -c FILES...` | Before/after comparison with a verdict per metric. |
| `framestat metrics` | Lists metric names for `--metrics`. |

Useful options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--app NAME` | busiest non-compositor process | Use frames from this application only (e.g. `game.exe`). |
| `--trim-start SECONDS`, `--trim-end SECONDS` | `0` | Analyze only the complete frames inside a steady-state window, applied to every run. |
| `--metrics a,b` | `avg_fps,low1_fps,p99_ms,stutter_pct` | Metrics to compare. |
| `--alpha` | `0.05` | Significance level. |
| `--min-effect` | `1.0` | Changes smaller than this percentage never count as a change. |
| `--stutter-factor` | `2.0` | A frame is a stutter when it takes this many times the local median. |
| `--fail-on-regression` | off | Exit with status 1 if any metric regressed. |
| `--column NAME` | auto | Frame-time column for unusual CSV files. |
| `--seed` | `0` | Seed for resampling, so results are reproducible. |

Exit codes: `0` success, `1` regression found with `--fail-on-regression`,
`2` bad input or arguments.

## Supported inputs

| Source | How FrameStat reads it | Status |
| --- | --- | --- |
| PresentMon CSV (current columns) | `MsBetweenPresents` | Tested with PresentMon's own sample output |
| PresentMon 1.x CSV | `msBetweenPresents` | Tested with PresentMon's own sample output |
| PresentMon 2.x metrics CSV | `FrameTime` | Tested with PresentMon's own sample output |
| CapFrameX session JSON | `Runs[].CaptureData.MsBetweenPresents`, one run per entry | Tested with files built from CapFrameX's data model; not yet with a file saved by CapFrameX |
| MangoHud CSV log | `frametime` column (ms) | Tested with files built from MangoHud's log writer; set `log_interval=0` to log every frame |
| NVIDIA FrameView CSV | `MsBetweenPresents` | Not yet tested with a real file |
| Plain text / one column | one frame time in ms per line | Tested |

When a PresentMon file holds several processes, FrameStat uses the busiest
one that is not `dwm.exe` (the Windows desktop compositor) and tells you which
others it ignored. Use `--app` to pick one.

If a file from one of these tools does not load, please open an issue and
attach a sample.

## Metric definitions

- **Average FPS:** frames divided by total time (time-weighted, not the mean of per-frame FPS).
- **1% low / 0.1% low:** average FPS of the slowest 1% / 0.1% of frames.
- **P1 FPS:** 1000 divided by the 99th percentile frame time.
- **P99 frame time:** 99th percentile frame time, linear interpolation.
- **Stutter %:** share of frames longer than `--stutter-factor` times the median of
  the 21 frames around them. A slow scene is not counted, only sudden spikes.

## How the comparison works

For each metric FrameStat takes one value per run, then:

1. Computes the percentage change of the candidate mean over the baseline mean.
2. Runs a two-sided permutation test on the difference of means (exact when
   there are at most 50,000 arrangements, otherwise 20,000 random ones).
3. Builds a 95% percentile-bootstrap confidence interval for the percentage
   change by resampling runs within each group (10,000 resamples).
4. Reports **improved** or **regressed** only when `p <= alpha` *and* the change
   is at least `--min-effect` percent. Direction depends on the metric:
   higher FPS is better, lower frame time and stutter are better.

A metric with a zero baseline (such as zero stutter) cannot express a nonzero
change as a relative percentage. That percentage and its confidence interval
are reported as `n/a` in text/HTML or `null` in JSON; the raw metric difference
can still yield a statistically significant verdict.

It also warns when runs inside one group differ by more than 5% (coefficient
of variation), which usually means the test scene was not repeatable.

## Privacy and security

FrameStat never sends data anywhere and has no network code. It reads only the
files you pass it and writes only the report you ask for. HTML reports contain
no scripts and a Content-Security-Policy that blocks external requests. See
[SECURITY.md](SECURITY.md).

## Project

- [Changelog](CHANGELOG.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)
- [Code of conduct](CODE_OF_CONDUCT.md)

MIT licensed.
