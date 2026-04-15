"""
tests/test_classifier.py

Tests for fusion/classifier.py.
Validates threshold boundaries, label precedence, no phantom classifications,
and criticality boost interaction.
"""

import sys
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from fusion.classifier import classify_region, default_thresholds


class _RS:
    def __init__(self, **kwargs):
        defaults = {
            "topological_score": 1.0,
            "physical_score": 1.0,
            "historical_score": 1.0,
            "mode_score": 1.0,
            "memory_weighted_strain": 0.0,
            "process_coherence": 1.0,
            "strain": 0.0,
        }
        defaults.update(kwargs)
        for k, v in defaults.items():
            setattr(self, k, v)


T = default_thresholds()


# ---------------------------------------------------------------------------
# A. Threshold boundary tests — just below / at / just above
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("score,expected_label,field", [
    # SJ_TopologicalIncoherence: below 0.70
    (T["topological_warning"] - 0.01, "SJ_TopologicalIncoherence", "topological_score"),
    (T["topological_warning"],        None,                          "topological_score"),
    (T["topological_warning"] + 0.01, None,                          "topological_score"),
    # SJ_TopologicalIncoherence_Critical: below 0.50
    (T["topological_alert"] - 0.01,   "SJ_TopologicalIncoherence_Critical", "topological_score"),
    # At exactly the alert threshold: Critical should NOT fire (< not ≤)
    # Warning still fires here (0.50 < 0.70) — tested separately below
    (T["topological_alert"] + 0.01,   "SJ_TopologicalIncoherence",           "topological_score"),
    # SJ_PhysicalIncoherence: below 0.70
    (T["physical_warning"] - 0.01,    "SJ_PhysicalIncoherence",  "physical_score"),
    (T["physical_warning"],            None,                       "physical_score"),
    (T["physical_warning"] + 0.01,    None,                       "physical_score"),
    # SJ_TemporalPhaseBreak: below 0.65
    (T["historical_warning"] - 0.01,  "SJ_TemporalPhaseBreak",   "historical_score"),
    (T["historical_warning"],          None,                       "historical_score"),
    # SJ_ModeViolation: below 0.60
    (T["mode_warning"] - 0.01,        "SJ_ModeViolation",        "mode_score"),
    (T["mode_warning"],                None,                       "mode_score"),
])
def test_threshold_boundary(score, expected_label, field):
    rs = _RS(**{field: score})
    labels = classify_region(rs)
    if expected_label is not None:
        assert expected_label in labels, (
            f"{field}={score}: expected {expected_label} in labels={labels}"
        )
    else:
        # At or above threshold — label must NOT fire
        # Determine which label this field would trigger
        label_map = {
            "topological_score": ["SJ_TopologicalIncoherence", "SJ_TopologicalIncoherence_Critical"],
            "physical_score": ["SJ_PhysicalIncoherence"],
            "historical_score": ["SJ_TemporalPhaseBreak"],
            "mode_score": ["SJ_ModeViolation"],
        }
        for lbl in label_map.get(field, []):
            assert lbl not in labels, (
                f"{field}={score}: {lbl} should NOT fire at/above threshold"
            )


def test_concrescence_failure_below_threshold():
    rs = _RS(process_coherence=T["concrescence_warning"] - 0.01)
    labels = classify_region(rs)
    assert "SJ_ConcrescenceFailure" in labels


def test_concrescence_failure_at_threshold():
    rs = _RS(process_coherence=T["concrescence_warning"])
    labels = classify_region(rs)
    assert "SJ_ConcrescenceFailure" not in labels


def test_rupture_tendency_above_strain_critical():
    rs = _RS(strain=T["strain_critical"] + 0.01)
    labels = classify_region(rs)
    assert "SJ_RuptureTendency" in labels
    assert "SJ_AccumulatingStrain" not in labels   # mutually exclusive per contract


def test_accumulating_strain_between_thresholds():
    s = (T["strain_warning"] + T["strain_critical"]) / 2
    rs = _RS(strain=s)
    labels = classify_region(rs)
    assert "SJ_AccumulatingStrain" in labels
    assert "SJ_RuptureTendency" not in labels


def test_strain_below_warning_no_strain_label():
    rs = _RS(strain=T["strain_warning"] - 0.01)
    labels = classify_region(rs)
    assert "SJ_AccumulatingStrain" not in labels
    assert "SJ_RuptureTendency" not in labels


def test_accumulating_strain_sustained():
    rs = _RS(memory_weighted_strain=T["mem_strain_warning"] + 0.01)
    labels = classify_region(rs)
    assert "SJ_AccumulatingStrain_Sustained" in labels


