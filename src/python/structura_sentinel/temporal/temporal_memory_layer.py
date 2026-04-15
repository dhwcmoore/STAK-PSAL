"""
temporal/temporal_memory_layer.py — Structura Sentinel

Four-component temporal memory model for the SII pipeline.

Components
----------
  short_memory          Exponential smoothing (EWMA) on the stress series.
                        Captures recent accumulation; controlled by short_alpha.

  long_memory           Slow EWMA on the same series.  Captures sustained
                        elevation over a longer horizon; controlled by long_alpha.

  burst_memory          Accumulates excess shocks above a threshold and decays
                        exponentially.  Distinguishes isolated spikes from
                        sustained stress.

  cyclical_reminiscence Pearson correlation against past windows of equal length.
                        Non-zero only when current behaviour closely mirrors a
                        past episode (r ≥ similarity_threshold).

  These four components are semantically distinct:
    - recurrence  ≠  accumulation
    - burst       ≠  sustained elevation
  This is encoded explicitly in the types and must be preserved in any
  downstream formalisation.

Public API
----------
  result = compute_temporal_memory(stress_series, profile)
      -> TemporalMemoryState

  burden = memory_burden(state, alpha_short, alpha_long, alpha_burst, alpha_cycle)
      -> float in [0, ∞)  (not clipped; callers normalise as needed)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from structura_sentinel.temporal.memory_profiles import SIIMemoryProfile


# ── output type ───────────────────────────────────────────────────────────────

@dataclass
class TemporalMemoryState:
    """Per-timestep arrays for each memory component (same length as input)."""
    short_memory: np.ndarray
    long_memory: np.ndarray
    burst_memory: np.ndarray
    cyclical_reminiscence: np.ndarray


# ── component kernels ─────────────────────────────────────────────────────────

def _exp_smooth(series: np.ndarray, alpha: float) -> np.ndarray:
    """
    EWMA: out[t] = alpha * out[t-1] + (1 - alpha) * series[t].

    alpha = 0 → output is identically zero (used by NO_SII_MEMORY).
    """
    out = np.zeros(len(series), dtype=float)
    if len(series) == 0 or alpha == 0.0:
        return out
    out[0] = series[0]
    for i in range(1, len(series)):
        out[i] = alpha * out[i - 1] + (1.0 - alpha) * series[i]
    return out


def _burst_memory(
    series: np.ndarray,
    threshold: float,
    decay: float,
) -> np.ndarray:
    """
    Accumulate shocks above *threshold* with exponential decay *decay*.

    out[t] = decay * out[t-1] + max(0, |series[t]| - threshold)

    threshold = inf (NO_SII_MEMORY) → output is identically zero.
    """
    out = np.zeros(len(series), dtype=float)
    if len(series) == 0 or not np.isfinite(threshold):
        return out
    for i in range(1, len(series)):
        shock = max(0.0, abs(float(series[i])) - threshold)
        out[i] = decay * out[i - 1] + shock
    return out


def _cyclical_reminiscence(
    series: np.ndarray,
    window: int = 20,
    similarity_threshold: float = 0.90,
) -> np.ndarray:
    """
    At each timestep t ≥ window, compare the current window series[t-window:t]
    against all equally-sized past windows.  out[t] = best Pearson r found
    if it meets similarity_threshold, else 0.

    similarity_threshold > 1.0 (NO_SII_MEMORY) → output is identically zero.
    """
    n = len(series)
    out = np.zeros(n, dtype=float)
    if similarity_threshold > 1.0 or n < 2 * window:
        return out
    for i in range(window, n):
        current = series[i - window : i]
        best = 0.0
        for j in range(0, i - window):
            past = series[j : j + window]
            if len(past) < window:
                continue
            corr_matrix = np.corrcoef(current, past)
            if corr_matrix.shape == (2, 2):
                r = corr_matrix[0, 1]
                if np.isfinite(r):
                    best = max(best, r)
        out[i] = best if best >= similarity_threshold else 0.0
    return out


# ── public API ────────────────────────────────────────────────────────────────

def compute_temporal_memory(
    stress_series: np.ndarray,
    profile: SIIMemoryProfile,
    recurrence_window: int = 20,
) -> TemporalMemoryState:
    """
    Compute all four memory components from a scalar stress time series.

    Parameters
    ----------
    stress_series     : 1-D array of stress values (e.g. per-window topology stress).
    profile           : SIIMemoryProfile controlling all kernel parameters.
    recurrence_window : length of the sliding window for cyclical reminiscence.

    Returns
    -------
    TemporalMemoryState with four arrays, each of length len(stress_series).
    """
    arr = np.asarray(stress_series, dtype=float)
    return TemporalMemoryState(
        short_memory=_exp_smooth(arr, profile.short_alpha),
        long_memory=_exp_smooth(arr, profile.long_alpha),
        burst_memory=_burst_memory(arr, profile.burst_threshold, profile.burst_decay),
        cyclical_reminiscence=_cyclical_reminiscence(
            arr,
            window=recurrence_window,
            similarity_threshold=profile.recurrence_similarity_threshold,
        ),
    )


def memory_burden(
    state: TemporalMemoryState,
    alpha_short: float = 0.40,
    alpha_long: float = 0.30,
    alpha_burst: float = 0.20,
    alpha_cycle: float = 0.10,
) -> np.ndarray:
    """
    Scalar memory burden at each timestep:

      burden[t] = α_s * short[t] + α_l * long[t] + α_b * burst[t] + α_c * cycle[t]

    Default weights sum to 1.0 and are not normalised internally — callers are
    free to pass non-unit weights.

    Returns a 1-D array of the same length as the state arrays.
    """
    return (
        alpha_short * state.short_memory
        + alpha_long * state.long_memory
        + alpha_burst * state.burst_memory
        + alpha_cycle * state.cyclical_reminiscence
    )
