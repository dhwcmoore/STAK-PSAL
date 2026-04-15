"""
fusion/process_coherence.py — Structura Sentinel
Process coherence: weighted combination of the four coherence family scores.

This is the canonical aggregation formula. It is separate from FusionEngine
so that the weights, formula, and resulting strain value are independently
testable and auditable.

Process coherence (pc) is the primary output:
    pc ∈ [0, 1], higher = more coherent, healthier process state.

Strain is its complement:
    strain = 1 - pc, higher = more strained, closer to failure.

Public API
----------
    compute_process_coherence(scores, weights) -> dict
    default_weights()                          -> dict
"""

from __future__ import annotations

from typing import Dict, Optional


# ---------------------------------------------------------------------------
# Default weights
# ---------------------------------------------------------------------------

_DEFAULT_WEIGHTS: Dict[str, float] = {
    "topological": 0.40,
    "physical":    0.25,
    "historical":  0.20,
    "mode":        0.15,
}


def default_weights() -> Dict[str, float]:
    """Return a copy of the default coherence family weights."""
    return dict(_DEFAULT_WEIGHTS)


# ---------------------------------------------------------------------------
# Core formula
# ---------------------------------------------------------------------------

def compute_process_coherence(
    scores: Dict[str, float],
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """
    Compute process coherence and strain from the four coherence family scores.

    Formula:
        pc = Σ (weight_i * score_i)   for i in {topological, physical, historical, mode}

    Weights are normalised to sum to 1.0 before application, so passing
    partial or re-scaled weights is safe.

    Args:
        scores:  dict with keys "topological", "physical", "historical", "mode".
                 Values must be in [0, 1] (higher = more coherent).
                 Missing keys are treated as score = 1.0 (neutral, not penalised).
        weights: optional dict with same keys; defaults to _DEFAULT_WEIGHTS.
                 Values are relative weights (need not sum to 1.0).

    Returns:
        {
            "process_coherence": float in [0, 1],
            "strain":            float in [0, 1],
        }
    """
    weights = weights or _DEFAULT_WEIGHTS

    # Normalise weights
    total_weight = sum(weights.values())
    if total_weight <= 0.0:
        return {"process_coherence": 1.0, "strain": 0.0}
    norm = {k: v / total_weight for k, v in weights.items()}

    # Weighted sum; missing scores default to neutral (1.0)
    families = ("topological", "physical", "historical", "mode")
    pc = sum(norm.get(f, 0.0) * scores.get(f, 1.0) for f in families)
    pc = max(0.0, min(1.0, pc))

    return {
        "process_coherence": round(pc, 6),
        "strain":            round(1.0 - pc, 6),
    }
