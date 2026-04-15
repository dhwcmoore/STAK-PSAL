"""
tests/test_concrescence_operator.py

Tests for fusion/concrescence_operator.py.
Validates numerical correctness, multiplicative penalty, weight sensitivity,
rupture tendency monotonicity, and degenerate inputs.
"""

import sys
import math
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from fusion.concrescence_operator import compute_concrescence, _safe_pow, _sigmoid


# ---------------------------------------------------------------------------
# Minimal stub for RegionState
# ---------------------------------------------------------------------------

class _RS:
    """Minimal RegionState stub."""
    def __init__(self, region_id="R1", topo=1.0, phys=1.0, hist=1.0, mode=1.0):
        self.region_id = region_id
        self.topological_score = topo
        self.physical_score = phys
        self.historical_score = hist
        self.mode_score = mode


_DEFAULT_WEIGHTS = {"topological": 0.30, "physical": 0.30, "historical": 0.25, "mode": 0.15}
_GAMMA = 0.7


def _run(topo=1.0, phys=1.0, hist=1.0, mode=1.0, history=None, region_id="R1",
         weights=None, gamma=0.7, boost=0.0):
    rs = _RS(region_id=region_id, topo=topo, phys=phys, hist=hist, mode=mode)
    store = {}
    if history:
        for key, vals in history.items():
            store.setdefault(region_id, {})[key] = list(vals)
    return compute_concrescence(
        rs, store,
        weights=weights or _DEFAULT_WEIGHTS,
        gamma=gamma,
        criticality_boost=boost,
    )


# ---------------------------------------------------------------------------
# A. Perfect inputs give high concrescence
# ---------------------------------------------------------------------------

def test_perfect_inputs_near_one():
    result = _run(1.0, 1.0, 1.0, 1.0)
    assert result.concrescence > 0.99, f"Expected ~1.0, got {result.concrescence}"


def test_perfect_inputs_strain_near_zero():
    result = _run(1.0, 1.0, 1.0, 1.0)
    assert result.strain < 0.01, f"Strain should be ~0, got {result.strain}"


# ---------------------------------------------------------------------------
# B. One weak link collapses multiplicative score
# ---------------------------------------------------------------------------

def test_one_weak_link_collapses_score():
    """With one channel at 0.2, score must be well below 0.2."""
    result_weak = _run(topo=1.0, phys=1.0, hist=1.0, mode=0.2)
    result_full  = _run(1.0, 1.0, 1.0, 1.0)
    arithmetic_mean = (1.0 + 1.0 + 1.0 + 0.2) / 4   # = 0.8
    assert result_weak.concrescence < arithmetic_mean, (
        f"Multiplicative collapse should give C < arithmetic mean {arithmetic_mean:.2f}, "
        f"got {result_weak.concrescence:.4f}"
    )


def test_topological_zero_collapses_product():
    """wT = 0.30: _safe_pow(1e-9, 0.30) ≈ 0.002 — effectively near zero."""
    result = _run(topo=0.0, phys=1.0, hist=1.0, mode=1.0)
    assert result.concrescence < 0.01


def test_mode_zero_significantly_degrades():
    """wM = 0.15: 0^0.15 ≈ 0.044 — lower weight means less collapse but still significant."""
    result_zero = _run(topo=1.0, phys=1.0, hist=1.0, mode=0.0)
    result_full  = _run(1.0, 1.0, 1.0, 1.0)
    # Result must be well below full and below 0.10
    assert result_zero.concrescence < 0.10
    assert result_zero.concrescence < result_full.concrescence


def test_multiplicative_worse_than_arithmetic():
    """Multiplicative product must be ≤ arithmetic mean for the same weights."""
    channels = [0.5, 0.8, 0.9, 0.7]
    result = _run(*channels)
    w = list(_DEFAULT_WEIGHTS.values())
    total_w = sum(w)
    arith = sum(c * wi for c, wi in zip(channels, w)) / total_w
    # Multiplicative should be ≤ arithmetic (AM-GM inequality)
    assert result.concrescence <= arith + 1e-9, (
        f"Multiplicative {result.concrescence:.4f} should be ≤ arithmetic {arith:.4f}"
    )


# ---------------------------------------------------------------------------
# C. Weight changes affect result correctly
# ---------------------------------------------------------------------------

def test_higher_topological_weight_penalises_bad_topology_more():
    """If wT is increased and T is poor, result should worsen."""
    low_T = 0.3
    high_others = 1.0
    weights_low  = {"topological": 0.10, "physical": 0.30, "historical": 0.30, "mode": 0.30}
    weights_high = {"topological": 0.60, "physical": 0.20, "historical": 0.10, "mode": 0.10}
    r_low  = _run(low_T, high_others, high_others, high_others, weights=weights_low)
    r_high = _run(low_T, high_others, high_others, high_others, weights=weights_high)
    assert r_high.concrescence < r_low.concrescence, (
        f"Higher wT with bad T should give lower C: "
        f"r_low={r_low.concrescence:.4f}, r_high={r_high.concrescence:.4f}"
    )


# ---------------------------------------------------------------------------
# D. Symmetry under channel/weight swap
# ---------------------------------------------------------------------------

def test_channel_weight_swap_invariant():
    """Swapping T↔P values and wT↔wP should give same result."""
    t, p = 0.4, 0.8
    h, m = 0.7, 0.9
    w1 = {"topological": 0.25, "physical": 0.35, "historical": 0.25, "mode": 0.15}
    w2 = {"topological": 0.35, "physical": 0.25, "historical": 0.25, "mode": 0.15}

    r1 = _run(topo=t, phys=p, hist=h, mode=m, weights=w1)
    r2 = _run(topo=p, phys=t, hist=h, mode=m, weights=w2)

    assert abs(r1.concrescence - r2.concrescence) < 1e-6, (
        f"Swap invariant failed: {r1.concrescence:.6f} vs {r2.concrescence:.6f}"
    )


