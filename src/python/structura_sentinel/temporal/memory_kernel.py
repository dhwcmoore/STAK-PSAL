"""
temporal/memory_kernel.py — Structura Sentinel
Memory-weighted strain: exponentially weighted moving average of per-region strain.

This is the first real temporal feature of the system. It answers:
  "Has this region been accumulating strain over multiple evaluation windows,
   even if the current window's strain appears modest?"

The EWMA gives recent windows more weight than older ones, but does not
forget abruptly. The smoothing factor alpha controls the half-life:
  alpha = 0.2 → past strain has ~60% weight over 4 windows
  alpha = 0.5 → past strain has ~50% weight over 1 window (more reactive)

Public API
----------
    update_memory_weighted_strain(region_id, current_strain, history_store, alpha)
        -> float (memory-weighted strain for this window)

    initialise_history_store() -> dict
        Factory for a fresh in-memory history store.
"""

from __future__ import annotations

from typing import Dict, List


# Default EWMA smoothing factor (conservative: slow to forget, slow to alarm)
DEFAULT_ALPHA: float = 0.2


def update_memory_weighted_strain(
    region_id: str,
    current_strain: float,
    history_store: Dict[str, List[float]],
    alpha: float = DEFAULT_ALPHA,
) -> float:
    """
    Update and return the memory-weighted strain for a region.

    EWMA formula:
        mws_t = alpha * current_strain + (1 - alpha) * mws_{t-1}

    On the first observation for a region, memory-weighted strain equals
    current strain (no prior to smooth against).

    Args:
        region_id:      region identifier (key in history_store).
        current_strain: strain value from process_coherence for this window.
        history_store:  mutable dict of region_id → list of past strain values.
                        The function appends the new value in place.
        alpha:          EWMA smoothing factor in (0, 1].

    Returns:
        Memory-weighted strain for this window (float in [0, 1]).

    Side effect:
        Appends the memory-weighted strain to history_store[region_id].
    """
    current_strain = max(0.0, min(1.0, current_strain))
    prior = history_store.get(region_id, [])

    if not prior:
        mws = current_strain
    else:
        mws = alpha * current_strain + (1.0 - alpha) * prior[-1]

    mws = max(0.0, min(1.0, mws))

    if region_id not in history_store:
        history_store[region_id] = []
    history_store[region_id].append(mws)

    return mws


def initialise_history_store() -> Dict[str, List[float]]:
    """Return a fresh, empty history store for use across pipeline windows."""
    return {}


def trim_history_store(
    history_store: Dict[str, List[float]],
    max_length: int = 100,
) -> None:
    """
    Keep only the most recent `max_length` entries per region to prevent
    unbounded growth in long-running pipelines.
    Mutates history_store in place.
    """
    for region_id in history_store:
        if len(history_store[region_id]) > max_length:
            history_store[region_id] = history_store[region_id][-max_length:]


def update_region_history(
    history_store: Dict,
    region_id: str,
    key: str,
    value: float,
    max_len: int = 200,
) -> None:
    """
    Append *value* to history_store[region_id][key], capping at max_len.

    The new-format history store is:
        {region_id: {key: [float, ...], ...}}

    Keys are typically: "topological", "physical", "historical", "mode",
    "concrescence", "strain".

    Mutates history_store in place.
    """
    if region_id not in history_store:
        history_store[region_id] = {}
    region_hist = history_store[region_id]

    if key not in region_hist:
        region_hist[key] = []

    region_hist[key].append(float(value))

    if len(region_hist[key]) > max_len:
        region_hist[key] = region_hist[key][-max_len:]


def initialise_region_history_store() -> Dict:
    """
    Return a fresh history store compatible with update_region_history.
    Format: {region_id: {key: [float, ...]}}
    """
    return {}
