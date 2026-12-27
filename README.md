# ParticleLens · Scientific data integrity audit

**Can independent numerical calculations reproduce the published invariant masses in 100,000 real CERN CMS dimuon events?**

ParticleLens combines SQL data-quality gates, independent numerical verification and controlled failure experiments. It is an independent educational project, not a CERN-endorsed scientific analysis.

## Three findings from the full pinned dataset

| Finding | Measured result |
| :--- | :--- |
| **Data integrity** | **100,000 events across 37 runs**; no duplicate event keys and zero blocking-rule violations. All 13 controlled fault scenarios were detected. |
| **Published mass residuals** | **149 / 100,000** events exceed the explicit 0.01 GeV review threshold. All 149 overlap a conservative displayed-decimal rounding interval; none are confirmed errors under this model. |
| **Precision matters** | Float32 changes **8 threshold classifications**, while DuckDB and independent NumPy float64 agree on this run to the displayed numerical precision. |

![ParticleLens report preview](reports/preview.svg)

[Full HTML decision report](reports/full/report.html) · [Full machine-readable audit](reports/full/audit.json) · [Sample report](reports/sample/report.html)

## Interactive collision workbench — Arctic Instrument (API v3)

Use a complete matching release (extract to a fresh directory rather than overlaying old releases). Start the local app on the same verified dataset, with no additional dependencies:

```sh
uv run --locked --offline python -m src.particlelens.dashboard
```

On Windows, if `uv` is not on PATH, run `python -m uv run --locked --offline python -m src.particlelens.dashboard` instead. Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in your browser. Press Ctrl+C in the terminal to stop the app. Use `--mode sample` for the separately labelled 10,000-event snapshot or `--port 8766` if the default port is busy.

- Explore a live, filterable mass spectrum with published and recalculated distributions, adjustable bins and linear/logarithmic axes.
- Filter by run, event identifier, charge pairing, published mass and residual threshold. KPIs and both histograms share a single filtered cohort.
- Explore an original detector-inspired 3D schematic, with drag/zoom, layer visibility, orthographic XY/XZ views, optional orbit, and two accurately derived momentum-vector arrows.
- Inspect the five residual bands and jump to the flagged cohort. Counts reconcile to the selected cohort; the two highest bands reconcile to the explicit review threshold.
- Select individual events in the paginated catalog or step through them in the momentum lens. The selected published mass is marked on the spectrum.
- Verify source identity and whole-snapshot audit findings, independently of the filters.

The original standalone decision report is retained. **The event viewer visualizes two recorded momentum vectors only**: it cannot reconstruct particle tracks, the CMS detector, or the full collision. See [dashboard methodology and controls](docs/dashboard.md). The new default front-facing XY instrument uses an original ice-gray and copper palette. The [momentum-lens preview](docs/momentum-lens-preview.png) is rendered from the actual Canvas drawing code for a real event; it is not a browser screenshot.

### Decision

Use float64 for this computation. Preserve the source values, investigate outlying individual events, and explicitly document numerical tolerances rather than discarding events at an arbitrary residual threshold.

The largest published-vs-recomputed residual is substantial, but a residual alone does not establish corruption. For the largest-residual event, the report shows the published and recomputed values, the wide modeled rounding interval, and the nearly equal combined energy and momentum magnitudes that make the squared subtraction sensitive. The pipeline tests whether an independent model of printed decimal rounding could explain the difference. Overlap means *compatible with the assumption*, not proof of its cause.

## Run locally (no API keys)

Prerequisites: Python 3.11 or 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/). Extract the repository ZIP, open the particlelens directory, then run:

```sh
uv sync --locked --link-mode copy
uv run --locked --offline python -m src.particlelens --mode cached --output outputs/full
uv run --locked --offline python -m src.particlelens --mode sample --output outputs/sample
```

Open `outputs/full/report.html` in a browser. The initial dependency installation uses the network; both analyses then run without internet or API credentials. The full compressed CSV is included, so the headline numbers are reproducible offline. The smaller sample has its own separately labelled numbers.

To independently verify the CERN download:

```sh
uv run --locked python -m src.particlelens --mode live --output outputs/live
```

Live mode refuses unexpected SHA-256 bytes. It does not silently switch sources. Use the explicit cached mode if CERN is unreachable.

Analyze a local CSV from the same schema with `--mode file --input path/to/file.csv`. It is identified as custom unless its bytes match a pinned snapshot. A blocking check exits with code 2 and writes a diagnostic report rather than analytical findings.

## Architecture

```mermaid
flowchart TD
    A[CERN CSV or pinned gzip] --> B[SHA-256 and strict CSV schema]
    B --> C[DuckDB typed event table]
    C --> D[Blocking and informational SQL rules]
    D -->|Blocked| E[Diagnostic audit]
    D -->|Passed| F[Mass calculation and cohort SQL]
    F --> G[NumPy float64 / float32 and Decimal reference]
    G --> H[Rounding intervals and controlled fault tests]
    H --> I[Standalone HTML and JSON audit]
    F --> J[Local interactive workbench]
    H --> J
```

