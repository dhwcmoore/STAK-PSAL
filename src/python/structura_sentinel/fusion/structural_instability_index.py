"""
fusion/structural_instability_index.py — Structura Sentinel

Structural Instability Index (SII): memory-aware early-warning signal.

SII(t) = Σ w_i * component_i(t)

where components are:
  strain               normalised displacement of current state from baseline
  strain_velocity      rate of change of strain (finite difference)
  rupture_tendency     proximity to a detected rupture event (CP score)
  topology_loss        β₁ deviation from baseline (topological signal)
  propagation_risk     fraction of post-onset windows labelled SJ_SHIFT or SJ_RUPTURE
  memory_burden        composite temporal memory burden
  persistence_tendency cumulative-max / time normalisation (sustained elevation)

Warning levels (monotone thresholds):
  Nominal  — SII < τ_watch
  Watch    — τ_watch ≤ SII < τ_high
  High     — τ_high  ≤ SII < τ_critical
  Critical — SII ≥ τ_critical

Public API
----------
  result = compute_sii(
      strain, rupture_tendency, topology_loss, propagation_risk, memory_burden,
      weights=SIIWeights(), thresholds=SIIThresholds()
  )
  -> SIIResult

  level = classify_sii(score, thresholds)
  -> str  ("Nominal" | "Watch" | "High" | "Critical")
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


# ── configuration types ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class SIIWeights:
    """
    Nonnegative weights for each SII component.

    These match the Rocq SIIWeights record:
      w_strain, w_strain_velocity, w_rupture_tendency,
      w_topology_loss, w_propagation_risk, w_memory_burden,
      w_persistence_tendency
    """
    strain: float = 1.00
    strain_velocity: float = 0.75
    rupture_tendency: float = 1.25
    topology_loss: float = 1.25
    propagation_risk: float = 1.00
    memory_burden: float = 1.10
    persistence_tendency: float = 0.80


@dataclass(frozen=True)
class SIIThresholds:
    """
    Monotone warning thresholds.  Must satisfy watch ≤ high ≤ critical.
    """
    watch: float = 1.0
    high: float = 2.0
    critical: float = 3.0

    def __post_init__(self) -> None:
        if not (self.watch <= self.high <= self.critical):
            raise ValueError(
                f"SIIThresholds: thresholds must satisfy watch ≤ high ≤ critical, "
                f"got watch={self.watch}, high={self.high}, critical={self.critical}"
            )


# ── output type ───────────────────────────────────────────────────────────────

@dataclass
class SIIResult:
    score: np.ndarray
    levels: list[str]
    # component arrays
    strain: np.ndarray
    strain_velocity: np.ndarray
    rupture_tendency: np.ndarray
    topology_loss: np.ndarray
    propagation_risk: np.ndarray
    memory_burden: np.ndarray
    persistence_tendency: np.ndarray
    # summary
    first_watch_index: int | None
    first_high_index: int | None
    first_critical_index: int | None
    max_score: float
    weights: SIIWeights
    thresholds: SIIThresholds


# ── classification ────────────────────────────────────────────────────────────

def classify_sii(score: float, thresholds: SIIThresholds) -> str:
    """Classify a scalar SII score into a warning level string."""
    if score >= thresholds.critical:
        return "Critical"
    if score >= thresholds.high:
        return "High"
    if score >= thresholds.watch:
        return "Watch"
    return "Nominal"


def _first_index_at_or_above(arr: np.ndarray, threshold: float) -> int | None:
    indices = np.where(arr >= threshold)[0]
    return int(indices[0]) if len(indices) > 0 else None


# ── main computation ──────────────────────────────────────────────────────────

def compute_sii(
    strain: np.ndarray,
    rupture_tendency: np.ndarray,
    topology_loss: np.ndarray,
    propagation_risk: np.ndarray,
    memory_burden: np.ndarray,
    weights: SIIWeights = SIIWeights(),
    thresholds: SIIThresholds = SIIThresholds(),
) -> SIIResult:
    """
    Compute the Structural Instability Index time series.

    All input arrays must have the same length N.

    Parameters
    ----------
    strain            : normalised deviation of current state from baseline.
    rupture_tendency  : per-timestep CP score (normalised to [0,1]).
    topology_loss     : per-timestep β₁ deviation from baseline (normalised).
    propagation_risk  : per-timestep fraction of windows at or above SJ_SHIFT.
    memory_burden     : per-timestep composite memory burden from
                        temporal_memory_layer.memory_burden().
    weights           : SIIWeights instance.
    thresholds        : SIIThresholds instance.

    Returns
    -------
    SIIResult with full time series and lead-time summary fields.
    """
    strain = np.asarray(strain, dtype=float)
    rupture_tendency  = np.asarray(rupture_tendency,  dtype=float)
    topology_loss     = np.asarray(topology_loss,     dtype=float)
    propagation_risk  = np.asarray(propagation_risk,  dtype=float)
    memory_burden     = np.asarray(memory_burden,     dtype=float)

    N = len(strain)

    # Derived components
    strain_velocity = np.gradient(strain)

    # Persistence tendency: cumulative max of strain decaying by time index.
    # Captures "has it ever been this bad" without an unbounded accumulation.
    cummax = np.maximum.accumulate(strain)
    persistence_tendency = cummax / (1.0 + np.arange(N))

    score = (
        weights.strain            * strain
        + weights.strain_velocity * strain_velocity
        + weights.rupture_tendency * rupture_tendency
        + weights.topology_loss    * topology_loss
        + weights.propagation_risk * propagation_risk
        + weights.memory_burden    * memory_burden
        + weights.persistence_tendency * persistence_tendency
    )

    levels = [classify_sii(float(x), thresholds) for x in score]

    return SIIResult(
        score=score,
        levels=levels,
        strain=strain,
        strain_velocity=strain_velocity,
        rupture_tendency=rupture_tendency,
        topology_loss=topology_loss,
        propagation_risk=propagation_risk,
        memory_burden=memory_burden,
        persistence_tendency=persistence_tendency,
        first_watch_index=_first_index_at_or_above(score, thresholds.watch),
        first_high_index=_first_index_at_or_above(score, thresholds.high),
        first_critical_index=_first_index_at_or_above(score, thresholds.critical),
        max_score=float(score.max()) if N > 0 else 0.0,
        weights=weights,
        thresholds=thresholds,
    )
