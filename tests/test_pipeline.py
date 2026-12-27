import json
from pathlib import Path

import pytest

from src.particlelens.cli import main
from src.particlelens.experiments import experiment_cases
from src.particlelens.ingestion import ROOT, acquire
from src.particlelens.pipeline import analyze
from src.particlelens.report import write_report


@pytest.fixture(scope="module")
def full_result():
    data, meta = acquire("cached")
    return analyze(data, meta)


@pytest.fixture(scope="module")
def sample_result():
    data, meta = acquire("sample")
    return analyze(data, meta)


def test_full_findings(full_result):
    r = full_result
    assert r["status"] == "PASS"
    s, p = r["summary"], r["precision"]
    assert s["events"] == 100000 and s["runs"] == 37
    assert s["residual_gt_001"] == 149
    assert s["residual_gt_01"] == 10
    assert s["max_residual"] == pytest.approx(2.291545854885, abs=1e-7)
    assert p["flagged_residual_overlap_count"] == 149
    assert p["rounding_interval_nonoverlap_count"] == 0
    assert p["float32_threshold_classification_changes"] == 8
    assert p["cross_validation_pass"]
    case = p["largest_residual_case"]
    assert case["event_id"] == 147609488
    assert (
        case["mass_interval_low_gev"] < case["published_mass_gev"] < case["mass_interval_high_gev"]
    )
    assert p["decimal_max_difference_gev"] < 1e-6
    assert len(r["experiments"]) == 13 and all(x["pass"] for x in r["experiments"])


def test_sample_findings_and_reconciliation(sample_result):
    r = sample_result
    assert r["status"] == "PASS"
    n = r["summary"]["events"]
    assert n == 10000
    assert r["summary"]["residual_gt_001"] == 18
    assert sum(x["events"] for x in r["runs"]) == n
    assert sum(x["events"] for x in r["cohorts"]) == n
    assert sum(x["published_count"] for x in r["histogram"]) == n
    assert sum(x["computed_count"] for x in r["histogram"]) == n
    assert sum(x["flagged"] for x in r["runs"]) == 18
    assert sum(x["flagged"] for x in r["cohorts"]) == 18


def test_blocked_pipeline_does_not_publish_metrics(tiny):
    _, _, raw = experiment_cases(tiny)[0]
    r = analyze(raw, {"mode": "test"})
    assert r["status"] == "BLOCKED"
    assert "summary" not in r
    assert "precision" not in r


def test_cli_blocked_report(tmp_path, tiny):
    _, _, raw = experiment_cases(tiny)[0]
    source = tmp_path / "bad.csv"
    source.write_bytes(raw)
    dest = tmp_path / "report"
    assert main(["--mode", "file", "--input", str(source), "--output", str(dest)]) == 2
    result = json.loads((dest / "audit.json").read_text(encoding="utf-8"))
    assert result["status"] == "BLOCKED"
    assert "summary" not in result
    assert "BLOCKED" in (dest / "report.html").read_text(encoding="utf-8")


def test_empty_cli_writes_blocked_manifest(tmp_path):
    source = tmp_path / "empty.csv"
    source.write_text("", encoding="utf-8")
    dest = tmp_path / "audit"
    assert main(["--mode", "file", "--input", str(source), "--output", str(dest)]) == 2
    r = json.loads((dest / "audit.json").read_text(encoding="utf-8"))
    assert r["status"] == "BLOCKED"
    assert r["manifest"]["input_bytes"] == 0
    assert len(r["manifest"]["sha256"]) == 64


def test_report_contains_actual_numbers_without_remote_assets(tmp_path, full_result):
    path = tmp_path / "report.html"
    write_report(full_result, path)
    text = path.read_text(encoding="utf-8")
    assert "100,000" in text
    assert "149" in text
    assert "13/13 detected" in text
    assert "<svg" in text
    assert "script src=" not in text
    assert "None" not in text
    assert str(full_result["manifest"]["sha256"]) in text


def test_readme_findings_match_report(full_result):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    expected = Path(ROOT / "reports" / "full" / "audit.json")
    if not expected.exists():
        pytest.fail("Full reference audit is missing")
    committed = json.loads(expected.read_text(encoding="utf-8"))
    for section in ("summary", "precision"):
        for key, value in committed[section].items():
            actual = full_result[section][key]
            if isinstance(value, float):
                assert actual == pytest.approx(value, rel=1e-7, abs=1e-9)
            elif isinstance(value, dict):
                for k, v in value.items():
                    assert actual[k] == (
                        pytest.approx(v, rel=1e-7, abs=1e-9) if isinstance(v, float) else v
                    )
            else:
                assert actual == value
    s, p = full_result["summary"], full_result["precision"]
    assert f"{s['events']:,} events across {s['runs']} runs" in readme
    assert f"{s['residual_gt_001']} / {s['events']:,}" in readme
    assert f"{p['float32_threshold_classification_changes']} threshold classifications" in readme
