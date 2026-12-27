# ParticleLens collision workbench

## Launch

From the project root after the locked dependency installation:

```powershell
python -m uv run --locked --offline python -m src.particlelens.dashboard
```

Open http://127.0.0.1:8765. Stop the server with Ctrl+C. The dashboard binds to
the loopback address only, not the LAN or public internet. If the port is in use,
append `--port 8766`. Use `--mode sample` for the smaller pinned snapshot. This
local tool does not require credentials, external JavaScript, a CDN, or a
database service.

## Arctic Instrument design

The frontend now uses a light ice-gray / ceramic-white / graphite / copper
palette and places the selection telemetry beside the radial instrument.
The editable Figma concept is available at
[ParticleLens — Arctic Instrument](https://www.figma.com/design/ngdfO2hB7lXZL4tl83MoXa?node-id=2-2).
The local implementation is HTML/CSS/Canvas and does not require a Figma
account, Figma runtime, externally hosted fonts or network connection.

The XY view is the default and the reset target. Its machined annuli,
grooves, plates and tick marks are fixed schematic artwork. Only the two
normalized muon arrows encode measured momentum components. Select 3D to
inspect the barrel or drag the instrument to switch into a rotatable
projection. The XZ view remains available. The quick verification panel uses
the whole-source audit and does not pretend to measure an integrity score,
physical detector uncertainty, or tracks not present in the dataset.

## Controls

- **Momentum lens:** the centerpiece is an original, detector-inspired
  orthographic barrel illustration. Drag with a pointer or use arrow keys
  to rotate; scroll, use the +/- controls, or press +/- to zoom. Choose 3D,
  XY or XZ presets, hide/show the schematic layers, optionally orbit, or
  reset. The only measured marks are the two colored momentum arrows.
  Navigation, circular scales, metal-like panels and beam-axis guides are
  schematic parts of the visualization, not measurements. The model
  takes its general layered-cylinder concept from the
  [CMS detector overview](https://cms.cern/news/detector-overview);
  no CMS model, dimensions, imagery or interface were copied.
- **Residual profile:** five inclusive-upper-bound bands (≤0.0001,
  >0.0001–0.001, >0.001–0.01, >0.01–0.1, >0.1 GeV). Counts
  are exact SQL aggregates of the active cohort. Bar lengths display
  log10(count+1) scaled to the largest band. Inspect flagged events
  applies the review filter within the current selection and sorts by
  descending residual.
- **Event navigation:** the initial ordering is stable run/event ID order.
  Select rows or step through events from the lens; stepping across the
  catalog boundary loads the adjacent page. The selected published mass
  is indicated by a dashed copper line in the mass spectrum.

- **Apply filters:** select run/event ID, charge pairing, published mass range,
  or the exploratory residual screen. The event count, run count, flagged count,
  maximum residual, plotted distributions and catalog use the same filtered
  cohort. The minimum and maximum published mass are inclusive.
- **Mass spectrum:** adjust bin width or toggle log mass, log count, and either
  distribution. Published and recomputed masses are each binned independently
  for the selected cohort. Bins are left-inclusive and right-exclusive.
  Log count uses log10(count + 1) so empty bins are representable; log mass
  clips the zero edge of the first bin to half a bin width.
- **Event catalog:** switch sort order, paginate, click a row (or focus it
  and press Enter/Space). The detail fields and two-vector view correspond to
  that row. Empty results clear the selection.
- **Viewer:** drag to rotate and scroll to zoom. Direction-only mode normalizes
  each vector individually; relative-magnitude mode uses a single scale equal
  to the larger momentum magnitude. The XY and XZ projections share that
  normalization. The exact measured Cartesian components, transverse momentum,
  energy, charge, eta and phi are displayed separately.
- **Snapshot audit:** the full pinned snapshot's quality gates, independent
  precision checks, and source hash remain visible regardless of filters.

## Architecture

The web entry point validates the same pinned CSV and runs the existing audit
before starting a standard-library HTTP server. Typed DuckDB tables are held
in memory. Filters are SQL parameters, with fixed allowlisted sort expressions.
The local API serves metadata, filtered aggregate/event results and individual
event measurements. The frontend uses native HTML, CSS, JavaScript and Canvas.

No new Python dependencies or database files are required. The original
standalone HTML and JSON audit pipeline is retained.

## Scientific boundaries

The CSV contains two selected muon four-vectors, not detector hits, magnetic
field maps, reconstructed trajectories, detector geometry, or other particles.
The layered barrel, rings, panels and coordinate guides are original schematic momentum-space guides without physical scale. Neither the viewer nor its
projections are a physical simulation or CMS event reconstruction. The full
dataset is a selected educational subset, and 0.01 GeV is an exploratory
numerical review threshold, not a CMS standard or evidence of corruption.

The log-count transform and direction normalization are visualization
conventions, not transformations to source measurements.

## Verification

The Python tests exercise both pinned snapshots, cross-check filtered statistics
and histogram counts against the original audit, reconcile row selection with
measured momenta, test paging/empty results and malformed query parameters, and
make HTTP requests to the actual local server. The new band counts are independently checked against every individual
residual in both snapshots. Optional development checks (Node.js, with
no extra npm packages) are:

```sh
node --check src/particlelens/web/app.js
node tools/check_frontend.cjs
```

The second check uses DOM and Canvas test doubles and fixture responses to
exercise startup, selection, view controls, animation scheduling and empty
results. The preview image was rendered using the actual drawing functions
and a recorded event on a native Canvas implementation in development.
Neither check substitutes for cross-browser or visual interaction testing on
the target Windows machine.

The workbench has no hosted deployment or multi-user authentication. Use it
locally; it is not a production network service.


## Release integrity and performance

The frontend and API declare the same contract version (3). If an older server
is still running, the client reports an actionable version error instead of
rendering partial results. Use the full release in a fresh folder rather
than mixing update ZIPs. Static assets are read once on server startup and
versioned in HTML, with no-store responses.

The immutable snapshot permits a bounded 16-entry aggregate cache keyed by
filter conditions and bin width; sort and pagination do not recalculate the
statistics or distributions. The browser caches at most 48 event detail
responses and cancels superseded requests. Canvas pixel count is capped,
pointer/wheel redraws are coalesced, and tooltip lookup is logarithmic.
The same data-quality validation still runs before startup.

The loopback-only server validates Host and Origin headers, refuses cross-site
fetches and malformed/duplicate/oversized API query parameters, and returns
generic internal errors (details in the terminal). These are local-service
hardening measures, not a comprehensive security assessment. Keep the server
bound to loopback; no public hosting or authentication is provided.

The Node smoke checks also run against the actual Python HTTP server for both
pinned snapshots when Node is installed. CI runs the incompatible-server and
missing-residual-bands regressions. This is a real HTTP integration check with
DOM/Canvas test doubles, not a full browser rendering or Windows GPU benchmark.
