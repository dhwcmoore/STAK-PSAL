"""
tests/test_escalation_engine.py

Tests for fusion/escalation_engine.py.
Validates rule resolution, wildcard handling, first-match-wins,
no-match behaviour, and structural integrity of results.
"""

import sys
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from fusion.escalation_engine import evaluate_escalation, highest_risk


# ---------------------------------------------------------------------------
# Test rules fixture
# ---------------------------------------------------------------------------

RULES = [
    {
        "rule_id": "esc.containment.any",
        "label": "SJ_ContainmentRisk",
        "mode": "__any__",
        "criticality_class": "__any__",
        "risk": "CRITICAL",
        "action": "IMMEDIATE_ESCALATION",
        "notify": ["Supervisor"],
        "description": "Always critical",
    },
    {
        "rule_id": "esc.concrescence.steady.a_plus",
        "label": "SJ_ConcrescenceFailure",
        "mode": "steady_state",
        "criticality_class": "A+",
        "risk": "HIGH",
        "action": "OPERATOR_REVIEW",
        "notify": ["Operator"],
        "description": "A+ steady state concrescence failure",
    },
    {
        "rule_id": "esc.concrescence.other",
        "label": "SJ_ConcrescenceFailure",
        "mode": "__other__",
        "criticality_class": "__any__",
        "risk": "LOW",
        "action": "LOG_AND_MONITOR",
        "notify": [],
        "description": "Other modes: low priority",
    },
    {
        "rule_id": "esc.rupture.a_plus",
        "label": "SJ_RuptureTendency",
        "mode": "__any__",
        "criticality_class": "A+",
        "risk": "CRITICAL",
        "action": "IMMEDIATE_ESCALATION",
        "notify": ["Supervisor", "Safety"],
    },
    {
        "rule_id": "esc.rupture.a",
        "label": "SJ_RuptureTendency",
        "mode": "__any__",
        "criticality_class": "A",
        "risk": "HIGH",
        "action": "OPERATOR_REVIEW",
        "notify": ["Operator"],
    },
    {
        "rule_id": "esc.mode_violation.any",
        "label": "SJ_ModeViolation",
        "mode": "__any__",
        "criticality_class": "__any__",
        "risk": "HIGH",
        "action": "OPERATOR_REVIEW",
        "notify": ["Operator"],
    },
]


# ---------------------------------------------------------------------------
# A. Exact rule match
# ---------------------------------------------------------------------------

def test_exact_match_returns_correct_rule():
    results = evaluate_escalation(
        ["SJ_ContainmentRisk"], "steady_state", "A+", RULES
    )
    assert len(results) == 1
    assert results[0]["rule_id"] == "esc.containment.any"
    assert results[0]["risk"] == "CRITICAL"


def test_match_specific_mode_and_class():
    results = evaluate_escalation(
        ["SJ_ConcrescenceFailure"], "steady_state", "A+", RULES
    )
    assert len(results) == 1
    assert results[0]["rule_id"] == "esc.concrescence.steady.a_plus"
    assert results[0]["risk"] == "HIGH"


# ---------------------------------------------------------------------------
# B. __any__ wildcard
# ---------------------------------------------------------------------------

def test_any_mode_matches_all_modes():
    for mode in ("steady_state", "startup", "shutdown", "partial_load"):
        results = evaluate_escalation(["SJ_ContainmentRisk"], mode, "A", RULES)
        assert len(results) == 1
        assert results[0]["risk"] == "CRITICAL", f"Failed for mode {mode}"


def test_any_class_matches_all_classes():
    for cls in ("A+", "A", "B", "C"):
        results = evaluate_escalation(["SJ_ContainmentRisk"], "steady_state", cls, RULES)
        assert len(results) == 1
        assert results[0]["risk"] == "CRITICAL"


# ---------------------------------------------------------------------------
# C. __other__ wildcard
# ---------------------------------------------------------------------------

def test_other_matches_non_explicit_mode():
    """steady_state is explicitly handled; startup should fall to __other__."""
    results = evaluate_escalation(["SJ_ConcrescenceFailure"], "startup", "A", RULES)
    assert len(results) == 1
    assert results[0]["rule_id"] == "esc.concrescence.other"
    assert results[0]["risk"] == "LOW"


