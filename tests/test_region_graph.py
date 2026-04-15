"""
tests/test_region_graph.py

Tests for domain/region_graph.py.
Validates graph construction, BFS path-finding, DFS cycle detection,
propagation risk, and the Scotford factory.
"""

import sys
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from domain.region_graph import (
    RegionGraph,
    build_scotford_region_graph,
    MATERIAL_FLOW,
    PRESSURE_COUPLE,
    REDUNDANCY_LINK,
)


# ---------------------------------------------------------------------------
# A. Scotford graph construction
# ---------------------------------------------------------------------------

def test_scotford_graph_has_expected_nodes():
    g = build_scotford_region_graph()
    nodes = set(g.nodes)
    expected = {
        "HC01-FeedLoop",
        "HC01-HighPressure",
        "HC01-RecycleLoop",
        "HC01-Containment",
        "HT01-FeedLoop",
    }
    assert expected.issubset(nodes), f"Missing nodes: {expected - nodes}"


def test_scotford_feed_to_hp_edge():
    g = build_scotford_region_graph()
    assert g.is_coupled("HC01-FeedLoop", "HC01-HighPressure")
    w = g.coupling_weight("HC01-FeedLoop", "HC01-HighPressure")
    assert w >= 0.80, f"Expected weight ≥ 0.80, got {w}"


def test_scotford_hp_to_containment_edge():
    g = build_scotford_region_graph()
    assert g.is_coupled("HC01-HighPressure", "HC01-Containment")
    w = g.coupling_weight("HC01-HighPressure", "HC01-Containment")
    assert abs(w - 1.00) < 1e-9, f"Expected weight 1.0, got {w}"


def test_scotford_hp_recycle_bidirectional():
    g = build_scotford_region_graph()
    assert g.is_coupled("HC01-HighPressure", "HC01-RecycleLoop")
    assert g.is_coupled("HC01-RecycleLoop", "HC01-HighPressure")


def test_scotford_recycle_to_feed():
    g = build_scotford_region_graph()
    assert g.is_coupled("HC01-RecycleLoop", "HC01-FeedLoop")


def test_scotford_ht_to_feed():
    g = build_scotford_region_graph()
    assert g.is_coupled("HT01-FeedLoop", "HC01-FeedLoop")


def test_scotford_no_reverse_feed_to_ht():
    """The HT→Feed edge is directed; Feed should not couple back to HT."""
    g = build_scotford_region_graph()
    assert not g.is_coupled("HC01-FeedLoop", "HT01-FeedLoop")


# ---------------------------------------------------------------------------
# B. BFS path-finding
# ---------------------------------------------------------------------------

def test_path_from_ht_to_containment():
    """HT01 → Feed → HP → Containment."""
    g = build_scotford_region_graph()
    path = g.coupling_path("HT01-FeedLoop", "HC01-Containment")
    assert path is not None
    assert path[0] == "HT01-FeedLoop"
    assert path[-1] == "HC01-Containment"
    assert len(path) >= 3


def test_path_from_feed_to_recycle():
    g = build_scotford_region_graph()
    path = g.coupling_path("HC01-FeedLoop", "HC01-RecycleLoop")
    assert path is not None
    # Feed → HP → Recycle or Feed → HP → Recycle (bidirectional)
    assert "HC01-RecycleLoop" in path


def test_path_same_node_is_trivial():
    g = build_scotford_region_graph()
    path = g.coupling_path("HC01-FeedLoop", "HC01-FeedLoop")
    assert path == ["HC01-FeedLoop"]


def test_path_unreachable_returns_none():
    g = RegionGraph()
    g.add_node("A")
    g.add_node("B")
    # No edge between them
    assert g.coupling_path("A", "B") is None


def test_reachable_from_feed():
    g = build_scotford_region_graph()
    reachable = g.reachable_from("HC01-FeedLoop")
    # Feed can reach HP, Containment, Recycle (and back to itself via cycles)
    assert "HC01-HighPressure" in reachable
    assert "HC01-Containment" in reachable


# ---------------------------------------------------------------------------
# C. Cycle detection
# ---------------------------------------------------------------------------

def test_scotford_has_at_least_one_cycle():
    """Feed → HP → Recycle → Feed forms a cycle."""
    g = build_scotford_region_graph()
    cycles = g.detect_cycles()
    assert len(cycles) >= 1, "Expected at least one cycle in HC01 region graph"


def test_acyclic_graph_has_no_cycles():
    g = RegionGraph()
    g.add_edge("A", "B", MATERIAL_FLOW, weight=0.8, directed=True)
    g.add_edge("B", "C", MATERIAL_FLOW, weight=0.7, directed=True)
    cycles = g.detect_cycles()
    assert cycles == [], f"Expected no cycles, got {cycles}"