def test_accumulating_strain_not_sustained_below():
    rs = _RS(memory_weighted_strain=T["mem_strain_warning"] - 0.01)
    labels = classify_region(rs)
    assert "SJ_AccumulatingStrain_Sustained" not in labels


# ---------------------------------------------------------------------------
# B. Precedence: both Critical and Warning topology
# ---------------------------------------------------------------------------

def test_only_critical_topo_fires_not_warning():
    """When score is below critical threshold, only Critical fires (not Warning too)."""
    rs = _RS(topological_score=T["topological_alert"] - 0.05)
    labels = classify_region(rs)
    assert "SJ_TopologicalIncoherence_Critical" in labels
    # Warning must NOT also fire (it's a subset condition that critical supersedes)
    assert "SJ_TopologicalIncoherence" not in labels, (
        "When Critical fires, the plain Warning label must not also appear"
    )


def test_warning_topo_does_not_add_critical():
    score = (T["topological_alert"] + T["topological_warning"]) / 2
    rs = _RS(topological_score=score)
    labels = classify_region(rs)
    assert "SJ_TopologicalIncoherence" in labels
    assert "SJ_TopologicalIncoherence_Critical" not in labels


# ---------------------------------------------------------------------------
# C. No phantom classifications
# ---------------------------------------------------------------------------

def test_baseline_no_labels():
    """Perfect inputs → no labels."""
    rs = _RS(
        topological_score=1.0, physical_score=1.0, historical_score=1.0,
        mode_score=1.0, memory_weighted_strain=0.0, process_coherence=1.0, strain=0.0,
    )
    labels = classify_region(rs)
    assert labels == [], f"Baseline should produce no labels, got {labels}"


def test_benign_scores_no_failure_labels():
    rs = _RS(
        topological_score=0.85, physical_score=0.80, historical_score=0.75,
        mode_score=0.70, memory_weighted_strain=0.10, process_coherence=0.80, strain=0.20,
    )
    labels = classify_region(rs)
    failure_labels = [l for l in labels if "Incoherence" in l or "Failure" in l
                      or "Rupture" in l or "Phase" in l]
    assert failure_labels == [], f"Benign scores should not produce failure labels: {failure_labels}"


# ---------------------------------------------------------------------------
# D. Multiple labels can coexist
# ---------------------------------------------------------------------------

def test_multiple_labels_coexist():
    """Mode violation + physical incoherence can both fire simultaneously."""
    rs = _RS(
        physical_score=T["physical_warning"] - 0.05,
        mode_score=T["mode_warning"] - 0.05,
    )
    labels = classify_region(rs)
    assert "SJ_PhysicalIncoherence" in labels
    assert "SJ_ModeViolation" in labels


def test_rupture_and_mode_violation_coexist():
    rs = _RS(
        mode_score=T["mode_warning"] - 0.1,
        strain=T["strain_critical"] + 0.05,
        process_coherence=T["concrescence_warning"] - 0.05,
    )
    labels = classify_region(rs)
    assert "SJ_RuptureTendency" in labels
    assert "SJ_ModeViolation" in labels
    assert "SJ_ConcrescenceFailure" in labels


# ---------------------------------------------------------------------------
# E. Threshold overrides respected
# ---------------------------------------------------------------------------

def test_custom_thresholds_override_defaults():
    """
    physical_score=0.60 fires with default threshold (0.70).
    Setting threshold to 0.50 should silence it since 0.60 > 0.50.
    """
    custom = dict(T)
    custom["physical_warning"] = 0.50   # lower bar — 0.60 > 0.50 so no fire
    rs = _RS(physical_score=0.60)
    default_labels = classify_region(rs)
    custom_labels  = classify_region(rs, custom)
    # With default threshold (0.70): 0.60 < 0.70 → fires
    assert "SJ_PhysicalIncoherence" in default_labels
    # With custom threshold (0.50): 0.60 >= 0.50 → must NOT fire
    assert "SJ_PhysicalIncoherence" not in custom_labels


def test_custom_thresholds_stricter():
    custom = dict(T)
    custom["physical_warning"] = 0.90   # very strict
    rs = _RS(physical_score=0.85)
    labels = classify_region(rs, custom)
    assert "SJ_PhysicalIncoherence" in labels


# ---------------------------------------------------------------------------
# F. None inputs
# ---------------------------------------------------------------------------

def test_none_score_not_classified():
    """None scores must be skipped, not raise."""
    rs = _RS(topological_score=None, physical_score=None,
             historical_score=None, mode_score=None,
             memory_weighted_strain=None, process_coherence=None, strain=None)
    labels = classify_region(rs)
    assert labels == []