| Path | Purpose |
|---|---|
| `sql/` | Readable SQL for schema, gates, invariant mass, run & charge cohorts, histograms and worst events |
| `src/particlelens/` | Ingestion, orchestration, precision and interval analysis, CLI, HTML report generation and local workbench |
| `data/` | CC0 snapshots and verified provenance with SHA-256 values |
| `tests/` | Unit and integration tests, malformed-input scenarios, full result regression checks |
| `reports/` | Actual generated report and JSON snapshots |
| `docs/` | Research audit, design decisions, verification record |
| `.github/workflows/ci.yml` | Lint, tests, offline smoke run on Linux and Windows |

The canonical dependency definition is `pyproject.toml` with `uv.lock`. No database binaries, credentials or remote frontend assets are required.

## Methodology and limitations

- Grain: one selected dimuon event per row, keyed by the observed unique `(Run, Event)` pair. Run identifiers are acquisition groups, not dates. The published educational subset has a selected mass window and is not an unbiased population.
- Compute the mass using the combined energies and Cartesian momenta: \(M=\sqrt{(E_1+E_2)^2-[(p_{x1}+p_{x2})^2+(p_{y1}+p_{y2})^2+(p_{z1}+p_{z2})^2]}\).
- The SQL quality gates reject malformed schema, empty inputs, duplicate keys, invalid types, nonfinite or missing measurements, domain violations and out-of-window published masses. Same-sign pairs are informational, not automatic errors.
- Float64 cross-check uses the same mathematical formula implemented independently in NumPy; selected events are recalculated with Decimal using 50-digit working precision on the displayed inputs. This is an implementation check, not validation of the underlying physics.
- Input rounding uses half the last *displayed* decimal place for each token; interval arithmetic over-approximates independently perturbed combinations. It does not establish the true rounding process, does not model correlated measurements, and is not a calibrated confidence interval.
- The 0.01 GeV threshold is an exploratory screen, **not a CMS quality standard**. No detector uncertainty, causal attribution, or discovery-significance claim is justified by this educational dataset.
- Tests validate the defined gates under particular controlled corruptions, not every possible data error. No claim of perfect reliability is made.

## Quality checks

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -W error
```

An optional local benchmark records seven timed repeats after one warmup:

```sh
uv run --locked --offline python -m tools.benchmark --output outputs/benchmark.json
```

[Recorded benchmark](reports/benchmark.json) is environment-specific. SQL
materializes the full mass table and extracts the result column; NumPy returns
an array. Setup is excluded and the work is not identical, so the ratio is
not a fair end-to-end performance claim.

## Data citation and attribution

McCauley, Thomas (2014). *Dimuon event information derived from the Run2010B public Mu dataset*. CERN Open Data Portal. [DOI: 10.7483/OPENDATA.CMS.CB8H.MFFA](https://doi.org/10.7483/OPENDATA.CMS.CB8H.MFFA). Dataset: [record 700](https://opendata.cern/record/700), CC0 1.0.

Data recorded in 2010 and released in 2014. The source CSV was provided by the project author and independently checked against a direct live download. The pinned sample is generated from that same file using stable SHA-256 ranking by event key, retaining source order. See [provenance](data/provenance.json).

Related existing analyses: [ROOT dimuon spectrum methods](https://opendata.cern/record/12342) and [dimuon extraction tool](https://github.com/tpmccauley/dimuon-filter). ParticleLens focuses on quality and reproducibility rather than claiming a novel mass calculation.

**Development disclosure:** AI assistance was used substantially in project planning, implementation, testing and documentation. The project owner should reproduce the results, review the code and be able to explain the analysis before claiming it as portfolio work.

Code: MIT. Data: CC0 1.0.

## Production deployment

ParticleLens includes a production HTTP backend built with Flask and Waitress, while preserving the original local dashboard and scientific analysis pipeline.

### Run locally in production mode

```bash
uv sync --locked --no-dev
uv run --locked --no-dev --offline python -m src.particlelens.production
```

Open http://127.0.0.1:8765 in your browser.

### Cloud deployment

The included `render.yaml` defines a Render web service with pinned Python and uv versions, locked dependencies, and an HTTP health-check endpoint at `/health`.

The application validates the pinned scientific dataset before accepting requests. No external database or API credentials are required.

### Verification

- 95 automated tests passed locally with warnings treated as errors.
- 34 production regression tests cover API behavior, scientific reconciliation, request validation, and frontend delivery.
- Ruff linting and formatting checks passed.
- Cloud deployment and Linux runtime verification remain pending.


## Data attribution and disclaimer

ParticleLens uses publicly available CMS Open Data distributed under
the Creative Commons Zero v1.0 Universal (CC0-1.0) license.

- Dataset: CMS MuRun2010B
- DOI: https://doi.org/10.7483/OPENDATA.CMS.CB8H.MFFA
- Source: https://opendata.cern.ch/record/700
- Data license: https://creativecommons.org/publicdomain/zero/1.0/

ParticleLens is an independent open-source project. Neither CERN nor
the CMS experiment endorses this project or its findings.

