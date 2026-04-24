"""IQR outlier removal + tube training per methodology (0.5 / 99.5 percentiles)."""
from __future__ import annotations

import numpy as np

from immunity.pipeline import Invariants


def iqr_mask(values: np.ndarray) -> np.ndarray:
    if values.size < 4:
        return np.ones(values.shape, dtype=bool)
    q1, q3 = np.percentile(values, [25, 75])
    iqr = max(q3 - q1, 1e-12)
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return (values >= lo) & (values <= hi)


def invariants_to_matrix(history: list[Invariants]) -> dict[str, np.ndarray]:
    return {k: np.array([h.as_dict()[k] for h in history], dtype=float) for k in ("pi1", "pi2", "pi3", "pi4")}


def apply_iqr_per_invariant(history: list[Invariants]) -> list[Invariants]:
    if not history:
        return []
    m = invariants_to_matrix(history)
    keep = np.ones(len(history), dtype=bool)
    for k in ("pi1", "pi2", "pi3", "pi4"):
        keep &= iqr_mask(m[k])
    return [history[i] for i in range(len(history)) if keep[i]]


def tubes_from_history(
    history: list[Invariants], low_p: float = 0.5, high_p: float = 99.5, use_iqr: bool = True
) -> dict[str, tuple[float, float]]:
    h = apply_iqr_per_invariant(history) if use_iqr else history
    if not h:
        h = history
    m = invariants_to_matrix(h)
    tubes: dict[str, tuple[float, float]] = {}
    for k in ("pi1", "pi2", "pi3", "pi4"):
        values = m[k]
        tubes[k] = (float(np.percentile(values, low_p)), float(np.percentile(values, high_p)))
    return tubes
