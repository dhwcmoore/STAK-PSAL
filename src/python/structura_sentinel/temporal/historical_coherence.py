"""
temporal/historical_coherence.py — Structura Sentinel
Historical coherence layer: monotonic stability and lag-fit detection.

Relations are declared in the site profile JSON and evaluated here.
Profile provides: profile.get_temporal_relations(region_id, mode)

A process can be physically within bounds while clearly trending toward a
violation — temporal coherence catches this before the boundary is crossed.

Relation types
--------------
    monotonic_stability
        Single-node history: the signal should not trend significantly in
        `direction` (decrease | increase | any).
        Residual = clamp(|rate| / threshold_rate, 0, 1)
        where rate = (last_value - first_value) / max(n-1, 1).

    lag_fit
        Two-node histories: target should respond to source changes within
        expected_lag_steps.  Stubbed for now — returns 0.0 residual.

Public API
----------
    compute_historical_coherence(region_state, history_store, profile, context)
        -> {"score": float, "diagnostics": dict}
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from domain.region_state import RegionState


def compute_historical_coherence(
    region_state: "RegionState",
    history_store: Dict[str, Any],
    profile: Any,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Compute a historical (temporal) coherence score for a region.

    If profile is None or declares no temporal relations, returns score=1.0.

    Args:
        region_state:   RegionState with node_histories populated.
        history_store:  per-region strain history (not directly used here;
                        passed for future cross-window temporal analysis).
        profile:        ScotfordProfile (or any object with get_temporal_relations).
                        May be None (returns 1.0).
        context:        optional runtime context dict.

    Returns:
        {
            "score":       float in [0, 1] (higher = more temporally coherent),
            "diagnostics": {
                "temporal_residuals": list of per-relation dicts,
                "skipped":            list of relation_ids skipped due to missing data,
                "status":             "active" | "no_relations" | "no_profile",
            }
        }
    """
    context = context or {}

    if profile is None:
        return {
            "score": 1.0,
            "diagnostics": {"temporal_residuals": [], "skipped": [], "status": "no_profile"},
        }

    try:
        relations = profile.get_temporal_relations(region_state.region_id, region_state.mode)
    except Exception:
        return {
            "score": 1.0,
            "diagnostics": {"temporal_residuals": [], "skipped": [], "status": "no_profile"},
        }

    if not relations:
        return {
            "score": 1.0,
            "diagnostics": {"temporal_residuals": [], "skipped": [], "status": "no_relations"},
        }

    residuals: List[Dict[str, Any]] = []
    skipped: List[str] = []

    for rel in relations:
        src_hist = region_state.node_histories.get(rel["source"], [])
        if not src_hist:
            skipped.append(rel["relation_id"])
            continue

        rel_type = rel.get("type", "monotonic_stability")

        if rel_type == "monotonic_stability":
            residual, detail = _evaluate_monotonic_stability(rel, src_hist)
        elif rel_type == "lag_fit":
            target_key = rel.get("target")
            tgt_hist = region_state.node_histories.get(target_key, []) if target_key else []
            if not tgt_hist:
                skipped.append(rel["relation_id"])
                continue
            residual, detail = _evaluate_lag_fit_stub(rel, src_hist, tgt_hist)
        else:
            skipped.append(rel["relation_id"])
            continue

        residuals.append({
            "relation_id": rel["relation_id"],
            "residual":    round(residual, 6),
            "weight":      rel.get("weight", 1.0),
            "description": rel.get("description", ""),
            "detail":      detail,
        })

    if not residuals:
        return {
            "score": 1.0,
            "diagnostics": {"temporal_residuals": [], "skipped": skipped, "status": "no_data"},
        }

    total_weight = sum(r["weight"] for r in residuals)
    if total_weight <= 0.0:
        return {
            "score": 1.0,
            "diagnostics": {"temporal_residuals": residuals, "skipped": skipped, "status": "active"},
        }

    weighted_residual = sum(r["residual"] * r["weight"] for r in residuals) / total_weight
    score = max(0.0, min(1.0, 1.0 - weighted_residual))

    return {
        "score": round(score, 6),
        "diagnostics": {
            "temporal_residuals": residuals,
            "skipped":            skipped,
            "status":             "active",
        },
    }


# ---------------------------------------------------------------------------
# Relation evaluators
# ---------------------------------------------------------------------------

def _evaluate_monotonic_stability(
    relation: Dict[str, Any],
    history: List[Tuple[str, float]],
) -> Tuple[float, Dict[str, Any]]:
    """
    Compute a residual for a monotonic-stability temporal relation.

    Rate = (last_value - first_value) / max(n - 1, 1)
      — positive rate means the signal is increasing
      — negative rate means the signal is decreasing

    Violation logic by direction:
      "decrease":  flags downward trends  (rate < 0,  residual ∝ |rate|)
      "increase":  flags upward trends    (rate > 0,  residual ∝ |rate|)
      "any":       flags any trend        (residual ∝ |rate|)

    Normalised by threshold_rate; clamped to [0, 1].
    """
    values = [v for _, v in history]
    n = len(values)

    if n < 2:
        return 0.0, {"note": "insufficient_history", "n": n}

    rate = (values[-1] - values[0]) / (n - 1)
    threshold_rate = max(relation.get("threshold_rate", 1.0), 1e-9)
    direction = relation.get("direction", "any")

    if direction == "decrease":
        violation_rate = max(0.0, -rate)       # only flag drops
    elif direction == "increase":
        violation_rate = max(0.0, rate)        # only flag rises
    else:  # "any"
        violation_rate = abs(rate)

    residual = min(1.0, violation_rate / threshold_rate)

    detail = {
        "first_value":      round(values[0], 4),
        "last_value":       round(values[-1], 4),
        "n_observations":   n,
        "rate_per_step":    round(rate, 4),
        "violation_rate":   round(violation_rate, 4),
        "threshold_rate":   threshold_rate,
        "direction":        direction,
    }
    return residual, detail


def _evaluate_lag_fit_stub(
    relation: Dict[str, Any],
    source_history: List[Tuple[str, float]],
    target_history: List[Tuple[str, float]],
) -> Tuple[float, Dict[str, Any]]:
    """
    Stub for lag-fit temporal relation evaluation.

    Phase 3 full implementation will cross-correlate source and target
    histories to find the actual lag and compare it to expected_lag_steps.

    Sprint 4: returns 0.0 residual (no violation assumed).
    """
    detail = {
        "note":              "lag_fit_stub_sprint4",
        "source_n":          len(source_history),
        "target_n":          len(target_history),
        "expected_lag_steps": relation.get("expected_lag_steps", 0),
    }
    return 0.0, detail
