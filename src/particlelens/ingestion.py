"""Strict CSV ingestion. Preserve raw bytes and distinguish identity from quality."""

import csv
import gzip
import hashlib
import io
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HEADER = (
    "Run",
    "Event",
    "Type1",
    "E1",
    "px1",
    "py1",
    "pz1",
    "pt1",
    "eta1",
    "phi1",
    "Q1",
    "Type2",
    "E2",
    "px2",
    "py2",
    "pz2",
    "pt2",
    "eta2",
    "phi2",
    "Q2",
    "M",
)
MAX_BYTES = 32 * 1024 * 1024
SOURCE_URL = "https://opendata.cern/record/700/files/MuRun2010B.csv"


class InputError(ValueError):
    """An input cannot safely be analyzed."""

    def __init__(self, message: str, manifest: dict | None = None):
        super().__init__(message)
        self.manifest = manifest


def read_bytes(path: Path) -> bytes:
    """Read the uncompressed CSV, with a conservative memory bound."""
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    except (OSError, EOFError) as exc:
        raise InputError(f"Cannot read {path.name}: {exc}") from exc
    if len(data) > MAX_BYTES:
        raise InputError("Uncompressed input exceeds the 32 MiB limit")
    return data


def inspect_csv(data: bytes) -> tuple[list[str], int]:
    """Check exact schema after trimming header whitespace and every record width."""
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        original = next(reader, None)
        if original is None or tuple(x.strip() for x in original) != HEADER:
            raise InputError("Schema mismatch: expected the 21 CMS fields in documented order")
        count = 0
        for row in reader:
            count += 1
            if len(row) != len(HEADER):
                raise InputError(
                    f"Malformed CSV record {count}: expected 21 fields, got {len(row)}"
                )
        if count == 0:
            raise InputError("No events in CSV")
        return original, count
    except (UnicodeError, csv.Error) as exc:
        raise InputError(f"Invalid UTF-8 CSV: {exc}") from exc


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def provenance() -> dict:
    return json.loads((ROOT / "data" / "provenance.json").read_text(encoding="utf-8"))


def download_live() -> bytes:
    """Fetch the official URL; no automatic fallback or unverifiable substitute."""
    try:
        request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "ParticleLens/0.1"})
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(MAX_BYTES + 1)
    except (OSError, ValueError) as exc:
        raise InputError(f"Live download failed; use --mode cached: {exc}") from exc
    if len(data) > MAX_BYTES:
        raise InputError("Live download exceeds input limit")
    return data


def acquire(mode: str, file: Path | None = None) -> tuple[bytes, dict]:
    """Return CSV and auditable identity metadata; custom data is never certified."""
    expected = provenance()
    if mode == "live":
        data = download_live()
        reference = expected["full"]
        source = SOURCE_URL
    elif mode in {"cached", "sample"}:
        reference = expected["full" if mode == "cached" else "sample"]
        source = reference["path"]
        data = read_bytes(ROOT / source)
    elif mode == "file" and file is not None:
        data = read_bytes(file)
        reference = None
        source = file.name
    else:
        raise InputError("--mode file requires --input; other modes use their fixed source")
    digest = sha256(data)
    partial = {"mode": mode, "source": source, "sha256": digest, "input_bytes": len(data)}
    if reference and digest != reference["sha256"]:
        raise InputError(
            f"SHA-256 mismatch in {mode} mode; refusing to analyze changed bytes", partial
        )
    try:
        header, count = inspect_csv(data)
    except InputError as exc:
        raise InputError(str(exc), partial) from exc
    if reference and count != reference["rows"]:
        raise InputError(
            f"Row count mismatch: {count} vs {reference['rows']}", {**partial, "rows": count}
        )
    full_match = digest == expected["full"]["sha256"]
    sample_match = digest == expected["sample"]["sha256"]
    return data, {
        "mode": mode,
        "source": source,
        "sha256": digest,
        "input_bytes": len(data),
        "rows": count,
        "original_header": header,
        "header_whitespace_normalized": header != list(HEADER),
        "snapshot_identity": "full" if full_match else "sample" if sample_match else "custom",
        "doi": expected["doi"],
        "license": expected["license"],
        "provenance_note": expected["provenance_note"],
    }
