"""
tests/test_global_concrescence.py

Tests for fusion/global_concrescence.py.
Validates weighted mean, min-link, topological invariant, dominant failure
channel, coupled collapse pairs, propagation risks, and edge cases.
"""

import sys
import math
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from domain.concrescence_result import ConcrescenceResult
from domain.region_graph import RegionGraph, build_scotford_region_graph, MATERIAL_FLOW, PRESSURE_COUPLE
from fusion.global_concrescence import (
    compute_global_concrescence,
    _dominant_failure_channel,
    _coupled_collapse_pairs,
    _topological_invariant,
    _find_critical_path,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_cr(region_id, c, components=None):
    strain = 1.0 - c
    comps = components or {"topological": c, "physical": c, "historical": c, "mode": c}
    return ConcrescenceResult(
        region_id=region_id,
        concrescence=c,
        strain=strain,
        rupture_tendency=0.0,
        components=comps,
        weights={"topological": 0.30, "physical": 0.30, "historical": 0.25, "mode": 0.15},
        criticality_boost=0.0,
        diagnostics={},
    )


def _empty_graph():
    return RegionGraph()


def _linear_graph(nodes):
    """A → B → C ... (directed chain)."""
    g = RegionGraph()
    for i in range(len(nodes) - 1):
        g.add_edge(nodes[i], nodes[i+1], MATERIAL_FLOW, weight=0.8, directed=True)
    return g


# ---------------------------------------------------------------------------
# A. Criticality-weighted mean
# ---------------------------------------------------------------------------

def test_weighted_mean_exact():
    """Hand-computable: 3 regions with known weights."""
    results = {
        "R1": _make_cr("R1", 0.8),
        "R2": _make_cr("R2", 0.6),
        "R3": _make_cr("R3", 0.9),
    }
    crit = {"R1": 1.0, "R2": 2.0, "R3": 1.0}
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g, crit)
    # expected = (1*0.8 + 2*0.6 + 1*0.9) / (1+2+1) = (0.8+1.2+0.9)/4 = 2.9/4 = 0.725
    assert abs(global_r.network_concrescence - 0.725) < 0.001


def test_uniform_criticality_equals_simple_mean():
    results = {
        "R1": _make_cr("R1", 0.7),
        "R2": _make_cr("R2", 0.9),
    }
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g, {"R1": 1.0, "R2": 1.0})
    assert abs(global_r.network_concrescence - 0.8) < 0.001


# ---------------------------------------------------------------------------
# B. Min-link is exact
# ---------------------------------------------------------------------------

def test_min_link_exact():
    results = {
        "R1": _make_cr("R1", 0.9),
        "R2": _make_cr("R2", 0.4),   # weakest
        "R3": _make_cr("R3", 0.7),
    }
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g)
    assert abs(global_r.min_link_concrescence - 0.4) < 1e-6
    assert global_r.weakest_region == "R2"


def test_min_link_leq_network_concrescence():
    results = {f"R{i}": _make_cr(f"R{i}", 0.5 + i * 0.1) for i in range(5)}
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g)
    assert global_r.min_link_concrescence <= global_r.network_concrescence + 1e-9


# ---------------------------------------------------------------------------
# C. Topological invariant collapses on weak critical path
# ---------------------------------------------------------------------------

def test_topological_invariant_collapses_on_weak_link():
    """Path: R1(C=0.9) → R2(C=0.1) → R3(C=0.9). Product ≈ 0.081."""
    results = {
        "R1": _make_cr("R1", 0.9),
        "R2": _make_cr("R2", 0.1),   # weak link on path
        "R3": _make_cr("R3", 0.9),
    }
    g = _linear_graph(["R1", "R2", "R3"])
    crit = {"R1": 1.0, "R2": 0.8, "R3": 0.5}
    global_r = compute_global_concrescence(results, g, crit)
    expected_invariant = 0.9 * 0.1 * 0.9   # = 0.081
    assert abs(global_r.topological_invariant - expected_invariant) < 0.01


def test_topological_invariant_leq_network_concrescence_usually():
    """
    The path product is ≤ network mean unless only one region is on the path.
    """
    results = {
        "R1": _make_cr("R1", 0.8),
        "R2": _make_cr("R2", 0.7),
        "R3": _make_cr("R3", 0.9),
    }
    g = _linear_graph(["R1", "R2", "R3"])
    global_r = compute_global_concrescence(results, g)
    # Path product 0.8*0.7*0.9 = 0.504; mean ~0.8 → invariant should be < mean
    assert global_r.topological_invariant <= global_r.network_concrescence + 1e-6


def test_topological_invariant_with_scotford_graph():
    """Smoke test: Scotford graph + results does not error and stays in [0,1]."""
    regions = [
        "HC01-FeedLoop", "HC01-HighPressure", "HC01-RecycleLoop",
        "HC01-Containment", "HT01-FeedLoop",
    ]
    results = {r: _make_cr(r, 0.75) for r in regions}
    g = build_scotford_region_graph()
    crit = {r: 0.9 for r in regions}
    global_r = compute_global_concrescence(results, g, crit)
    assert 0.0 <= global_r.topological_invariant <= 1.0


# ---------------------------------------------------------------------------
# D. Dominant failure channel
# ---------------------------------------------------------------------------

def test_dominant_topological_when_T_worst():
    results = {
        "R1": _make_cr("R1", 0.9, components={"topological": 0.3, "physical": 0.9, "historical": 0.9, "mode": 0.9}),
        "R2": _make_cr("R2", 0.9, components={"topological": 0.4, "physical": 0.9, "historical": 0.9, "mode": 0.9}),
    }
    dom = _dominant_failure_channel(results)
    assert dom == "topological"


