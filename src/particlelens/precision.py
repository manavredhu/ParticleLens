"""Independent calculation and bounded input-quantization sensitivity.

The bounds assume each displayed decimal was rounded to its final shown
place. They model input representation only, not detector resolution.
"""

import csv
import io
import math
from decimal import Decimal, DecimalException, localcontext

import numpy as np

FIELDS = ("E1", "px1", "py1", "pz1", "E2", "px2", "py2", "pz2", "M")
THRESHOLD = 0.01
FLOAT64_TOL = 1e-6


def raw_fields(
    data: bytes,
) -> tuple[np.ndarray, np.ndarray, list[tuple[int, int]], list[list[str]]]:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    reader.fieldnames = [name.strip() for name in reader.fieldnames]
    values, steps, keys, tokens = [], [], [], []
    for row in reader:
        text = [row[name].strip() for name in FIELDS]
        ds = [Decimal(value) for value in text]
        tokens.append(text)
        values.append([float(value) for value in ds])
        steps.append([float(Decimal(5).scaleb(value.as_tuple().exponent - 1)) for value in ds])
        keys.append((int(row["Run"]), int(row["Event"])))
    return np.asarray(values), np.asarray(steps), keys, tokens


def squared_mass(values: np.ndarray) -> np.ndarray:
    combined = values[:, :4] + values[:, 4:8]
    e, x, y, z = combined.T
    return e * e - (x * x + y * y + z * z)


def square_interval(low: np.ndarray, high: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lower = np.where((low <= 0) & (high >= 0), 0, np.minimum(low**2, high**2))
    return lower, np.maximum(low**2, high**2)


def rounding_bounds(values: np.ndarray, half_steps: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Conservative interval test in squared-mass space.

    All inputs are independently varied by half their last decimal place.
    This over-approximates possible rounded inputs, not a probability.
    """
    combined = values[:, :4] + values[:, 4:8]
    width = half_steps[:, :4] + half_steps[:, 4:8]
    lo, hi = square_interval(combined - width, combined + width)
    low = lo[:, 0] - hi[:, 1:].sum(axis=1)
    high = hi[:, 0] - lo[:, 1:].sum(axis=1)
    # Account for binary rounding in evaluating the interval endpoints.
    eps = 1e-12 * np.maximum(1, hi.sum(axis=1))
    if not (np.isfinite(low).all() and np.isfinite(high).all() and np.isfinite(eps).all()):
        raise ValueError("Non-finite rounding interval")
    return low - eps, high + eps


def rounding_consistency(values: np.ndarray, half_steps: np.ndarray) -> np.ndarray:
    low, high = rounding_bounds(values, half_steps)
    published = values[:, 8]
    uncertain = half_steps[:, 8]
    plo = np.maximum(0, published - uncertain) ** 2
    phi = (published + uncertain) ** 2
    return (high >= plo) & (low <= phi)


def decimal_mass(tokens: list[str]) -> float:
    with localcontext() as context:
        context.prec = 50
        values = list(map(Decimal, tokens))
        e, x, y, z = (values[i] + values[i + 4] for i in range(4))
        square = e * e - (x * x + y * y + z * z)
        return float(square.sqrt())


def compare(data: bytes, sql_rows: list[tuple]) -> dict:
    values, half_steps, keys, tokens = raw_fields(data)
    sql_keys = [(row[0], row[1]) for row in sql_rows]
    if keys != sql_keys:
        raise ValueError("Event alignment mismatch between SQL and independent parser")
    sql_mass = np.asarray([row[2] for row in sql_rows], dtype=np.float64)
    f64_sq = squared_mass(values)
    if np.any(~np.isfinite(f64_sq)) or np.any(f64_sq < 0):
        raise ValueError("Independent calculation has invalid squared mass")
    f64 = np.sqrt(f64_sq)
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        f32_sq = squared_mass(values.astype(np.float32))
    valid32 = (f32_sq >= 0) & np.isfinite(f32_sq)
    f32 = np.sqrt(f32_sq[valid32]).astype(np.float64)
    err64 = np.abs(sql_mass - f64)
    err32 = np.abs(f32 - f64[valid32])
    residual = np.abs(f64 - values[:, 8])
    # Reference sample: deterministic evenly spaced events plus largest
    # residuals and largest float32 disagreements. Not a random estimate.
    n = len(values)
    indices = set(np.linspace(0, n - 1, min(n, 128), dtype=int).tolist())
    indices.update(np.argsort(residual, kind="stable")[-min(n, 20) :].tolist())
    valid_indices = np.flatnonzero(valid32)
    indices.update(valid_indices[np.argsort(err32, kind="stable")[-min(len(err32), 20) :]].tolist())
    try:
        refs = [abs(f64[i] - decimal_mass(tokens[i])) for i in sorted(indices)]
    except DecimalException as exc:
        raise ValueError("Decimal reference could not calculate a real finite mass") from exc
    fits = rounding_consistency(values, half_steps)
    flags = residual > THRESHOLD
    # Classification is by the published residual threshold, not a physics significance test.
    shifted = np.count_nonzero((np.abs(f32 - values[valid32, 8]) > THRESHOLD) != flags[valid32])
    largest64 = float(np.max(err64))
    largest_ref = max(refs)
    worst = int(np.argmax(residual))
    low, high = rounding_bounds(values[worst : worst + 1], half_steps[worst : worst + 1])
    combined = values[worst, :4] + values[worst, 4:8]
    case = {
        "run_id": keys[worst][0],
        "event_id": keys[worst][1],
        "published_mass_gev": float(values[worst, 8]),
        "recomputed_mass_gev": float(f64[worst]),
        "mass_interval_low_gev": float(np.sqrt(max(0, low[0]))),
        "mass_interval_high_gev": float(np.sqrt(max(0, high[0]))),
        "combined_energy_gev": float(combined[0]),
        "combined_momentum_magnitude_gev": float(np.linalg.norm(combined[1:])),
        "interval_overlaps_published": bool(fits[worst]),
    }
    return {
        "float64_max_sql_difference_gev": largest64,
        "decimal_reference_rows": len(refs),
        "decimal_max_difference_gev": largest_ref,
        "tolerance_gev": FLOAT64_TOL,
        "cross_validation_pass": bool(largest64 <= FLOAT64_TOL and largest_ref <= FLOAT64_TOL),
        "float32_invalid_mass_count": int(np.count_nonzero(~valid32)),
        "float32_max_difference_gev": float(np.max(err32)) if len(err32) else None,
        "float32_p95_difference_gev": float(np.quantile(err32, 0.95)) if len(err32) else None,
        "float32_threshold_classification_changes": int(shifted),
        "rounding_interval_overlap_count": int(np.count_nonzero(fits)),
        "rounding_interval_nonoverlap_count": int(np.count_nonzero(~fits)),
        "flagged_residual_overlap_count": int(np.count_nonzero(flags & fits)),
        "flagged_residual_nonoverlap_count": int(np.count_nonzero(flags & ~fits)),
        "largest_residual_case": case,
        "reference_note": "Decimal uses exact displayed tokens at 50-digit working precision.",
        "interval_note": "Independent half-last-decimal-place intervals; not physical uncertainty.",
    }


def clean_json(value):
    """Reject non-finite output rather than emitting invalid JSON or masking errors."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite value in report")
    if isinstance(value, dict):
        return {k: clean_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_json(v) for v in value]
    return value
