"""Build the compact README preview from the actual full audit JSON."""

import json
from pathlib import Path

from src.particlelens.report import spectrum

ROOT = Path(__file__).resolve().parents[1]


def main():
    result = json.loads((ROOT / "reports/full/audit.json").read_text(encoding="utf-8"))
    s, p = result["summary"], result["precision"]
    # An actual report excerpt, not a screenshot or invented values.
    chart = spectrum(result["histogram"]).replace(
        'viewBox="0 0 900 300"', 'x="32" y="170" width="896" height="299" viewBox="0 0 900 300"', 1
    )
    cards = [
        ("Validated events", f"{s['events']:,}", f"{s['runs']} runs / full dataset"),
        (
            "Residuals > 0.01 GeV",
            f"{s['residual_gt_001']:,}",
            f"{p['flagged_residual_overlap_count']} overlap rounding interval",
        ),
        (
            "Float32 threshold changes",
            str(p["float32_threshold_classification_changes"]),
            "Versus float64 calculations",
        ),
    ]
    chunks = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="500" viewBox="0 0 960 500"><rect width="960" height="500" rx="14" fill="#f4f7fa"/><g font-family="Arial, sans-serif" fill="#162638">',
        '<text x="32" y="30" font-size="13" font-weight="700" fill="#186a8b">PARTICLELENS  /  CMS RUN2010B</text><text x="32" y="61" font-size="25" font-weight="700">Can we reproduce the dimuon mass?</text>',
    ]
    for i, (label, value, note) in enumerate(cards):
        x = 32 + i * 300
        chunks.append(
            f'<rect x="{x}" y="80" width="280" height="82" rx="9" fill="white" stroke="#d8e1e8"/><text x="{x + 12}" y="99" font-size="13" fill="#526579">{label}</text><text x="{x + 12}" y="129" font-size="28" font-weight="700">{value}</text><text x="{x + 12}" y="149" font-size="12" fill="#526579">{note}</text>'
        )
    chunks.append(chart)
    chunks.append(
        '<path d="M36 482h23" stroke="#186a8b" stroke-width="3"/><text x="66" y="486" font-size="12">Published</text><path d="M210 482h23" stroke="#b65322" stroke-width="3" stroke-dasharray="5 3"/><text x="240" y="486" font-size="12">Recalculated</text><text x="930" y="486" text-anchor="end" font-size="12" fill="#526579">Actual pipeline output · CC0 · CERN record 700</text></g></svg>'
    )
    (ROOT / "reports/preview.svg").write_text("".join(chunks), encoding="utf-8")


if __name__ == "__main__":
    main()