def test_other_does_not_match_explicit_mode():
    """steady_state should NOT match __other__."""
    # For A+ and steady_state, the explicit rule should win
    results = evaluate_escalation(["SJ_ConcrescenceFailure"], "steady_state", "A+", RULES)
    rule_ids = [r["rule_id"] for r in results]
    assert "esc.concrescence.other" not in rule_ids


# ---------------------------------------------------------------------------
# D. First-match-wins
# ---------------------------------------------------------------------------

def test_first_match_wins_for_rupture():
    """For SJ_RuptureTendency, A+ rule should win over A rule."""
    results = evaluate_escalation(["SJ_RuptureTendency"], "steady_state", "A+", RULES)
    assert len(results) == 1
    assert results[0]["rule_id"] == "esc.rupture.a_plus"


def test_class_A_matches_A_not_A_plus():
    results = evaluate_escalation(["SJ_RuptureTendency"], "steady_state", "A", RULES)
    assert len(results) == 1
    assert results[0]["rule_id"] == "esc.rupture.a"
    assert results[0]["risk"] == "HIGH"


# ---------------------------------------------------------------------------
# E. No match → empty list
# ---------------------------------------------------------------------------

def test_no_match_returns_empty():
    results = evaluate_escalation(["SJ_UnknownLabel"], "steady_state", "A+", RULES)
    assert results == []


def test_empty_labels_returns_empty():
    results = evaluate_escalation([], "steady_state", "A+", RULES)
    assert results == []


def test_empty_rules_returns_empty():
    results = evaluate_escalation(["SJ_ContainmentRisk"], "steady_state", "A+", [])
    assert results == []


# ---------------------------------------------------------------------------
# F. Multiple labels resolved independently
# ---------------------------------------------------------------------------

def test_multiple_labels_each_matched():
    results = evaluate_escalation(
        ["SJ_ContainmentRisk", "SJ_ModeViolation"], "steady_state", "A", RULES
    )
    rule_ids = [r["rule_id"] for r in results]
    assert "esc.containment.any"     in rule_ids
    assert "esc.mode_violation.any"  in rule_ids
    assert len(results) == 2


def test_only_one_result_per_label():
    """Even with multiple matching rules for a label, only first should appear."""
    results = evaluate_escalation(
        ["SJ_ConcrescenceFailure"], "startup", "A+", RULES
    )
    # Should match __other__ only (startup is not steady_state)
    assert len(results) == 1


# ---------------------------------------------------------------------------
# G. Result structure integrity
# ---------------------------------------------------------------------------

def test_result_has_required_keys():
    results = evaluate_escalation(["SJ_ContainmentRisk"], "steady_state", "A+", RULES)
    assert len(results) == 1
    r = results[0]
    for key in ("rule_id", "label", "risk", "action", "triggered_label"):
        assert key in r, f"Result missing key '{key}'"


def test_triggered_label_matches_input():
    results = evaluate_escalation(["SJ_ContainmentRisk"], "steady_state", "A+", RULES)
    assert results[0]["triggered_label"] == "SJ_ContainmentRisk"


# ---------------------------------------------------------------------------
# H. highest_risk helper
# ---------------------------------------------------------------------------

def test_highest_risk_empty():
    assert highest_risk([]) is None


def test_highest_risk_returns_critical():
    results = evaluate_escalation(
        ["SJ_ContainmentRisk", "SJ_ModeViolation"], "steady_state", "A+", RULES
    )
    assert highest_risk(results) == "CRITICAL"


def test_highest_risk_returns_high_when_no_critical():
    results = evaluate_escalation(
        ["SJ_ModeViolation"], "steady_state", "A", RULES
    )
    assert highest_risk(results) == "HIGH"


# ---------------------------------------------------------------------------
# I. Scotford profile rules round-trip
# ---------------------------------------------------------------------------

def test_scotford_rules_load_and_resolve():
    """Smoke test: Scotford profile escalation rules resolve without error."""
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    rules = profile.get_escalation_rules()
    assert len(rules) > 0

    results = evaluate_escalation(
        ["SJ_ContainmentRisk"],
        mode="steady_state",
        criticality_class="A+",
        escalation_rules=rules,
    )
    assert len(results) >= 1
    assert results[0]["risk"] in ("CRITICAL", "HIGH")