def test_dominant_physical_when_P_worst():
    results = {
        "R1": _make_cr("R1", 0.9, components={"topological": 0.9, "physical": 0.2, "historical": 0.9, "mode": 0.9}),
    }
    dom = _dominant_failure_channel(results)
    assert dom == "physical"


def test_dominant_mode_when_M_worst():
    results = {
        "R1": _make_cr("R1", 0.9, components={"topological": 0.9, "physical": 0.9, "historical": 0.9, "mode": 0.1}),
    }
    dom = _dominant_failure_channel(results)
    assert dom == "mode"


def test_dominant_from_global_result():
    results = {
        "R1": _make_cr("R1", 0.9, components={"topological": 0.5, "physical": 0.9, "historical": 0.9, "mode": 0.9}),
    }
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g)
    assert global_r.dominant_failure_channel == "topological"


# ---------------------------------------------------------------------------
# E. Coupled collapse pairs
# ---------------------------------------------------------------------------

def test_coupled_pair_detected():
    """Two strained AND strongly coupled regions must appear."""
    results = {
        "R1": _make_cr("R1", 0.5),   # strain = 0.5 > 0.35
        "R2": _make_cr("R2", 0.4),   # strain = 0.6 > 0.35
    }
    g = RegionGraph()
    g.add_edge("R1", "R2", MATERIAL_FLOW, weight=0.8, directed=True)
    global_r = compute_global_concrescence(results, g,
                                            coupled_strain_threshold=0.35,
                                            coupled_coupling_threshold=0.50)
    pairs = global_r.coupled_collapse_pairs
    assert len(pairs) >= 1
    flat = [set(p) for p in pairs]
    assert {"R1", "R2"} in flat


def test_strained_but_weakly_coupled_not_a_pair():
    results = {
        "R1": _make_cr("R1", 0.5),
        "R2": _make_cr("R2", 0.4),
    }
    g = RegionGraph()
    g.add_edge("R1", "R2", MATERIAL_FLOW, weight=0.2, directed=True)   # weak coupling
    global_r = compute_global_concrescence(results, g,
                                            coupled_strain_threshold=0.35,
                                            coupled_coupling_threshold=0.50)
    assert len(global_r.coupled_collapse_pairs) == 0


def test_strongly_coupled_but_healthy_not_a_pair():
    results = {
        "R1": _make_cr("R1", 0.95),  # healthy
        "R2": _make_cr("R2", 0.90),  # healthy
    }
    g = RegionGraph()
    g.add_edge("R1", "R2", PRESSURE_COUPLE, weight=1.0, directed=True)
    global_r = compute_global_concrescence(results, g)
    assert len(global_r.coupled_collapse_pairs) == 0


def test_coupled_pairs_no_duplicates():
    """(R1, R2) and (R2, R1) must not both appear."""
    results = {
        "R1": _make_cr("R1", 0.4),
        "R2": _make_cr("R2", 0.3),
    }
    g = RegionGraph()
    g.add_edge("R1", "R2", MATERIAL_FLOW, weight=0.9, directed=False)
    global_r = compute_global_concrescence(results, g)
    pair_sets = [frozenset(p) for p in global_r.coupled_collapse_pairs]
    assert len(pair_sets) == len(set(pair_sets)), "Duplicate coupled pairs detected"


# ---------------------------------------------------------------------------
# F. Propagation risks map
# ---------------------------------------------------------------------------

def test_all_regions_have_propagation_risk_entry():
    results = {
        "R1": _make_cr("R1", 0.8),
        "R2": _make_cr("R2", 0.7),
    }
    g = _linear_graph(["R1", "R2"])
    global_r = compute_global_concrescence(results, g)
    for rid in results:
        assert rid in global_r.propagation_risks


def test_no_upstream_means_zero_propagation():
    results = {"LEAF": _make_cr("LEAF", 0.9)}
    g = RegionGraph()
    g.add_node("LEAF")
    global_r = compute_global_concrescence(results, g)
    assert global_r.propagation_risks.get("LEAF", 0) == 0.0


# ---------------------------------------------------------------------------
# G. Edge cases
# ---------------------------------------------------------------------------

def test_single_region_graph():
    results = {"R1": _make_cr("R1", 0.8)}
    g = RegionGraph()
    global_r = compute_global_concrescence(results, g)
    assert abs(global_r.network_concrescence - 0.8) < 1e-6
    assert abs(global_r.min_link_concrescence - 0.8) < 1e-6


def test_empty_results():
    g = _empty_graph()
    global_r = compute_global_concrescence({}, g)
    assert global_r.network_concrescence == 1.0
    assert global_r.global_strain == 0.0


def test_all_zero_concrescence():
    results = {f"R{i}": _make_cr(f"R{i}", 0.0) for i in range(3)}
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g)
    assert global_r.network_concrescence < 0.01
    assert global_r.global_strain > 0.99


def test_all_perfect_concrescence():
    results = {f"R{i}": _make_cr(f"R{i}", 1.0) for i in range(3)}
    g = _empty_graph()
    global_r = compute_global_concrescence(results, g)
    assert global_r.network_concrescence > 0.99
    assert global_r.global_strain < 0.01


# ---------------------------------------------------------------------------
# H. Serialisation
# ---------------------------------------------------------------------------

def test_to_dict_serialisable():
    import json
    results = {r: _make_cr(r, 0.75) for r in
               ["HC01-FeedLoop", "HC01-HighPressure", "HC01-Containment"]}
    g = build_scotford_region_graph()
    global_r = compute_global_concrescence(results, g)
    d = global_r.to_dict()
    json.dumps(d)   # must not raise
    assert "network_concrescence" in d
    assert "topological_invariant" in d
    assert "coupled_collapse_pairs" in d
