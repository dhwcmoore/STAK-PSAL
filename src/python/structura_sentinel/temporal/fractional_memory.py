"""
fractional_memory.py — Power-law fractional memory kernel.

K(Δt) = (Δt + ε)^(-γ),  γ ∈ (0,1)

This gives sub-exponential decay: older coherence events are forgotten more
slowly than EWMA but more quickly than a uniform window.  γ=0.7 is the
Scotford calibrated default.

Public API
----------
fractional_memory(series, gamma, default) -> float
    Weighted average of a series where position 0 = oldest, -1 = most recent.
    Weight for position i (0-indexed from oldest) is K(n-1-i) where n=len(series).

fractional_memory_with_current(history, current, gamma, default) -> float
    Convenience: appends current to history (non-destructively) and calls
    fractional_memory on the combined sequence.
"""

import math
from typing import List, Optional, Sequence


def _kernel_weight(delta_t: int, gamma: float, epsilon: float = 1e-6) -> float:
    """K(Δt) = (Δt + ε)^(-γ)."""
    return (delta_t + epsilon) ** (-gamma)


def fractional_memory(
    series: Sequence[float],
    gamma: float = 0.7,
    default: float = 1.0,
    epsilon: float = 1e-6,
) -> float:
    """
    Compute the fractional-memory weighted average of *series*.

    series[0] = oldest observation, series[-1] = most recent.

    If the series is empty, returns *default*.
    If the series has one element, returns that element.
    """
    n = len(series)
    if n == 0:
        return default
    if n == 1:
        return float(series[0])

    # Δt for position i (0=oldest): the most recent point has Δt=1,
    # the oldest has Δt=n.
    total_weight = 0.0
    weighted_sum = 0.0
    for i, value in enumerate(series):
        delta_t = n - i          # 1 for most recent, n for oldest
        w = _kernel_weight(delta_t, gamma, epsilon)
        weighted_sum += w * float(value)
        total_weight += w

    if total_weight == 0.0:
        return default

    return weighted_sum / total_weight


def fractional_memory_with_current(
    history: Sequence[float],
    current: float,
    gamma: float = 0.7,
    default: float = 1.0,
    epsilon: float = 1e-6,
) -> float:
    """
    Append *current* to *history* (non-destructively) then compute
    fractional_memory on the combined sequence.
    """
    combined = list(history) + [current]
    return fractional_memory(combined, gamma=gamma, default=default, epsilon=epsilon)
