# Capturing runs that can be compared

FrameStat can only be as good as the runs you give it.

1. **Use a repeatable scene.** A built-in benchmark, a fixed replay, or the same
   walk through the same area. Avoid open-world sections with changing traffic
   or weather when you can.
2. **Record the same length every time.** 30 to 60 seconds is usually enough.
3. **Record at least 4 runs per side, ideally 5 or more.** With 3 runs each, no
   permutation test can reach p < 0.05, and FrameStat will say "not enough runs".
4. **Alternate when possible:** before, after, before, after. This spreads slow
   drifts (heat, background updates) across both groups.
5. **Use a fresh recording for each run.** FrameStat rejects a file reused in
   either group, including links to the same file. A separately copied file is
   still the same recording, not a new run.
6. **Change one thing at a time.**
7. **Let the game warm up** (shader compilation, streaming) before the first run,
   or throw the first run away.

## Exclude warm-up and stopping the capture

If a capture starts before the benchmark or ends after it, decide on the
trim window **before** looking at results, and use the same window for
every run. For example, discard the first five seconds and final two:

```text
framestat compare -b "before_*.csv" -c "after_*.csv" --trim-start 5 --trim-end 2 --html report.html
```

FrameStat applies the window separately to each run, including every run in
a CapFrameX session. It keeps only complete frame intervals, calculated
from the cumulative duration of valid frames. This is measurement time,
not wall-clock time: skipped/corrupt rows and sampled MangoHud logs can
make it diverge from wall time. The terminal, HTML and JSON output show
how many frames each window retained. If fewer than two remain, the command
fails instead of comparing a different subset of runs.

## Tools

- **PresentMon (Windows):** `PresentMon --process_name game.exe --timed 60 --output_file run1.csv`
- **CapFrameX (Windows):** save the capture; FrameStat reads the session `.json` file.
- **MangoHud (Linux):** set `log_interval=0` so every frame is logged, then use the CSV it writes.
