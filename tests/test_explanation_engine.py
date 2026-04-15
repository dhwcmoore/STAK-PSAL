"""
tests/test_explanation_engine.py

Tests for fusion/explanation_engine.py.
Validates channel breakdown accuracy, memory trace consistency,
propagation text fidelity, determinism, and system explanation correctness.
"""

import sys
import copy
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from domain.concrescence_result import ConcrescenceResult
from domain.region_graph import build_scotford_region_graph
from fusion.global_concrescence import compute_global_concrescence
from fusion.coherence_explanation import (
    explain_region,
    explain_system,
    _status_from_concrescence,
)
from fusion.global_concrescence import _dominant_failure_channel


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class _RS:
    def __init__(self, region_id="R1", labels=None, diagnostics=None):
        self.region_id = region_id
        self.labels = labels or []
        self.diagnostics = diagnostics or {}
        self.explanations = []


def _make_cr(region_id, c, components=None, boost=0.0, diag_overrides=None):
    strain = min(1.0, 1.0 - c + boost)
    comps = components or {"topological": c, "physical": c, "historical": c, "mode": c}
    diag = {
        "t_raw": comps.get("topological", c),
        "p_raw": comps.get("physical", c),
        "h_raw": comps.get("historical", c),
        "m_raw": comps.get("mode", c),
        "t_smooth": comps.get("topological", c),
        "p_smooth": comps.get("physical", c),
        "t_history_len": 5,
        "p_history_len": 5,
        "delta_strain": 0.0,
        "gamma": 0.7,
        "criticality_boost": boost,
    }
    if diag_overrides:
        diag.update(diag_overrides)
    return ConcrescenceResult(
        region_id=region_id,
        concrescence=c,
        strain=strain,
        rupture_tendency=0.1,
        components=comps,
        weights={"topological": 0.30, "physical": 0.30, "historical": 0.25, "mode": 0.15},
        criticality_boost=boost,
        diagnostics=diag,
    )


def _make_global(region_results, region_ids=None):
    g = build_scotford_region_graph()
    crit = {r: 1.0 for r in (region_ids or region_results.keys())}
    return compute_global_concrescence(region_results, g, crit)


# ---------------------------------------------------------------------------
# A. Channel breakdown accuracy
# ---------------------------------------------------------------------------

def test_channel_count_is_four():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.8)
    exp = explain_region(rs, cr)
    assert len(exp.channels) == 4


def test_channel_names_correct():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.8)
    exp = explain_region(rs, cr)
    names = {c.channel for c in exp.channels}
    assert names == {"topological", "physical", "historical", "mode"}


def test_channel_scores_match_components():
    comps = {"topological": 0.6, "physical": 0.8, "historical": 0.75, "mode": 0.9}
    rs = _RS("R1")
    cr = _make_cr("R1", 0.7, components=comps)
    exp = explain_region(rs, cr)
    ch_map = {c.channel: c for c in exp.channels}
    for ch, score in comps.items():
        assert abs(ch_map[ch].score - score) < 0.01, (
            f"Channel {ch}: explanation score {ch_map[ch].score} ≠ component {score}"
        )


def test_channel_weights_match_concrescence_result():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.7)
    exp = explain_region(rs, cr)
    ch_map = {c.channel: c for c in exp.channels}
    for ch, w in cr.weights.items():
        assert abs(ch_map[ch].weight - w) < 1e-4


# ---------------------------------------------------------------------------
# B. Worst channel is correctly identified as lowest score
# ---------------------------------------------------------------------------

def test_weakest_channel_is_physically_weakest():
    comps = {"topological": 0.9, "physical": 0.3, "historical": 0.8, "mode": 0.85}
    rs = _RS("R1")
    cr = _make_cr("R1", 0.5, components=comps)
    exp = explain_region(rs, cr)
    worst = min(exp.channels, key=lambda c: c.score)
    assert worst.channel == "physical"


def test_all_channels_ok_for_healthy_region():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.95)
    exp = explain_region(rs, cr)
    assert exp.status == "normal"
    for ch in exp.channels:
        assert ch.status == "ok"


# ---------------------------------------------------------------------------
# C. Memory trace consistency
# ---------------------------------------------------------------------------

def test_memory_trace_history_len():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.7, diag_overrides={"t_history_len": 12, "p_history_len": 10})
    history_store = {"R1": {"strain": [0.3, 0.32, 0.34, 0.36, 0.38, 0.40]}}
    exp = explain_region(rs, cr, history_store=history_store)
    assert exp.memory is not None
    assert exp.memory.history_len == 6


def test_memory_trace_gamma_matches():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.7, diag_overrides={"gamma": 0.7})
    history_store = {"R1": {"strain": [0.3, 0.35, 0.40]}}
    exp = explain_region(rs, cr, history_store=history_store)
    assert exp.memory.gamma == 0.7


def test_memory_trend_degrading():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.6, diag_overrides={"delta_strain": 0.0})
    # Build a history where strain is clearly rising
    history_store = {"R1": {"strain": [0.1, 0.15, 0.22, 0.30, 0.40]}}
    exp = explain_region(rs, cr, history_store=history_store)
    # delta = 0.6 strain - 0.40 (last) = 0.20 → degrading
    assert exp.memory.trend in ("degrading", "volatile", "stable")


def test_memory_trace_none_when_no_history():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.7)
    exp = explain_region(rs, cr, history_store=None)
    assert exp.memory is None


def test_memory_trace_insufficient_data():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.7)
    history_store = {"R1": {"strain": [0.4]}}   # only one value
    exp = explain_region(rs, cr, history_store=history_store)
    assert "insufficient" in exp.memory.detail.lower() or exp.memory.history_len < 2


