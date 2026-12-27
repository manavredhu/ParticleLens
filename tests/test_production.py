"""Regression tests for the production HTTP application."""

import pytest

from src.particlelens.ingestion import acquire
from src.particlelens.pipeline import analyze
from src.particlelens.production import create_app
from src.particlelens.quality import blocked, check_quality, stage

PUBLIC_HOST = "particlelens.example"
BASE_URL = f"https://{PUBLIC_HOST}"


@pytest.fixture(scope="module", params=["sample", "cached"])
def production(request):
    data, meta = acquire(request.param)
    audit = analyze(data, meta)

    with stage(data) as con:
        assert not blocked(check_quality(con))
        app = create_app(con, audit, PUBLIC_HOST)
        app.config["TESTING"] = True
        yield app.test_client(), audit


def test_health(production):
    client, _ = production
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json == {"status": "ok"}


def test_frontend(production):
    client, _ = production

    for path in ("/", "/app.js", "/style.css"):
        response = client.get(path, base_url=BASE_URL, buffered=True)
        assert response.status_code == 200
        assert response.data
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_scientific_metadata(production):
    client, audit = production
    response = client.get("/api/meta", base_url=BASE_URL)

    assert response.status_code == 200
    assert response.json["status"] == "PASS"
    assert response.json["api_version"] == 3
    assert response.json["summary"] == audit["summary"]


def test_explore_reconciliation(production):
    client, audit = production
    response = client.get("/api/explore", base_url=BASE_URL)

    assert response.status_code == 200
    result = response.json

    assert result["stats"]["events"] == audit["summary"]["events"]
    assert result["stats"]["flagged"] == audit["summary"]["residual_gt_001"]
    assert sum(result["residual_bands"]) == result["stats"]["events"]

    for key in ("published_count", "computed_count"):
        assert sum(row[key] for row in result["histogram"]) == result["stats"]["events"]


def test_event_detail(production):
    client, _ = production

    result = client.get("/api/explore", base_url=BASE_URL).json
    row_id = result["events"][0]["row_id"]

    response = client.get(f"/api/event?row_id={row_id}", base_url=BASE_URL)

    assert response.status_code == 200
    assert response.json["row_id"] == row_id


@pytest.mark.parametrize(
    "path",
    [
        "/api/explore?width=NaN",
        "/api/explore?width=0.5&width=1",
        "/api/explore?unknown=1",
        "/api/explore?page=-1",
        "/api/event?row_id=0",
        "/api/explore?event_id=" + "9" * 2050,
    ],
)
def test_invalid_queries(production, path):
    client, _ = production
    assert client.get(path, base_url=BASE_URL).status_code == 400


def test_untrusted_host(production):
    client, _ = production
    response = client.get("/api/meta", base_url="https://untrusted.example")
    assert response.status_code == 403


def test_untrusted_origin(production):
    client, _ = production
    response = client.get(
        "/api/meta",
        base_url=BASE_URL,
        headers={"Origin": "https://untrusted.example"},
    )
    assert response.status_code == 403


def test_same_origin(production):
    client, _ = production
    response = client.get(
        "/api/meta",
        base_url=BASE_URL,
        headers={"Origin": BASE_URL},
    )
    assert response.status_code == 200


def test_cross_site_api(production):
    client, _ = production
    response = client.get(
        "/api/meta",
        base_url=BASE_URL,
        headers={"Sec-Fetch-Site": "cross-site"},
        buffered=True,
    )
    assert response.status_code == 403


def test_external_navigation(production):
    client, _ = production
    response = client.get(
        "/",
        base_url=BASE_URL,
        headers={"Sec-Fetch-Site": "cross-site"},
        buffered=True,
    )
    assert response.status_code == 200


def test_private_files_not_exposed(production):
    client, _ = production

    for path in (
        "/data/provenance.json",
        "/pyproject.toml",
        "/.git/config",
        "/uv.lock",
    ):
        assert client.get(path, base_url=BASE_URL).status_code == 404