def test_explicit_cycle_detected():
    g = RegionGraph()
    g.add_edge("X", "Y", MATERIAL_FLOW, directed=True)
    g.add_edge("Y", "Z", MATERIAL_FLOW, directed=True)
    g.add_edge("Z", "X", MATERIAL_FLOW, directed=True)
    cycles = g.detect_cycles()
    assert len(cycles) >= 1
    # Every cycle node must be one of our three
    for cycle in cycles:
        for node in cycle:
            assert node in ("X", "Y", "Z")


def test_has_cycles_matches_detect():
    g = build_scotford_region_graph()
    assert g.has_cycles() == (len(g.detect_cycles()) > 0)


# ---------------------------------------------------------------------------
# D. Propagation risk
# ---------------------------------------------------------------------------

def test_propagation_risk_upstream_strain():
    """A strained upstream propagates risk to downstream."""
    g = RegionGraph()
    g.add_edge("UP", "DOWN", MATERIAL_FLOW, weight=0.8, directed=True)
    conc_map = {"UP": 0.3}  # UP is heavily strained (strain=0.7)
    risk = g.propagation_risk("DOWN", conc_map)
    expected = (1 - 0.3) * 0.8   # = 0.56
    assert abs(risk - expected) < 1e-6


def test_propagation_risk_healthy_upstream():
    g = RegionGraph()
    g.add_edge("UP", "DOWN", MATERIAL_FLOW, weight=0.8, directed=True)
    conc_map = {"UP": 0.95}   # healthy upstream
    risk = g.propagation_risk("DOWN", conc_map)
    assert risk < 0.1, f"Healthy upstream should give low propagation risk: {risk}"


def test_propagation_risk_no_upstream():
    g = build_scotford_region_graph()
    # HC01-Containment has no incoming edges to itself from outside the system
    # (only HC01-HighPressure points to it)
    conc_map = {rid: 1.0 for rid in g.nodes}
    conc_map["HC01-HighPressure"] = 1.0   # healthy
    risk = g.propagation_risk("HC01-Containment", conc_map)
    assert risk < 0.01   # no strain arriving


def test_propagation_risk_max_of_multiple_upstreams():
    """If two upstreams, propagation risk is the max, not sum."""
    g = RegionGraph()
    g.add_edge("A", "C", MATERIAL_FLOW, weight=0.9, directed=True)
    g.add_edge("B", "C", MATERIAL_FLOW, weight=0.5, directed=True)
    conc_map = {"A": 0.2, "B": 0.1}   # A much worse
    risk = g.propagation_risk("C", conc_map)
    risk_a = (1 - 0.2) * 0.9   # = 0.72
    risk_b = (1 - 0.1) * 0.5   # = 0.45
    assert abs(risk - max(risk_a, risk_b)) < 1e-6


# ---------------------------------------------------------------------------
# E. Weight sensitivity
# ---------------------------------------------------------------------------

def test_higher_weight_increases_propagation():
    g_low  = RegionGraph()
    g_high = RegionGraph()
    g_low.add_edge("A", "B",  MATERIAL_FLOW, weight=0.3, directed=True)
    g_high.add_edge("A", "B", MATERIAL_FLOW, weight=0.9, directed=True)
    conc = {"A": 0.3}
    risk_low  = g_low.propagation_risk("B", conc)
    risk_high = g_high.propagation_risk("B", conc)
    assert risk_high > risk_low


# ---------------------------------------------------------------------------
# F. Edge type semantics — currently equal propagation
# ---------------------------------------------------------------------------

def test_edge_types_produce_equal_propagation():
    """All edge types currently use the same weight-based propagation formula."""
    conc = {"A": 0.5}
    for etype in (MATERIAL_FLOW, PRESSURE_COUPLE, REDUNDANCY_LINK):
        g = RegionGraph()
        g.add_edge("A", "B", etype, weight=0.7, directed=True)
        risk = g.propagation_risk("B", conc)
        assert abs(risk - 0.5 * 0.7) < 1e-6, f"edge_type={etype}: got {risk}"


# ---------------------------------------------------------------------------
# G. Serialisation
# ---------------------------------------------------------------------------

def test_to_dict_is_serialisable():
    import json
    g = build_scotford_region_graph()
    d = g.to_dict()
    json.dumps(d)   # must not raise
    assert "nodes" in d
    assert "edges" in d
    assert "cycle_count" in d
    assert d["cycle_count"] >= 1
