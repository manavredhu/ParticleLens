import csv
import io

import pytest

from src.particlelens.experiments import to_csv
from src.particlelens.ingestion import (
    ROOT,
    InputError,
    acquire,
    inspect_csv,
    provenance,
    read_bytes,
    sha256,
)


@pytest.mark.parametrize("mode,n", [("cached", 100000), ("sample", 10000)])
def test_pinned_snapshot(mode, n):
    data, metadata = acquire(mode)
    assert metadata["rows"] == n
    assert metadata["sha256"] == sha256(data)
    assert metadata["header_whitespace_normalized"]
    assert metadata["snapshot_identity"] == ("full" if mode == "cached" else "sample")


def test_sample_is_deterministic_exact_subset(sample_data):
    rows = read_bytes(ROOT / "data/MuRun2010B.csv.gz").splitlines(keepends=True)
    import hashlib

    ranked = sorted(
        range(1, len(rows)),
        key=lambda i: (hashlib.sha256(b",".join(rows[i].split(b",", 2)[:2])).digest(), i),
    )
    assert sample_data == rows[0] + b"".join(rows[i] for i in sorted(ranked[:10000]))


def test_live_checksum_is_enforced(monkeypatch, sample_data):
    monkeypatch.setattr("src.particlelens.ingestion.download_live", lambda: sample_data)
    with pytest.raises(InputError, match="SHA-256 mismatch"):
        acquire("live")


def test_live_hash_match(monkeypatch):
    full = read_bytes(ROOT / "data/MuRun2010B.csv.gz")
    monkeypatch.setattr("src.particlelens.ingestion.download_live", lambda: full)
    _, meta = acquire("live")
    assert meta["sha256"] == provenance()["full"]["sha256"]


@pytest.mark.parametrize(
    "kind", ["wrong_header", "truncated", "empty", "invalid_encoding", "bad_quote"]
)
def test_invalid_csv_rejected(tiny, kind):
    rows = list(csv.reader(io.StringIO(tiny.decode())))
    if kind == "wrong_header":
        rows[0][0] = "wrong"
        raw = to_csv(rows)
    elif kind == "truncated":
        rows[-1].pop()
        raw = to_csv(rows)
    elif kind == "empty":
        raw = to_csv(rows[:1])
    elif kind == "invalid_encoding":
        raw = b"\xff"
    else:
        raw = tiny + b'"unterminated'
    with pytest.raises(InputError):
        inspect_csv(raw)


def test_custom_file_is_not_certified(tmp_path, tiny):
    path = tmp_path / "custom.csv"
    path.write_bytes(tiny)
    _, meta = acquire("file", path)
    assert meta["snapshot_identity"] == "custom"
    assert meta["rows"] == 8


def test_missing_file(tmp_path):
    with pytest.raises(InputError, match="Cannot read"):
        acquire("file", tmp_path / "missing.csv")


def test_bad_gzip(tmp_path):
    path = tmp_path / "invalid.csv.gz"
    path.write_bytes(b"not a gzip")
    with pytest.raises(InputError):
        read_bytes(path)
