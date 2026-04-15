"""
fusion/classifier.py — Structura Sentinel
Region-level label assignment from coherence scores and memory-weighted strain.

The classifier converts numeric scores into named structural judgement labels.
These labels are the vocabulary used by the explanation engine and audit layer.

Label assignment is threshold-based and deterministic — the same scores must
always produce the same labels. This is intentional: labels are auditable claims,
not probabilistic inferences.

New labels introduced here
--------------------------
    SJ_TopologicalIncoherence   topological_score below warning threshold
    SJ_PhysicalIncoherence      physical_score below warning threshold
    SJ_TemporalPhaseBreak       historical_score below warning threshold
    SJ_ModeViolation            mode_score below warning threshold
    SJ_AccumulatingStrain       memory_weighted_strain above warning threshold
    SJ_ConcrescenceFailure      process_coherence (concrescence) below warning threshold
    SJ_RuptureTendency          strain above critical threshold

These extend the existing SJ_* vocabulary from structural_analysis.py rather
than replacing it. During Phase 1, both vocabularies coexist.

Public API
----------
    classify_region(region_state, thresholds) -> List[str]
    default_thresholds()                      -> dict
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Optional

if TYPE_CHECKING:
    from domain.region_state import RegionState


# ---------------------------------------------------------------------------
# Default thresholds
# ---------------------------------------------------------------------------
# All score thresholds: below this value the label fires.
# Strain threshold: above this value the accumulating-strain label fires.

_DEFAULT_THRESHOLDS: Dict[str, float] = {
    "topological_warning":  0.70,   # below → SJ_TopologicalIncoherence
    "topological_alert":    0.50,   # below → also flag as critical topology loss

    "physical_warning":     0.70,   # below → SJ_PhysicalIncoherence
    "historical_warning":   0.65,   # below → SJ_TemporalPhaseBreak
    "mode_warning":         0.60,   # below → SJ_ModeViolation

    "mem_strain_warning":   0.45,   # above → SJ_AccumulatingStrain_Sustained
    "mem_strain_alert":     0.75,   # (legacy alias, kept for compatibility)

    "concrescence_warning": 0.65,   # below → SJ_ConcrescenceFailure
    "strain_warning":       0.35,   # above → SJ_AccumulatingStrain (early)
    "strain_critical":      0.60,   # above → SJ_RuptureTendency
}


def default_thresholds() -> Dict[str, float]:
    """Return a copy of the default classifier thresholds."""
    return dict(_DEFAULT_THRESHOLDS)


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

def classify_region(
    region_state: "RegionState",
    thresholds: Optional[Dict[str, float]] = None,
) -> List[str]:
    """
    Assign structural judgement labels to a region based on its coherence scores.

    Labels are additive: all conditions that trigger simultaneously are returned.
    The list is ordered from most fundamental (topological) to most derived (memory).

    Args:
        region_state: RegionState with scores populated by the coherence layers.
        thresholds:   optional dict of threshold overrides; defaults to
                      _DEFAULT_THRESHOLDS.

    Returns:
        List of SJ_* label strings. Empty list = no anomaly detected.
    """
    t = thresholds or _DEFAULT_THRESHOLDS
    labels: List[str] = []

    topo = region_state.topological_score
    if topo is not None:
        if topo < t.get("topological_alert", 0.35):
            labels.append("SJ_TopologicalIncoherence_Critical")
        elif topo < t.get("topological_warning", 0.60):
            labels.append("SJ_TopologicalIncoherence")

    phys = region_state.physical_score
    if phys is not None and phys < t.get("physical_warning", 0.60):
        labels.append("SJ_PhysicalIncoherence")

    hist = region_state.historical_score
    if hist is not None and hist < t.get("historical_warning", 0.60):
        labels.append("SJ_TemporalPhaseBreak")

    mode = region_state.mode_score
    if mode is not None and mode < t.get("mode_warning", 0.70):
        labels.append("SJ_ModeViolation")

    mws = region_state.memory_weighted_strain
    if mws is not None:
        if mws > t.get("mem_strain_warning", 0.45):
            labels.append("SJ_AccumulatingStrain_Sustained")

    # Concrescence failure — fires on raw process_coherence regardless of channel
    pc = region_state.process_coherence
    if pc is not None and pc < t.get("concrescence_warning", 0.65):
        labels.append("SJ_ConcrescenceFailure")

    # Rupture tendency — fires on strain threshold
    strain = region_state.strain
    if strain is not None:
        if strain > t.get("strain_critical", 0.60):
            labels.append("SJ_RuptureTendency")
        elif strain > t.get("strain_warning", 0.35):
            labels.append("SJ_AccumulatingStrain")

    return labels
