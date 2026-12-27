"""Orchestrate SQL gates, independent precision checks and report data."""

from .experiments import run_experiments
from .precision import clean_json, compare
from .quality import blocked, check_quality, records, sql, stage


def analyze(data: bytes, manifest: dict, *, experiments: bool = True) -> dict:
    result = {"manifest": manifest, "status": "BLOCKED", "quality_rules": []}
    with stage(data) as con:
        rules = check_quality(con)
        result["quality_rules"] = rules
        if blocked(rules):
            return result
        result["summary"] = records(con, sql("summary.sql"))[0]
        result["runs"] = records(con, sql("run_analysis.sql"))
        result["cohorts"] = records(con, sql("cohort_analysis.sql"))
        result["histogram"] = records(con, sql("histogram.sql"))
        result["worst_events"] = records(con, sql("worst_events.sql"))
        sql_rows = con.execute(
            "SELECT run_id,event_id,recomputed_mass FROM masses ORDER BY row_id"
        ).fetchall()
    result["precision"] = compare(data, sql_rows)
    result["experiments"] = run_experiments(data) if experiments else []
    result["status"] = (
        "PASS"
        if result["precision"]["cross_validation_pass"]
        and all(case["pass"] for case in result["experiments"])
        else "BLOCKED"
    )
    return clean_json(result)
