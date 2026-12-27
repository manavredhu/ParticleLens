import numpy as np
import pytest

from src.particlelens.precision import (
    clean_json,
    decimal_mass,
    rounding_consistency,
    square_interval,
    squared_mass,
)


def test_known_four_vector():
    v = np.array([[5, 3, 0, 0, 5, -3, 0, 0, 10]], dtype=float)
    assert squared_mass(v)[0] == 100
    assert decimal_mass(["5", "3", "0", "0", "5", "-3", "0", "0", "10"]) == 10


def test_interval_crosses_zero():
    low, high = square_interval(np.array([-2.0, 1.0]), np.array([1.0, 3.0]))
    assert np.array_equal(low, [0, 1])
    assert np.array_equal(high, [4, 9])


def test_rounding_overlap_and_nonoverlap():
    v = np.array([[5, 3, 0, 0, 5, -3, 0, 0, 10], [5, 3, 0, 0, 5, -3, 0, 0, 20]], dtype=float)
    assert rounding_consistency(v, np.full_like(v, 0.005)).tolist() == [True, False]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_json_rejects_nonfinite(value):
    with pytest.raises(ValueError, match="Non-finite"):
        clean_json({"x": [value]})
