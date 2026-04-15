"""
concrescence_operator.py — Multiplicative Concrescence Operator.

C(R,t,μ) = T̃^wT · P̃^wP · H^wH · M^wM

where T̃ and P̃ are fractional-memory smoothed topological and physical scores,
H is the raw historical coherence, and M is the mode coherence score.

One channel near zero brings the whole product toward zero — this is the
intended behaviour: a single failing channel cannot be masked by good scores
elsewhere.

Public API
----------
compute_concrescence(region_state, history_store, weights, gamma,
                     criticality_boost, rupture_params) -> ConcrescenceResult
"""

import math
from typing import Any, Dict, List, Optional

from concrescence_result import ConcrescenceResult
from fractional_memory import fractional_memory_with_current


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _safe_pow(base: float, exp: float) -> float:
    """base^exp, clamping base to (0,1] to avoid domain errors."""
    b = max(1e-9, min(1.0, base))
    return math.pow(b, exp)


def _sigmoid(x: float) -> float:
    """Standard logistic sigmoid, numerically stable."""
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _get_history(history_store: Dict, region_id: str, key: str) -> List[float]:
    region_hist = history_store.get(region_id, {})
    raw = region_hist.get(key, [])
    # Support both list and deque
    return list(raw)


def _delta_strain(history_store: Dict, region_id: str, current_strain: float) -> float:
    """
    Return strain velocity: current_strain minus previous strain.
    Returns 0.0 if no prior history.
    """
    hist = _get_history(history_store, region_id, "strain")
    if not hist:
        return 0.0
    return current_strain - hist[-1]


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------

def compute_concrescence(
    region_state,
    history_store: Dict[str, Any],
    weights: Dict[str, float],
    gamma: float = 0.7,
    criticality_boost: float = 0.0,
    rupture_params: Optional[Dict[str, float]] = None,
) -> ConcrescenceResult:
    """
    Compute the Concrescence Operator result for one region.

    Parameters
    ----------
    region_state : RegionState
        Must have topological_score, physical_score, historical_score,
        mode_score populated (all in [0,1]).
    history_store : dict
        {region_id: {"topological": [...], "physical": [...], ...}}
        Read-only here — caller updates via update_region_history after.
    weights : dict
        {"topological": wT, "physical": wP, "historical": wH, "mode": wM}
    gamma : float
        Fractional memory decay exponent.
    criticality_boost : float
        Added to strain after computing concrescence (e.g. 0.10 for A+).
    rupture_params : dict, optional
        {"a": float, "b": float, "c": float} for rupture tendency formula.
        Defaults: a=0.6, b=0.3, c=0.1.

    Returns
    -------
    ConcrescenceResult
    """
    rp = rupture_params or {"a": 0.6, "b": 0.3, "c": 0.1}
    region_id = region_state.region_id

    # --- Raw scores from region_state (already in [0,1]) ---
    def _score(attr, default=1.0):
        v = getattr(region_state, attr, None)
        return float(v) if v is not None else default

    t_raw = _score("topological_score")
    p_raw = _score("physical_score")
    h_raw = _score("historical_score")
    m_raw = _score("mode_score")

    # --- Fractional memory smoothing for topological and physical ---
    t_hist = _get_history(history_store, region_id, "topological")
    p_hist = _get_history(history_store, region_id, "physical")

    t_smooth = fractional_memory_with_current(t_hist, t_raw, gamma=gamma, default=t_raw)
    p_smooth = fractional_memory_with_current(p_hist, p_raw, gamma=gamma, default=p_raw)

    # Historical and mode scores are used raw (no extra smoothing)
    h_score = h_raw
    m_score = m_raw

    # --- Weights ---
    wT = float(weights.get("topological", 0.30))
    wP = float(weights.get("physical", 0.30))
    wH = float(weights.get("historical", 0.25))
    wM = float(weights.get("mode", 0.15))

    # Normalise weights (defensive)
    total_w = wT + wP + wH + wM
    if total_w > 0:
        wT, wP, wH, wM = wT / total_w, wP / total_w, wH / total_w, wM / total_w

    # --- Multiplicative concrescence product ---
    concrescence = (
        _safe_pow(t_smooth, wT)
        * _safe_pow(p_smooth, wP)
        * _safe_pow(h_score, wH)
        * _safe_pow(m_score, wM)
    )
    concrescence = max(0.0, min(1.0, concrescence))

    # --- Strain ---
    base_strain = 1.0 - concrescence
    strain = min(1.0, base_strain + criticality_boost)

    # --- Rupture tendency ---
    delta_s = _delta_strain(history_store, region_id, strain)
    crit_bias = float(criticality_boost)   # already encodes region criticality
    rupture_input = (
        rp["a"] * strain
        + rp["b"] * max(0.0, delta_s)   # only rising strain contributes
        + rp["c"] * crit_bias
    )
    rupture_tendency = _sigmoid(6.0 * (rupture_input - 0.5))

    # --- Diagnostics ---
    diagnostics = {
        "t_raw": round(t_raw, 4),
        "p_raw": round(p_raw, 4),
        "h_raw": round(h_raw, 4),
        "m_raw": round(m_raw, 4),
        "t_smooth": round(t_smooth, 4),
        "p_smooth": round(p_smooth, 4),
        "t_history_len": len(t_hist),
        "p_history_len": len(p_hist),
        "delta_strain": round(delta_s, 4),
        "gamma": gamma,
        "criticality_boost": round(criticality_boost, 4),
    }

    return ConcrescenceResult(
        region_id=region_id,
        concrescence=round(concrescence, 6),
        strain=round(strain, 6),
        rupture_tendency=round(rupture_tendency, 6),
        components={
            "topological": round(t_smooth, 4),
            "physical": round(p_smooth, 4),
            "historical": round(h_score, 4),
            "mode": round(m_score, 4),
        },
        weights={
            "topological": round(wT, 4),
            "physical": round(wP, 4),
            "historical": round(wH, 4),
            "mode": round(wM, 4),
        },
        criticality_boost=round(criticality_boost, 4),
        diagnostics=diagnostics,
    )