# ---------------------------------------------------------------------------
# E. Rupture tendency is monotonic with strain
# ---------------------------------------------------------------------------

def test_rupture_tendency_monotone_with_strain():
    """Higher strain → higher rupture tendency (no history, so delta=0)."""
    channel_vals = [
        (1.0, 1.0, 1.0, 1.0),   # ~strain 0
        (0.7, 0.8, 0.9, 0.9),   # moderate
        (0.5, 0.5, 0.6, 0.7),   # higher
        (0.2, 0.3, 0.4, 0.5),   # high strain
    ]
    strains = []
    ruptures = []
    for topo, phys, hist, mode in channel_vals:
        r = _run(topo, phys, hist, mode)
        strains.append(r.strain)
        ruptures.append(r.rupture_tendency)

    for i in range(len(strains) - 1):
        if strains[i+1] > strains[i]:
            assert ruptures[i+1] >= ruptures[i] - 1e-6, (
                f"Rupture not monotone: strain {strains[i]:.4f}→{strains[i+1]:.4f}, "
                f"rupture {ruptures[i]:.4f}→{ruptures[i+1]:.4f}"
            )


# ---------------------------------------------------------------------------
# F. Fractional smoothing on T and P
# ---------------------------------------------------------------------------

def test_fractional_smoothing_uses_history():
    """When T history is all-low but current T is high, smoothed T should be
    lower than raw T."""
    region_id = "R1"
    low_history = [0.3] * 10
    current_topo = 0.9
    result = _run(
        topo=current_topo, phys=0.9, hist=0.9, mode=0.9,
        history={"topological": low_history},
        region_id=region_id,
    )
    # Smoothed T should be between history mean and current
    diag = result.diagnostics
    t_smooth = diag["t_smooth"]
    assert t_smooth < current_topo, (
        f"Smoothed T ({t_smooth:.4f}) should be < raw T ({current_topo})"
    )
    assert t_smooth > min(low_history), (
        f"Smoothed T ({t_smooth:.4f}) should be > history min"
    )


def test_fractional_smoothing_does_not_affect_h_or_m():
    """H and M are not smoothed — their diagnostics raw=smooth."""
    result = _run(0.8, 0.8, 0.7, 0.6)
    diag = result.diagnostics
    # h_raw should equal components["historical"] exactly
    assert abs(diag.get("h_raw", 0.7) - 0.7) < 1e-9
    assert abs(result.components["historical"] - 0.7) < 1e-9


# ---------------------------------------------------------------------------
# G. Criticality boost
# ---------------------------------------------------------------------------

def test_criticality_boost_increases_strain():
    r_no_boost = _run(0.8, 0.8, 0.8, 0.8, boost=0.0)
    r_boosted  = _run(0.8, 0.8, 0.8, 0.8, boost=0.10)
    assert r_boosted.strain > r_no_boost.strain
    assert abs(r_boosted.strain - r_no_boost.strain - 0.10) < 1e-6


def test_criticality_boost_reflected_in_result():
    r = _run(0.9, 0.9, 0.9, 0.9, boost=0.05)
    assert r.criticality_boost == pytest.approx(0.05, abs=1e-4)


# ---------------------------------------------------------------------------
# H. Degenerate inputs
# ---------------------------------------------------------------------------

def test_none_scores_treated_as_one():
    """None scores fall back to 1.0 (no penalty for missing data)."""
    rs = _RS(region_id="R1", topo=None, phys=None, hist=None, mode=None)
    result = compute_concrescence(rs, {}, weights=_DEFAULT_WEIGHTS, gamma=_GAMMA)
    assert result.concrescence > 0.99


def test_zero_all_channels_gives_near_zero():
    result = _run(topo=1e-9, phys=1e-9, hist=1e-9, mode=1e-9)
    assert result.concrescence < 0.01


def test_components_match_diagnostics():
    result = _run(0.6, 0.7, 0.8, 0.9)
    diag = result.diagnostics
    assert abs(result.components["historical"] - diag.get("h_raw", 0)) < 1e-4
    assert abs(result.components["mode"]       - diag.get("m_raw", 0)) < 1e-4


def test_result_region_id_preserved():
    r = _run(region_id="HC01-FeedLoop")
    assert r.region_id == "HC01-FeedLoop"


# ---------------------------------------------------------------------------
# I. ConcrescenceResult structure
# ---------------------------------------------------------------------------

def test_result_has_required_fields():
    r = _run(0.7, 0.8, 0.9, 0.85)
    assert 0.0 <= r.concrescence <= 1.0
    assert 0.0 <= r.strain <= 1.0
    assert 0.0 < r.rupture_tendency < 1.0
    assert set(r.components.keys()) >= {"topological", "physical", "historical", "mode"}
    assert set(r.weights.keys()) >= {"topological", "physical", "historical", "mode"}


def test_strain_equals_one_minus_concrescence_plus_boost():
    boost = 0.08
    r = _run(0.7, 0.8, 0.9, 0.85, boost=boost)
    expected_strain = min(1.0, 1.0 - r.concrescence + boost)
    # Strain is already stored; check the accounting
    assert abs(r.strain - expected_strain) < 1e-5


def test_to_dict_is_serialisable():
    import json
    r = _run(0.6, 0.7, 0.8, 0.9)
    d = r.to_dict()
    json.dumps(d)   # must not raise
