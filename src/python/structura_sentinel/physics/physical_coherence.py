"""
physics/physical_coherence.py — Structura Sentinel
Physical coherence layer: pressure-flow envelopes, ratio invariants,
and physically expected relation bands.

Relations are declared in the site profile JSON and evaluated here.
Profile provides: profile.get_physical_relations(region_id, mode)

Relation types
--------------
    range_check      Source value should lie within [lo, hi].
                     target=None. Residual = distance outside band / band_width.
    ratio_invariant  source/target ratio should lie within [lo, hi].
    directional      source > target (e.g. upstream pressure > downstream).

Public API
----------
    compute_physical_coherence(region_state, profile, context)
        -> {"score": float, "diagnostics": dict}
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from domain.region_state import RegionState


def compute_physical_coherence(
    region_state: "RegionState",
    profile: Any,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Compute a physical coherence score for a region.

    If profile is None or declares no relations for this region+mode,
    returns score=1.0 (no relations → no violations).

    Args:
        region_state: RegionState with node_values populated.
        profile:      ScotfordProfile (or any object with get_physical_relations).
                      May be None if called before profile integration (returns 1.0).
        context:      optional runtime context dict.

    Returns:
        {
            "score":       float in [0, 1] (higher = more physically coherent),
            "diagnostics": {
                "residuals":  list of per-relation dicts,
                "skipped":    list of relation_ids skipped due to missing node data,
                "status":     "active" | "no_relations" | "no_profile",
            }
        }
    """
    context = context or {}

    if profile is None:
        return {"score": 1.0, "diagnostics": {"residuals": [], "skipped": [], "status": "no_profile"}}

    try:
        relations = profile.get_physical_relations(region_state.region_id, region_state.mode)
    except Exception:
        return {"score": 1.0, "diagnostics": {"residuals": [], "skipped": [], "status": "no_profile"}}

    if not relations:
        return {"score": 1.0, "diagnostics": {"residuals": [], "skipped": [], "status": "no_relations"}}

    residuals: List[Dict[str, Any]] = []
    skipped: List[str] = []

    for rel in relations:
        src = region_state.node_values.get(rel["source"])
        if src is None:
            skipped.append(rel["relation_id"])
            continue

        target_key = rel.get("target")
        if target_key is None:
            # Single-variable relation (range_check)
            residual = _evaluate_relation(rel, src, None)
        else:
            tgt = region_state.node_values.get(target_key)
            if tgt is None:
                skipped.append(rel["relation_id"])
                continue
            residual = _evaluate_relation(rel, src, tgt)

        residuals.append({
            "relation_id": rel["relation_id"],
            "residual":    round(residual, 6),
            "weight":      rel.get("weight", 1.0),
            "description": rel.get("description", ""),
        })

    if not residuals:
        # All relations skipped due to missing data
        return {
            "score": 1.0,
            "diagnostics": {"residuals": [], "skipped": skipped, "status": "no_data"},
        }

    # Weighted average residual → score
    total_weight = sum(r["weight"] for r in residuals)
    if total_weight <= 0.0:
        return {"score": 1.0, "diagnostics": {"residuals": residuals, "skipped": skipped, "status": "active"}}

    weighted_residual = sum(r["residual"] * r["weight"] for r in residuals) / total_weight
    score = max(0.0, min(1.0, 1.0 - weighted_residual))

    return {
        "score": round(score, 6),
        "diagnostics": {
            "residuals": residuals,
            "skipped":   skipped,
            "status":    "active",
        },
    }


# ---------------------------------------------------------------------------
# Relation evaluators
# ---------------------------------------------------------------------------

def _evaluate_relation(
    relation: Dict[str, Any],
    source_value: float,
    target_value: Optional[float],
) -> float:
    """
    Evaluate a single physical relation and return a normalised residual in [0, 1].

    Returns 0.0 for no violation, 1.0 for maximum violation.
    """
    rel_type = relation.get("type", "range_check")

    if rel_type == "range_check":
        return _range_check(source_value, relation.get("lo", 0.0), relation.get("hi", float("inf")))

    if rel_type == "ratio_invariant":
        if target_value is None or target_value == 0.0:
            return 0.0  # cannot evaluate; treat as no violation
        return _ratio_invariant(source_value, target_value, relation.get("lo", 0.9), relation.get("hi", 1.1))

    if rel_type == "directional":
        if target_value is None:
            return 0.0
        return _directional(source_value, target_value)

    return 0.0


def _range_check(value: float, lo: float, hi: float) -> float:
    """
    Residual for a single-value range check.
    0.0 if value ∈ [lo, hi], proportional to distance outside otherwise.

    Normalised by band width so narrow and wide bands give comparable residuals.
    Clamped to [0, 1].
    """
    if lo <= value <= hi:
        return 0.0
    band_width = max(hi - lo, 1e-9)
    if value < lo:
        return min(1.0, (lo - value) / band_width)
    return min(1.0, (value - hi) / band_width)


def _ratio_invariant(source: float, target: float, lo: float, hi: float) -> float:
    """
    Residual for source/target ratio outside [lo, hi].
    0.0 if ratio ∈ [lo, hi], proportional to distance outside otherwise.
    """
    ratio = source / target
    if lo <= ratio <= hi:
        return 0.0
    band_width = max(hi - lo, 1e-9)
    if ratio < lo:
        return min(1.0, (lo - ratio) / band_width)
    return min(1.0, (ratio - hi) / band_width)


def _directional(source: float, target: float) -> float:
    """
    Residual when source ≤ target (violation of source > target invariant).
    Returns 0.0 if source > target, proportional to violation otherwise.
    """
    if source > target:
        return 0.0
    reference = max(abs(target), 1e-9)
    return min(1.0, (target - source) / reference)
