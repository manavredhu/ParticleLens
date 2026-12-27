"""Local, optional microbenchmark; timings are observations, not guarantees."""

import argparse
import json
import platform
import statistics
import time
from pathlib import Path

import duckdb
import numpy as np

from src.particlelens.ingestion import acquire
from src.particlelens.precision import raw_fields, squared_mass
from src.particlelens.quality import sql, stage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/benchmark.json"))
    args = parser.parse_args()
    data, meta = acquire("cached")
    values, _, _, _ = raw_fields(data)
    measurements = {"duckdb_create_and_fetch_ms": [], "numpy_vector_and_array_ms": []}
    with stage(data) as con:
        for i in range(8):
            start = time.perf_counter()
            con.execute(sql("mass_analysis.sql"))
            sql_values = con.execute(
                "SELECT recomputed_mass FROM masses ORDER BY row_id"
            ).fetchnumpy()["recomputed_mass"]
            sql_ms = (time.perf_counter() - start) * 1000
            con.execute("DROP TABLE masses")
            start = time.perf_counter()
            numpy_values = np.sqrt(squared_mass(values))
            numpy_ms = (time.perf_counter() - start) * 1000
            assert np.max(np.abs(sql_values - numpy_values)) <= 1e-6
            if i > 0:
                measurements["duckdb_create_and_fetch_ms"].append(sql_ms)
                measurements["numpy_vector_and_array_ms"].append(numpy_ms)
    result = {
        "rows": meta["rows"],
        "sha256": meta["sha256"],
        "python": platform.python_version(),
        "platform": platform.platform(),
        "duckdb": duckdb.__version__,
        "numpy": np.__version__,
        "repeats": 7,
        "warmups": 1,
        "measurements_ms": measurements,
        "median_ms": {k: statistics.median(v) for k, v in measurements.items()},
        "scope": "In-memory calculation only, excludes input parsing/setup. SQL creates the full event-level mass table and retrieves its mass column; NumPy computes and returns an array. The work and materialization differ: do not interpret their ratio as an end-to-end engine speedup.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["median_ms"], indent=2))


if __name__ == "__main__":
    main()