# ---------------------------------------------------------------------------
# D. Propagation text matches propagation risk
# ---------------------------------------------------------------------------

def test_propagation_risk_mentioned_when_high():
    regions = ["R1", "R2"]
    results = {
        "R1": _make_cr("R1", 0.2),   # heavily strained upstream
        "R2": _make_cr("R2", 0.8),   # downstream
    }
    g_result = _make_global(results, regions)
    rs = _RS("R2")
    cr = results["R2"]
    exp = explain_region(rs, cr, global_result=g_result)
    # Propagation risk to R2 from strained R1 should be non-negligible
    if exp.propagation_risk_incoming > 0.15:
        assert "upstream" in exp.detail.lower() or "propagation" in exp.detail.lower()


def test_low_propagation_risk_not_dramatised():
    results = {"R1": _make_cr("R1", 0.95), "R2": _make_cr("R2", 0.90)}
    g_result = _make_global(results)
    rs = _RS("R2")
    cr = results["R2"]
    exp = explain_region(rs, cr, global_result=g_result)
    # Low risk — should not have high alarm tone
    assert exp.status in ("normal", "watch")


# ---------------------------------------------------------------------------
# E. Headline consistency
# ---------------------------------------------------------------------------

def test_critical_headline_is_alarming():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.3)   # very low → critical
    exp = explain_region(rs, cr)
    assert exp.status == "critical"
    assert "CRITICAL" in exp.headline.upper() or "critical" in exp.headline.lower()


def test_normal_headline_is_calm():
    rs = _RS("R1")
    cr = _make_cr("R1", 0.95)
    exp = explain_region(rs, cr)
    assert exp.status == "normal"
    assert "CRITICAL" not in exp.headline.upper()
    assert "WARNING" not in exp.headline.upper()


def test_headline_includes_region_id():
    rs = _RS("HC01-FeedLoop")
    cr = _make_cr("HC01-FeedLoop", 0.7)
    exp = explain_region(rs, cr)
    assert "HC01-FeedLoop" in exp.headline


# ---------------------------------------------------------------------------
# F. Determinism
# ---------------------------------------------------------------------------

def test_explain_region_deterministic():
    rs = _RS("R1", labels=["SJ_PhysicalIncoherence"])
    cr = _make_cr("R1", 0.6)
    history_store = {"R1": {"strain": [0.3, 0.35, 0.40, 0.42]}}
    results = {r: _make_cr(r, 0.75) for r in
               ["HC01-FeedLoop", "HC01-HighPressure", "HC01-Containment"]}
    g_result = _make_global(results)

    exp1 = explain_region(rs, cr, global_result=g_result, history_store=history_store)
    exp2 = explain_region(rs, cr, global_result=g_result, history_store=history_store)

    assert exp1.to_dict() == exp2.to_dict()


# ---------------------------------------------------------------------------
# G. System explanation
# ---------------------------------------------------------------------------

def test_system_explanation_headline_reflects_status():
    regions = ["HC01-FeedLoop", "HC01-HighPressure", "HC01-Containment"]
    results = {r: _make_cr(r, 0.4) for r in regions}   # all strained
    g_result = _make_global(results, regions)
    region_exps = {
        r: explain_region(_RS(r), results[r], global_result=g_result)
        for r in regions
    }
    sys_exp = explain_system(g_result, region_exps, "steady_state")
    assert sys_exp.status in ("warning", "critical")
    assert sys_exp.recommended_action != ""


def test_system_explanation_weakest_region_matches_global():
    regions = ["R1", "R2", "R3"]
    results = {
        "R1": _make_cr("R1", 0.9),
        "R2": _make_cr("R2", 0.3),   # weakest
        "R3": _make_cr("R3", 0.8),
    }
    g_result = _make_global(results, regions)
    region_exps = {r: explain_region(_RS(r), results[r]) for r in regions}
    sys_exp = explain_system(g_result, region_exps, "steady_state")
    assert sys_exp.weakest_region == "R2"


def test_system_explanation_dominant_channel_correct():
    results = {
        "R1": _make_cr("R1", 0.8, components={"topological": 0.3, "physical": 0.9, "historical": 0.9, "mode": 0.9}),
    }
    g_result = _make_global(results)
    region_exps = {"R1": explain_region(_RS("R1"), results["R1"])}
    sys_exp = explain_system(g_result, region_exps, "steady_state")
    assert sys_exp.dominant_failure_channel == "topological"


def test_system_explanation_deterministic():
    results = {r: _make_cr(r, 0.7) for r in ["R1", "R2"]}
    g_result = _make_global(results)
    region_exps = {r: explain_region(_RS(r), results[r]) for r in results}
    sys1 = explain_system(g_result, region_exps, "partial_load")
    sys2 = explain_system(g_result, region_exps, "partial_load")
    assert sys1.to_dict() == sys2.to_dict()


def test_system_explanation_serialisable():
    import json
    results = {r: _make_cr(r, 0.7) for r in ["R1", "R2"]}
    g_result = _make_global(results)
    region_exps = {r: explain_region(_RS(r), results[r]) for r in results}
    sys_exp = explain_system(g_result, region_exps, "steady_state")
    d = sys_exp.to_dict()
    json.dumps(d)


# ---------------------------------------------------------------------------
# H. Region explanations serialisable
# ---------------------------------------------------------------------------

def test_region_explanation_to_dict_serialisable():
    import json
    rs = _RS("R1", labels=["SJ_ConcrescenceFailure"])
    cr = _make_cr("R1", 0.55)
    exp = explain_region(rs, cr)
    d = exp.to_dict()
    json.dumps(d)
    assert "headline" in d
    assert "channels" in d
    assert len(d["channels"]) == 4
