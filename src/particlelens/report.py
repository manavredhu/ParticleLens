"""Standalone, accessible HTML decision report; no remote assets or JS."""

import html
import math
from pathlib import Path

CSS = """
:root { color-scheme:light; --ink:#162638; --muted:#526579; --line:#d8e1e8;
--blue:#186a8b; --orange:#b65322; --paper:#f4f7fa; }
* { box-sizing:border-box; }
body { margin:0; background:var(--paper); color:var(--ink);
font:15px/1.58 system-ui,-apple-system,'Segoe UI',sans-serif; }
main { max-width:1120px; margin:auto; padding:40px 28px 60px; }
header { border-bottom:1px solid var(--line); padding-bottom:25px; }
.eyebrow { font-size:11px; text-transform:uppercase; font-weight:700;
letter-spacing:.12em; color:var(--blue); }
h1 { font-size:clamp(30px,5vw,48px); letter-spacing:-.04em; line-height:1.12; margin:8px 0; }
h2 { font-size:23px; letter-spacing:-.025em; margin:0 0 10px; }
h3 { font-size:17px; margin:0 0 8px; }
p { margin:8px 0; }
.subtitle { color:var(--muted); max-width:800px; font-size:16px; }
.status { display:inline-block; padding:5px 12px; border-radius:30px; font-weight:700;
background:#dfefe7; color:#195e41; }
.status.blocked { background:#fde5df; color:#9b3126; }
.meta { margin-top:12px; font-size:13px; color:var(--muted); }
.grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin:22px 0; }
.metric, section { background:white; border:1px solid var(--line); border-radius:14px; }
.metric { padding:18px; }
.metric label { display:block; color:var(--muted); font-size:13px; }
.metric strong { display:block; font-size:30px; line-height:1.3; letter-spacing:-.04em;
font-variant-numeric:tabular-nums; margin:6px 0; }
.metric small { color:var(--muted); }
section { padding:24px; margin:18px 0; }
.note { border-left:4px solid var(--blue); padding:8px 15px; background:#edf5fa; }
.table-wrap { overflow-x:auto; }
table { border-collapse:collapse; width:100%; font-size:13px; font-variant-numeric:tabular-nums; }
th,td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); white-space:nowrap; }
th { background:#f3f7fa; color:#445a70; font-size:12px; }
td:not(:first-child),th:not(:first-child) { text-align:right; }
tbody tr:last-child td { border-bottom:0; }
svg { display:block; width:100%; height:auto; }
.legend { display:flex; flex-wrap:wrap; gap:20px; color:var(--muted); font-size:13px; }
.swatch { display:inline-block; width:12px; height:3px; vertical-align:middle; margin-right:6px; }
code { font-family:ui-monospace,monospace; overflow-wrap:anywhere; font-size:12px; }
small, .small { color:var(--muted); font-size:13px; }
footer { color:var(--muted); font-size:12px; margin-top:24px; }
a { color:var(--blue); }
@media(max-width:650px) { main { padding:22px 14px; } .grid { grid-template-columns:1fr; }
section { padding:16px; } }
@media print { body { background:white; } section,.metric { break-inside:avoid; } }
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def n(value) -> str:
    if value is None:
        return "Not applicable"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:.6g}"
    return esc(value)


def table(headers: list[str], rows: list[list]) -> str:
    head = "".join(f"<th scope='col'>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{n(v)}</td>" for v in row) + "</tr>" for row in rows)
    return f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def metric(label: str, value, subtitle: str) -> str:
    return f"<div class='metric'><label>{esc(label)}</label><strong>{n(value)}</strong><small>{esc(subtitle)}</small></div>"


def spectrum(rows: list[dict]) -> str:
    """Log1p count axis and bin centers; all event counts remain in JSON."""
    width, height, left, top, bottom, right = 900, 300, 67, 20, 48, 25
    w, h = width - left - right, height - top - bottom
    min_x = min(row["bin_start"] for row in rows)
    max_x = max(row["bin_start"] for row in rows) + 2
    maximum = max(max(row["published_count"], row["computed_count"]) for row in rows)
    ymax = math.log10(1 + maximum)

    def x(v):
        return left + (v - min_x) / (max_x - min_x) * w

    def y(v):
        return top + h - (math.log10(1 + v) / ymax) * h

    # Gap bins become zero, rather than interpolation through missing bins.
    data = {row["bin_start"]: row for row in rows}
    ticks = [0, 10, 100, 1000, 10000, 100000]
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Published and independently recalculated mass distributions, logarithmic counts">'
    ]
    for v in ticks:
        if v > maximum:
            continue
        position = y(v)
        parts.append(
            f'<path d="M{left} {position:.2f}H{left + w}" stroke="#d8e1e8" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 9}" y="{position + 4:.2f}" text-anchor="end" fill="#526579" font-size="12">{v:,}</text>'
        )
    for v in range(0, max_x + 1, 20):
        if v < min_x:
            continue
        parts.append(
            f'<text x="{x(v):.2f}" y="{height - 26}" text-anchor="middle" fill="#526579" font-size="12">{v}</text>'
        )
    for field, color, dash in (
        ("published_count", "#186a8b", ""),
        ("computed_count", "#b65322", ' stroke-dasharray="5 3"'),
    ):
        points = " ".join(
            f"{x(i + 1):.2f},{y(data.get(i, {}).get(field, 0)):.2f}" for i in range(min_x, max_x, 2)
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.3"{dash}/>'
        )
    parts.append(
        f'<text x="{left + w / 2}" y="{height - 4}" text-anchor="middle" fill="#526579" font-size="12">Invariant mass (GeV), 2 GeV bins</text>'
    )
    parts.append(
        '<text transform="translate(15 126) rotate(-90)" text-anchor="middle" fill="#526579" font-size="12">Count (log₁₀(count+1))</text></svg>'
    )
    return "".join(parts)


def write_report(result: dict, path: Path) -> None:
    manifest = result.get("manifest", {})
    status = result["status"]
    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>ParticleLens | Scientific integrity audit</title><style>",
        CSS,
        "</style></head><body><main>",
        "<header><div class='eyebrow'>ParticleLens / Scientific data integrity</div>",
        "<h1>Can we reproduce the dimuon mass?</h1>",
        "<p class='subtitle'>An independent, SQL-first numerical audit of CERN CMS Run2010B educational collision data.</p>",
        f"<span class='status {'blocked' if status != 'PASS' else ''}'>{esc(status)}</span>",
        f"<div class='meta'>Mode: {esc(manifest.get('mode', 'unknown'))} · Snapshot: {esc(manifest.get('snapshot_identity', 'unverified'))} · DOI: 10.7483/OPENDATA.CMS.CB8H.MFFA</div></header>",
    ]
    if "error" in result:
        parts.append(f"<section><h2>Input blocked</h2><p>{esc(result['error'])}</p></section>")
    if "summary" in result:
        s, p = result["summary"], result["precision"]
        pct = 100 * s["residual_gt_001"] / s["events"]
        parts.append("<div class='grid'>")
        parts.append(
            metric("Events / validated runs", s["events"], f"{s['runs']} acquisition runs")
        )
        parts.append(
            metric(
                "Mass residual > 0.01 GeV",
                s["residual_gt_001"],
                f"{pct:.3f}% of events; review threshold",
            )
        )
        parts.append(
            metric(
                "Max SQL vs NumPy difference (GeV)",
                p["float64_max_sql_difference_gev"],
                "Independent float64 reproduction",
            )
        )
        parts.append("</div><section><h2>Decision & interpretation</h2>")
        parts.append(
            f"<p class='note'>Retain the source values and use float64 for this computation. Review the {n(s['residual_gt_001'])} event-level residuals above 0.01 GeV; a residual is not proof of corruption.</p>"
        )
        parts.append(
            f"<p>Of these flagged events, <strong>{n(p['flagged_residual_overlap_count'])}</strong> overlap the conservative displayed-decimal rounding interval and <strong>{n(p['flagged_residual_nonoverlap_count'])}</strong> do not under the stated model. This model is not detector uncertainty.</p>"
        )
        parts.append(
            f"<p>Independent Decimal checks covered {n(p['decimal_reference_rows'])} deterministically selected rows. A float32 calculation changed the threshold classification for {n(p['float32_threshold_classification_changes'])} valid events and produced {n(p['float32_invalid_mass_count'])} invalid squared masses.</p></section>"
        )
        parts.append(
            "<section><h2>Mass distribution</h2><div class='legend'><span><i class='swatch' style='background:#186a8b'></i>Published</span><span><i class='swatch' style='background:#b65322'></i>Recalculated</span></div>"
        )
        parts.append(spectrum(result["histogram"]))
        parts.append(
            "<p class='small'>Counts are compared in fixed bins; vertical scale compresses large counts. Similar aggregate spectra can hide event-level disagreement.</p></section>"
        )
        parts.append("<section><h2>Numerical precision & rounding</h2>")
        case = p["largest_residual_case"]
        parts.append(
            f"<p class='note'><strong>Case study: run {n(case['run_id'])}, event {n(case['event_id'])}.</strong> Published mass {case['published_mass_gev']:.4f} GeV; recomputed {case['recomputed_mass_gev']:.4f} GeV. The modeled rounding interval spans {case['mass_interval_low_gev']:.4f}–{case['mass_interval_high_gev']:.4f} GeV. Combined energy {case['combined_energy_gev']:.5f} GeV and momentum magnitude {case['combined_momentum_magnitude_gev']:.5f} GeV illustrate cancellation in the difference of their squares. Interval overlap: {esc(case['interval_overlaps_published'])}. This is a sensitivity explanation, not a proven cause.</p>"
        )
        parts.append(
            table(
                ["Measure", "Value"],
                [
                    [label, p[key]]
                    for label, key in [
                        ("Max float64 vs SQL (GeV)", "float64_max_sql_difference_gev"),
                        ("Max float64 vs Decimal reference (GeV)", "decimal_max_difference_gev"),
                        ("Max float32 vs float64 (GeV)", "float32_max_difference_gev"),
                        ("95th percentile float32 difference (GeV)", "float32_p95_difference_gev"),
                        (
                            "Float32 threshold classification changes",
                            "float32_threshold_classification_changes",
                        ),
                    ]
                ]
                + [
                    ["Median published residual (GeV)", s["median_residual"]],
                    ["95th percentile published residual (GeV)", s["p95_residual"]],
                    ["Maximum published residual (GeV)", s["max_residual"]],
                    [
                        "Rounding interval non-overlap (all events)",
                        p["rounding_interval_nonoverlap_count"],
                    ],
                ],
            )
        )
        parts.append(
            "</section><section><h2>Run and charge cohorts</h2><p class='small'>Top eight runs by discrepancy rate. Review denominators before comparing rates; run IDs are not dates.</p>"
        )
        parts.append(
            table(
                ["Run", "Events", "Flagged", "Flagged %", "P95 residual (GeV)"],
                [
                    [r["run_id"], r["events"], r["flagged"], r["flagged_pct"], r["p95_residual"]]
                    for r in result["runs"][:8]
                ],
            )
        )
        parts.append("<h3>Muon type and charge</h3>")
        parts.append(
            table(
                ["Muon pair", "Charge", "Events", "Flagged", "Flagged %"],
                [
                    [r["muon_pair"], r["charge_pair"], r["events"], r["flagged"], r["flagged_pct"]]
                    for r in result["cohorts"]
                ],
            )
        )
        parts.append("</section><section><h2>Largest event-level discrepancies</h2>")
        parts.append(
            table(
                ["Run", "Event", "Published (GeV)", "Recomputed (GeV)", "Abs. residual (GeV)"],
                [
                    [
                        r["run_id"],
                        r["event_id"],
                        r["published_mass"],
                        r["recomputed_mass"],
                        r["absolute_residual"],
                    ]
                    for r in result["worst_events"]
                ],
            )
        )
        parts.append("</section>")
    if result.get("quality_rules"):
        parts.append(
            "<section><h2>Data quality gates</h2><p class='small'>Nonzero blocking counts prevent publication of analytical metrics. Rules can overlap; counts are not additive.</p>"
        )
        parts.append(
            table(
                ["Rule", "Severity", "Affected rows"],
                [[r["rule"], r["severity"], r["affected"]] for r in result["quality_rules"]],
            )
        )
        parts.append("</section>")
    if result.get("experiments"):
        cases = result["experiments"]
        parts.append(
            f"<section><h2>Controlled fault injection — {sum(r['pass'] for r in cases)}/{len(cases)} detected</h2>"
        )
        parts.append(
            "<p class='small'>Synthetic changes are applied to small copies only; the source snapshot remains untouched.</p>"
        )
        parts.append(
            table(
                ["Scenario", "Expected rule", "Result"],
                [[r["scenario"], r["expected"], "PASS" if r["pass"] else "FAIL"] for r in cases],
            )
        )
        parts.append("</section>")
    parts.append("<section><h2>Provenance & limits</h2>")
    parts.append(
        f"<p>Source: <a href='https://opendata.cern/record/700'>CERN Open Data record 700</a> · CC0 1.0 · SHA-256: <code>{esc(manifest.get('sha256', 'unavailable'))}</code></p>"
    )
    parts.append(
        "<p>The educational selection contains exactly two muons per event and a restricted published mass range. It cannot establish discovery significance, detector calibration, or population-level representativeness. The rounding-interval experiment assumes independent rounding to half the last displayed decimal; it is a conservative representation check, not a statistical confidence interval. The 0.01 GeV threshold is an explicit exploratory screening rule, not an official CMS quality standard.</p>"
    )
    parts.append(
        "<p class='small'>The full machine-readable result, cohort denominators, histogram counts and experiment rules are alongside this file in audit.json.</p></section>"
    )
    parts.append(
        "<footer>ParticleLens · Independent educational project, not endorsed by CERN or CMS.</footer></main></body></html>"
    )
    path.write_text("".join(parts), encoding="utf-8")
