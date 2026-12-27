"""Deterministic, labelled fault injection on a copy of a tiny source slice."""

import csv
import io

from .ingestion import InputError
from .quality import check_quality, stage


def to_csv(rows: list[list[str]]) -> bytes:
    stream = io.StringIO(newline="")
    csv.writer(stream, lineterminator="\n").writerows(rows)
    return stream.getvalue().encode()


def experiment_cases(data: bytes) -> list[tuple[str, str, bytes]]:
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))[:65]
    if len(rows) < 2:
        raise InputError("Cannot construct experiments without rows")

    def change(col: str, value: str) -> bytes:
        copy = [row[:] for row in rows]
        pos = [name.strip() for name in copy[0]].index(col)
        copy[1][pos] = value
        return to_csv(copy)

    def bad_schema() -> bytes:
        copy = [row[:] for row in rows]
        copy[0][3] = "EnergyUnexpected"
        return to_csv(copy)

    return [
        ("duplicate key", "duplicate_event_key", to_csv(rows + [rows[1]])),
        ("missing energy", "missing_or_nonfinite_measurement", change("E1", "")),
        ("nonnumeric momentum", "missing_or_nonfinite_measurement", change("px1", "bad")),
        ("infinite energy", "missing_or_nonfinite_measurement", change("E2", "inf")),
        ("NaN measurement", "missing_or_nonfinite_measurement", change("eta2", "NaN")),
        ("invalid identifier", "invalid_identifier", change("Event", "1.5")),
        ("unknown muon type", "invalid_muon_type", change("Type1", "X")),
        ("invalid charge", "impossible_domain_value", change("Q1", "0")),
        ("outside selection", "outside_documented_mass_window", change("M", "200")),
        ("negative squared mass", "negative_mass_squared", change("px1", "1000000")),
        ("schema drift", "input_error", bad_schema()),
        ("malformed width", "input_error", to_csv(rows[:-1] + [rows[-1][:-1]])),
        ("empty dataset", "input_error", to_csv(rows[:1])),
    ]


def run_experiments(data: bytes) -> list[dict]:
    results = []
    for name, expected, corrupted in experiment_cases(data):
        try:
            with stage(corrupted) as con:
                rules = check_quality(con)
                observed = [
                    r["rule"] for r in rules if r["severity"] == "blocking" and r["affected"]
                ]
        except InputError:
            observed = ["input_error"]
        results.append(
            {
                "scenario": name,
                "expected": expected,
                "observed": observed,
                "pass": expected in observed,
            }
        )
    return results
