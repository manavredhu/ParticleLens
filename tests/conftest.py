import csv
import io

import pytest

from src.particlelens.experiments import to_csv
from src.particlelens.ingestion import ROOT, read_bytes


@pytest.fixture(scope="session")
def sample_data():
    return read_bytes(ROOT / "data/sample.csv.gz")


@pytest.fixture
def tiny(sample_data):
    rows = list(csv.reader(io.StringIO(sample_data.decode(), newline="")))
    return to_csv(rows[:9])
