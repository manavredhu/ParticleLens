"""Regression and HTTP contract checks for the local analytical workbench."""

import json
import os
import shutil
import subprocess
from bisect import bisect_left
from http.server import HTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from src.particlelens.dashboard import event_detail, explore, filter_conditions, make_handler
from src.particlelens.ingestion import acquire
from src.particlelens.pipeline import analyze
from src.particlelens.quality import blocked, check_quality, stage


@pytest.fixture(scope="module", params=["sample", "cached"])
def snapshot(request):
    mode = request.param
    data, meta = acquire(mode)
    audit = analyze(data, meta)
    with stage(data) as con:
        assert not blocked(check_quality(con))
        yield con, audit


def test_explore_reconciles_audit(snapshot):
    con, audit = snapshot
    result = explore(con, {})
    expected = audit["summary"]
    assert result["stats"]["events"] == expected["events"]
    assert result["stats"]["runs"] == expected["runs"]
    assert result["stats"]["flagged"] == expected["residual_gt_001"]
    assert result["stats"]["max_residual"] == pytest.approx(expected["max_residual"])
    for key in ("published_count", "computed_count"):
        assert sum(row[key] for row in result["histogram"]) == expected["events"]
    assert len(result["residual_bands"]) == 5
    assert sum(result["residual_bands"]) == expected["events"]
    assert sum(result["residual_bands"][3:]) == expected["residual_gt_001"]
    assert result["residual_bands"][4] == expected["residual_gt_01"]
    independent_bands = [0] * 5
    for (value,) in con.execute("SELECT absolute_residual FROM masses").fetchall():
        independent_bands[bisect_left((0.0001, 0.001, 0.01, 0.1), value)] += 1
    assert result["residual_bands"] == independent_bands
    assert len(result["events"]) == 12
    assert result["events"][0]["absolute_residual"] == result["stats"]["max_residual"]


def test_flags_charges_and_bins(snapshot):
    con, audit = snapshot
    flagged = explore(con, {"review": ["flagged"], "width": ["0.25"]})
    assert flagged["stats"]["events"] == audit["summary"]["residual_gt_001"]
    assert flagged["stats"]["events"] == flagged["stats"]["flagged"]
    assert all(row["absolute_residual"] > 0.01 for row in flagged["events"])
    assert flagged["residual_bands"][:3] == [0, 0, 0]
    assert sum(flagged["residual_bands"]) == flagged["stats"]["events"]
    assert sum(bin["computed_count"] for bin in flagged["histogram"]) == flagged["stats"]["events"]
    counts = []
    for charge in ("same", "opposite"):
        rows = explore(con, {"charge": [charge]})
        counts.append(rows["stats"]["events"])
        assert sum(rows["residual_bands"]) == counts[-1]
        assert sum(rows["residual_bands"][3:]) == rows["stats"]["flagged"]
        assert all((e["q1"] == e["q2"]) == (charge == "same") for e in rows["events"])
    assert sum(counts) == audit["summary"]["events"]


def test_catalog_detail_and_filter(snapshot):
    con, _ = snapshot
    page = explore(con, {"sort": ["event"]})
    event = page["events"][0]
    detail = event_detail(con, {"row_id": [str(event["row_id"])]})
    assert detail["run_id"] == event["run_id"]
    assert detail["event_id"] == event["event_id"]
    assert detail["published_mass"] == event["published_mass"]
    energy = detail["e1"] + detail["e2"]
    squared = energy**2 - sum((detail[f"p{axis}1"] + detail[f"p{axis}2"]) ** 2 for axis in "xyz")
    assert detail["mass_squared"] == pytest.approx(squared, abs=1e-6)
    assert detail["recomputed_mass"] == pytest.approx(squared**0.5, abs=1e-7)
    match = explore(con, {"run_id": [str(event["run_id"])], "event_id": [str(event["event_id"])]})
    assert match["stats"]["events"] == 1
    assert match["events"][0]["row_id"] == detail["row_id"]
    second = explore(con, {"sort": ["event"], "page": ["1"]})
    assert not {r["row_id"] for r in page["events"]} & {r["row_id"] for r in second["events"]}


