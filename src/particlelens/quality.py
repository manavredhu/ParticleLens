"""DuckDB staging and SQL-backed validation gates."""

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

from .ingestion import ROOT, InputError, inspect_csv


def sql(name: str) -> str:
    return (ROOT / "sql" / name).read_text(encoding="utf-8")


def records(con: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    result = con.execute(query)
    names = [column[0] for column in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


@contextmanager
def stage(data: bytes) -> Iterator[duckdb.DuckDBPyConnection]:
    """Use one temporary, in-memory DB; never commit mutable DB files."""
    _, count = inspect_csv(data)
    with tempfile.TemporaryDirectory() as folder:
        csv_path = Path(folder) / "source.csv"
        csv_path.write_bytes(data)
        with duckdb.connect(":memory:", config={"threads": "1"}) as con:
            con.execute(
                """CREATE TEMP TABLE raw_input AS SELECT * FROM read_csv(
                    ?, delim=',', header=true, all_varchar=true, parallel=false,
                    strict_mode=true, null_padding=false, nullstr='', sample_size=-1
                )""",
                [str(csv_path)],
            )
            con.execute(sql("schema.sql"))
            actual = con.execute("SELECT count(*) FROM events").fetchone()[0]
            if actual != count:
                raise InputError(f"CSV/SQL row reconciliation failed: {count} vs {actual}")
            yield con


def check_quality(con: duckdb.DuckDBPyConnection) -> list[dict]:
    rules = records(con, sql("quality_checks.sql"))
    # Only perform floating-point calculations after raw input gates pass.
    if not blocked(rules):
        con.execute(sql("mass_analysis.sql"))
        summary = records(con, sql("summary.sql"))[0]
        for name in ("negative_mass_squared", "nonfinite_mass_squared"):
            rules.append({"rule": name, "severity": "blocking", "affected": summary[name]})
    return rules


def blocked(rules: list[dict]) -> bool:
    return any(r["severity"] == "blocking" and r["affected"] > 0 for r in rules)
