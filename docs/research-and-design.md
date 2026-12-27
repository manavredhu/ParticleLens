# Phase 0–1: research audit and design

## Locked idea and source

ParticleLens is an integrity and reproducibility audit of the selected CMS
Run2010B 100,000-event dataset, not a new physics discovery. The exact
source is https://opendata.cern/record/700, DOI
10.7483/OPENDATA.CMS.CB8H.MFFA (CC0). The file listing shows 14.5 MiB,
plus smaller 10,000-event split files. The raw upload contains 15164517
bytes, 100000 records, 37 run IDs, 21 fields, an extra trailing space
on the px1 header, and no empty cells or duplicate event keys.
An official HTTPS GET matched the upload SHA-256 exactly. HTTP HEAD
advertised ETag adler32:19050705 with the matching byte length.
A rate-limit header of 60 was visible; its window is not assumed.
The dataset is a historical release, not an updating feed, so feed
freshness checks do not apply. No auth or keys were needed for retrieval.

## Related work and differentiation

- https://github.com/tpmccauley/dimuon-filter: extraction from CMS primary data.
- https://opendata.cern/record/12342: existing mass-spectrum calculation.
- https://github.com/Skvmqq/cms-dimuon-data-pipeline: physics ETL.
- https://github.com/cernopendata/opendata.cern.ch/issues/728: column documentation.
- https://root.cern.ch/doc/v634/classROOT_1_1RDataFrame.html: exact dataset usage
  and mass formula example.

Basic dashboards and invariant mass histograms are established. The
differentiation is a structured evidence trail: typed SQL gates,
independent float precision/reference checks, last-displayed-decimal
interval sensitivity and controlled error scenarios. This is an
independently implemented portfolio project, not proof of world-first novelty.

Initial provisional scorecard: originality 8/10, observer value 9/10,
messiness/SQL depth 8/10, reproducibility 7/10, maintainability 9/10
(total 41/50). Verdict: build with sharp upgrades.

## Specification and failure handling

1. Validate the exact 21-field schema after header whitespace stripping.
2. Hash the raw uncompressed snapshot; check expected count in pinned modes.
3. SQL stages: raw strings, typed event table, explicit gate results,
   event-level mass, fixed-bin spectrum, run/charge cohort analysis.
4. Independent NumPy and selected Decimal reference; explicit threshold
   sensitivity and conservative rounding overlap.
5. Inject faults only into small copied input slices, never the real source.
6. Report deterministic quality counts and provenance with actual results.

Source outage -> explicit cached mode. Stale/mismatched release -> block hash.
Malformed files -> block schema/width. Numeric errors -> blocking SQL columns.
Memory -> 32 MiB uncompressed input cap; temporary in-memory DB. Large inputs
outside this specific project must be redesigned for streaming/chunking.
No dates are invented. Dataset size and the local environment justify the
in-memory design instead of distributed compute.

## Quantitative acceptance

- 100k and 10k rows reconciled in full/sample modes; independent live hash match.
- No blocking violations for verified source, positive detections for all
  defined controlled fault scenarios.
- SQL float64 and selected Decimal differences at most 1e-6 GeV.
- Every count reconciles across run, cohort and histogram grains.
- Lint/format/tests, clean-room setup, sample offline and full/live smoke.
- README findings are checked against generated machine-readable results.

See final verification record for which checks actually ran.