def test_empty_filter_and_page_clamping(snapshot):
    con, _ = snapshot
    result = explore(con, {"event_id": ["9223372036854775807"], "page": ["999"]})
    assert result["stats"]["events"] == 0
    assert result["stats"]["max_residual"] is None
    assert result["events"] == result["histogram"] == []
    assert result["residual_bands"] == [0] * 5
    assert result["page"] == 0
    assert result["pages"] == 1


@pytest.mark.parametrize(
    "params",
    [
        {"min_mass": ["10"], "max_mass": ["5"]},
        {"min_mass": ["NaN"]},
        {"width": ["0.3"]},
        {"charge": ["unknown"]},
        {"review": ["unknown"]},
        {"sort": ["row_id; DROP TABLE events"]},
        {"event_id": ["1 OR 1=1"]},
        {"page": ["-1"]},
        {"run_id": ["9" * 3000]},
    ],
)
def test_invalid_query_rejected(params):
    with pytest.raises(ValueError):
        filter_conditions(params)


def test_http_contract(snapshot):
    con, audit = snapshot
    handler = make_handler(con, audit)
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"

            def request(path):
                with urlopen(base + path, timeout=10) as response:
                    return response.read(), response.headers

            html, headers = request("/")
            assert b"Collision workbench" in html
            assert "default-src 'self'" in headers["Content-Security-Policy"]
            assert b"canvas" in html
            for control in (
                b"view-3d",
                b"view-end",
                b"view-side",
                b"orbit-toggle",
                b"layer-toggle",
                b"residual-bands",
                b"quick-status",
                b"quick-delta",
                b"quick-overlap",
            ):
                assert control in html
            assert b"drawViewer" in request("/app.js")[0]
            assert b".workspace" in request("/style.css")[0]
            meta = json.loads(request("/api/meta")[0])
            assert meta["api_version"] == 3
            assert meta["status"] == "PASS"
            assert meta["summary"] == audit["summary"]
            result = json.loads(request("/api/explore?review=flagged")[0])
            assert result["stats"]["events"] == audit["summary"]["residual_gt_001"]
            assert result["api_version"] == 3
            assert sum(result["residual_bands"]) == result["stats"]["events"]
            next_page = json.loads(request("/api/explore?review=flagged&page=1&sort=event")[0])
            assert next_page["residual_bands"] == result["residual_bands"]
            assert handler.aggregate_cache.cache_info().hits == 1
            assert handler.aggregate_cache.cache_info().maxsize == 16
            row = result["events"][0]["row_id"]
            event = json.loads(request(f"/api/event?row_id={row}")[0])
            assert event["absolute_residual"] > 0.01
            for path, code in (
                ("/api/explore?width=NaN", 400),
                ("/api/event?row_id=0", 400),
                ("/api/explore?width=0.5&width=1", 400),
                ("/api/explore?unknown=1", 400),
                ("/api/explore?event_id=" + "9" * 2050, 400),
                ("/missing", 404),
                ("/data/provenance.json", 404),
            ):
                with pytest.raises(HTTPError) as exc:
                    request(path)
                assert exc.value.code == code
                exc.value.close()
            for headers in (
                {"Host": "untrusted.example"},
                {"Origin": "https://untrusted.example"},
                {"Sec-Fetch-Site": "cross-site"},
            ):
                with pytest.raises(HTTPError) as exc:
                    urlopen(Request(base + "/api/meta", headers=headers), timeout=10)
                assert exc.value.code == 403
                exc.value.close()
            # Exercise the real server response with the actual frontend code, not
            # just the independent fixture used by the DOM/Canvas smoke test.
            if shutil.which("node"):
                completed = subprocess.run(
                    ["node", "tools/check_frontend.cjs"],
                    env={**os.environ, "PARTICLELENS_TEST_URL": base},
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=35,
                    check=False,
                )
                assert completed.returncode == 0, completed.stdout + completed.stderr
                assert "Real HTTP + frontend state integration PASS" in completed.stdout
        finally:
            server.shutdown()
            thread.join(timeout=10)
