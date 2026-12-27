import csv
import io

import pytest

from src.particlelens.experiments import experiment_cases, run_experiments, to_csv
from src.particlelens.ingestion import InputError
from src.particlelens.quality import blocked, check_quality, stage


def test_real_sample_passes_quality(sample_data):
    with stage(sample_data) as con:
        rules = check_quality(con)
    assert not blocked(rules)
    assert {r["rule"]: r["affected"] for r in rules}["same_sign_pair"] == 3519


@pytest.mark.parametrize("index", range(13))
def test_individual_fault_detected(index, tiny):
    _, expected, raw = experiment_cases(tiny)[index]
    if expected == "input_error":
        with pytest.raises(InputError), stage(raw):
            pass
    else:
        with stage(raw) as con:
            rules = check_quality(con)
        assert expected in {
            r["rule"] for r in rules if r["severity"] == "blocking" and r["affected"]
        }
        assert blocked(rules)


def test_same_sign_is_not_blocking(tiny):
    rows = list(csv.reader(io.StringIO(tiny.decode())))
    header = [x.strip() for x in rows[0]]
    rows[1][header.index("Q2")] = rows[1][header.index("Q1")]
    with stage(to_csv(rows)) as con:
        rules = check_quality(con)
    assert not blocked(rules)
    assert next(r for r in rules if r["rule"] == "same_sign_pair")["affected"] >= 1


def test_all_fault_injection_scenarios_pass(tiny):
    results = run_experiments(tiny)
    assert len(results) == 13
    assert all(r["pass"] for r in results)
