# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please report security problems privately through GitHub:
**Security → Report a vulnerability** on this repository
(private vulnerability reporting). Do not open a public issue.

You should get a first reply within 7 days. Once a fix is released, the report
is credited in the changelog unless you ask otherwise.

## Scope and design

FrameStat reads untrusted files, so these are treated as security bugs:

- crashes or hangs caused by a crafted input file,
- excessive memory use beyond the configured input size limit
  (512 MiB by default, also applied after gzip decompression),
- HTML reports that run script or load external resources
  (all text is escaped and reports carry a restrictive Content-Security-Policy).

FrameStat has no network code and no runtime dependencies.
