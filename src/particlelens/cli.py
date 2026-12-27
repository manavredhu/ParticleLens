"""Command-line entry point; non-zero status on failed integrity checks."""

import argparse
import json
import sys
from pathlib import Path

import duckdb

from .ingestion import InputError, acquire
from .pipeline import analyze
from .report import write_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit the CMS Run2010B dimuon snapshot")
    parser.add_argument("--mode", choices=("cached", "sample", "live", "file"), default="cached")
    parser.add_argument("--input", type=Path, help="CSV or CSV.gz for --mode file")
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    args = parser.parse_args(argv)
    if (args.mode == "file") != (args.input is not None):
        parser.error("--input is required for --mode file and forbidden otherwise")
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = {"mode": args.mode}
    try:
        data, metadata = acquire(args.mode, args.input)
        result = analyze(data, metadata)
    except (InputError, duckdb.Error, ValueError, OSError) as exc:
        if isinstance(exc, InputError) and exc.manifest is not None:
            metadata = exc.manifest
        result = {"status": "BLOCKED", "manifest": metadata, "quality_rules": [], "error": str(exc)}
    (args.output / "audit.json").write_text(
        json.dumps(result, indent=2, allow_nan=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    write_report(result, args.output / "report.html")
    print(f"{result['status']}: {result.get('summary', {}).get('events', 'unavailable')} events")
    print(f"Report: {args.output / 'report.html'}")
    if result.get("error"):
        print(result["error"], file=sys.stderr)
    return 0 if result["status"] == "PASS" else 2
