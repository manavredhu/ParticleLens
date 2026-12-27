# ParticleLens final self-audit

Verification completed on 2026-12-27 using Linux and Python 3.12.16,
DuckDB 1.4.4, NumPy 2.2.6, pytest 8.4.2 and Ruff 0.14.10.
The installation was actually repeated in a new temporary directory.

## Acceptance checklist

| Check | Observed result |
|---|---|
| Official live source | 100,000 events; SHA-256 matched pinned uncompressed upload byte-for-byte |
| Full cached run | PASS, 100,000 records, 37 runs |
| Offline sample | PASS, 10,000 records, 36 runs |
| Lint | All checks passed |
| Format | 16 Python files already formatted |
| Unit and integration | 42 passed in 5.47 seconds; warnings treated as errors |
| Fault detection | 13/13 defined controlled scenarios detected in each successful audit |
| Fresh environment setup | PASS, lockfile used, copy mode, no installation warning in final run |
| Exact reference outputs | Full/sample JSON and HTML byte-for-byte identical on clean replay |
| Final live analytical replay | All summaries, precision results, quality rules, histograms, cohorts, run statistics, fault experiments and worst events matched cached analysis |
| Report inspection | Parsed HTML, six non-empty tables and one SVG on full/sample; no JS or external assets; actual SVG preview rendered and visually checked |
| CI | Workflow included for Linux/Windows, Python 3.11/3.12; remote GitHub Actions not run because repository was not published |

Actual clean-room terminal output is in verification-log.txt. Initial
dependency install had a harmless cross-filesystem hardlink warning; the
final README/CI install uses copy mode and emitted no such warning.
An ancillary Inkscape SVG-to-PNG preview export had environment GTK warnings;
the rendered preview was inspected successfully. The source package uses the
SVG preview directly and does not depend on Inkscape.

## Verified findings

- Full CSV hash: 47d09d16c01db9a45ce349c9730f032fdd22bf27980ecf524e7fb1fd84572cdb.
- 100000 events, 37 runs, no duplicate keys, zero blocking violations.
- 36,054 same-sign pairs are informational, not automatically errors.
- 149/100000 exceed 0.01 GeV residual; 10 exceed 0.1 GeV.
- Median residual 0.000050622553 GeV, 95th percentile 0.000720988465 GeV.
- The maximum residual is 2.291545855 GeV. The largest-residual event has
  reported mass 11.3253 GeV, recomputed mass 13.616845855 GeV, and conservative
  rounding interval approximately [10.8313,15.9223] GeV.
- All 149 flagged events overlap the modeled rounding interval; that is
  compatibility with the assumptions, not proof of the cause.
- DuckDB and NumPy float64 agreed exactly on this machine; selected
  high-precision Decimal reference differed by at most 9.55857615e-11 GeV
  over 154 deterministically chosen events.
- Float32 changed 8 review classifications, maximum mass difference
  0.036305275875 GeV relative to float64.
- Readme findings are checked against generated full-snapshot results.
- Benchmark raw timings and scope are recorded in reports/benchmark.json,
  not promoted as an unfair SQL-vs-NumPy end-to-end speedup.

## Remaining flaws and deliberate scope decisions

1. The rounding model is deliberately conservative and assumes half the
   final displayed decimal place independently for each field. It cannot
   prove the true measurement errors, calibration, exact original precision,
   or cause of any published residual. Documenting this is essential;
   a credible physical validation needs additional metadata and specialist
   input. We did not add fabricated measurements or replace the dataset.
2. The selected Decimal subset is for numerical checking, not a statistical
   sample; the input fits memory. The 32 MiB cap rejects oversized inputs.
3. Work was tested on Linux Python 3.12, not locally on Windows or Python 3.11.
   GitHub Actions configuration covers those platforms but is not proof
   those hosted jobs passed.
4. The full HTML was inspected structurally and the actual report excerpt
   rendered visually; the full page was not screenshot-tested in Chrome.
5. The code uses MIT and preserves CC0 data attribution. Do not publish
   until the project owner has reviewed the implementation and agreed to
   the license and AI-development disclosure.

## Three suggested portfolio bullets (use only after personal review)

- Built and validated an SQL-first scientific integrity pipeline on 100,000
  CMS dimuon events with deterministic snapshots, provenance hashes, and
  event-level quality rules.
- Compared independent DuckDB, NumPy float64/float32, and selected Decimal
  computations; measured eight review-threshold classification changes and
  evaluated rounding intervals for 149 flagged residuals.
- Implemented 13 controlled corruption scenarios and 42 passing automated
  tests, with locked dependencies and an offline, reproducible HTML report.

AI substantially assisted the implementation. Describe your own review,
testing and understanding honestly; do not claim sole authorship.

## Tough interviewer questions

**Why does a large mass difference not establish a data error?**

The mass computation subtracts nearly equal squared energy and momentum.
When the printed inputs are rounded, the residual can be amplified. The
largest event's modeled interval contains the published mass, but that
model only establishes plausibility under assumed rounding, not the cause.
The data are educational, derived and selected; no discovery or calibration
claim is made.

**How do you establish reproducibility rather than merely matching a chart?**

The pipeline checks the original file hash and event count, validates typed
keys and values in SQL, reconciles counts across run/cohort/bin grains,
compares mass calculations against NumPy and selected Decimal references,
then tests known injected defects. Two clean-room output files for each
offline mode matched the committed files byte-for-byte, and the final live
download matched the pinned SHA-256 and all analytical outputs. The CI
workflow automates checks, but remote runs still need verification.
