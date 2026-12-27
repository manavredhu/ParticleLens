# Dashboard release 3 — compatibility, reliability and performance

The reported Windows screenshot showed `counts is not iterable` and empty
charts/catalog. The first dashboard update served no `residual_bands`; the
newer Arctic client requires it. This incompatible client/server combination
reproduces the observed failure, although the exact state of the user's
installation could not be inspected directly.

## Changes
- Ship a complete matched project, not a sequence of overlays.
- Explicit version negotiation on metadata and validation of aggregate payload
  before rendering. Version mismatch/missing bands produce actionable errors.
- Prevent stale responses from overwriting newer selections; cancel superseded
  requests; disable page/filter actions during loading; clear stale event
  details and retain prior verified results on a failed filter.
- Cache 16 aggregate cohorts and 48 event details; reuse aggregate SQL across
  pages and sort changes, combine residual counts into the stats scan,
  preload static assets, coalesce pointer/wheel rendering, cap Canvas pixel
  count, stop orbit when the viewer leaves the viewport, and use binary
  search for histogram tooltip bins.
- Correct longitudinal XZ preset orientation; preserve row keyboard selection.
- Loopback Host/Origin validation, cross-site request rejection, bounded and
  allowlisted query parameters, no-store and defensive response headers.
- Strict UTF-8 reads in report tests on Windows.

## Measured performance (full snapshot, same machine)
30 successive page queries, same cohort and width, deterministic event sort.
This measures Python/SQL work, not HTTP latency or browser frame rate.

| Version | Median (ms) | Max (ms) |
| --- | ---: | ---: |
| Previous | 19.91 | 37.22 |
| New, no cache | 19.34 | 26.69 |
| New, with cache (1 miss, 29 hits) | 1.89 | 19.01 |

Approximately 10.5x faster median for this repeated-cohort workload. Cold
queries are not expected to see the same speedup. No dataset or scientific
decision rules were changed.

## Boundaries
Real local HTTP integration is tested with the deployed JS and DOM/Canvas
test doubles in Node; no full browser/GPU or Windows performance measurement
was possible in the development environment. The local service is not
designed for a public network and this is not an exhaustive security or
dependency-vulnerability audit. A Windows smoke check is still required.

## Verification record

Fresh archive extraction in a temporary folder, using the already installed
locked Python environment (Python 3.12, DuckDB 1.4.4, NumPy 2.2.6):
- Ruff check: all checks passed; Ruff format check: 18 files already formatted.
- pytest -W error: 61 passed in 12.63s, including real API integration with
  the frontend and both snapshots.
- Node syntax, DOM/Canvas interaction, old-server and missing-bands checks: PASS.
- Sample and cached CLI analyses: PASS (10,000 and 100,000 events).
- Sample and cached dashboard CLI launch plus actual HTTP / frontend interaction:
  PASS for both.
- Regenerated summary, precision, quality rules, fault experiments and status
  exactly match the corresponding committed audit JSON in both modes.
- New offline dependency installation could not complete: wheels were absent
  from this environment's uv cache and external package download was unavailable.
  The extracted code was verified with the previously installed locked environment.
