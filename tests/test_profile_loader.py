"""
tests/test_profile_loader.py

Tests for the Scotford profile loader and ScotfordProfile.
Validates that all JSON files load, required keys are present,
calibration values are sane, and typed accessors return stable types.
"""

import json
import sys
import pytest
from pathlib import Path

# ---------------------------------------------------------------------------
# sys.path setup
# ---------------------------------------------------------------------------
_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

_SRC_PYTHON = Path(__file__).resolve().parents[1] / "src" / "python"
_PROFILE_DATA = _SRC_PYTHON / "profiles" / "scotford" / "profile_data"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load(name: str) -> dict:
    path = _PROFILE_DATA / f"{name}.json"
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# A. All required JSON files load
# ---------------------------------------------------------------------------

REQUIRED_FILES = [
    "site_profile", "regions", "criticality", "tag_map",
    "modes", "physical_relations", "temporal_relations",
    "rules", "escalation", "calibration",
]

@pytest.mark.parametrize("name", REQUIRED_FILES)
def test_json_file_loads(name):
    data = _load(name)
    assert isinstance(data, dict), f"{name}.json must deserialise to a dict"
    # site_profile uses 'profile_version' rather than 'version'
    has_version = "version" in data or "profile_version" in data
    assert has_version, f"{name}.json must have a 'version' or 'profile_version' key"


# ---------------------------------------------------------------------------
# B. Required schema keys
# ---------------------------------------------------------------------------

def test_calibration_concrescence_block():
    cal = _load("calibration")
    conc = cal["concrescence"]
    assert "weights" in conc
    assert "gamma" in conc
    assert "thresholds" in conc
    assert "criticality_boost" in conc


def test_calibration_weights_sum():
    """Concrescence weights must sum to 1.0 (they are normalised in the operator,
    but canonical values should already be normalised)."""
    cal = _load("calibration")
    w = cal["concrescence"]["weights"]
    total = sum(w.values())
    assert abs(total - 1.0) < 1e-6, f"weights sum to {total}, expected 1.0"


def test_calibration_gamma_range():
    cal = _load("calibration")
    gamma = cal["concrescence"]["gamma"]
    assert isinstance(gamma, (int, float))
    assert 0.0 < gamma < 2.0, f"gamma={gamma} out of sensible range (0, 2)"


def test_calibration_thresholds():
    cal = _load("calibration")
    t = cal["concrescence"]["thresholds"]
    for key in ("concrescence_warning", "strain_warning", "strain_critical"):
        assert key in t, f"Missing threshold key: {key}"
        assert 0.0 <= t[key] <= 1.0, f"{key}={t[key]} not in [0,1]"


def test_calibration_criticality_boost_sane():
    cal = _load("calibration")
    boosts = cal["concrescence"]["criticality_boost"]
    for cls, val in boosts.items():
        assert isinstance(val, (int, float))
        assert 0.0 <= val <= 0.5, f"Criticality boost {cls}={val} out of range"


def test_rules_have_required_fields():
    rules = _load("rules")
    for rule in rules["rules"]:
        for key in ("rule_id", "kind", "scope", "failure_label"):
            assert key in rule, f"Rule missing key '{key}': {rule.get('rule_id', '?')}"


def test_escalation_rules_have_required_fields():
    esc = _load("escalation")
    for rule in esc["escalation_rules"]:
        for key in ("rule_id", "label", "mode", "criticality_class", "risk", "action"):
            assert key in rule, f"Escalation rule missing key '{key}': {rule.get('rule_id', '?')}"


def test_escalation_risk_values_are_valid():
    esc = _load("escalation")
    valid_risks = set(esc["risk_levels"].keys())
    for rule in esc["escalation_rules"]:
        assert rule["risk"] in valid_risks, (
            f"Rule {rule['rule_id']}: risk '{rule['risk']}' not in risk_levels"
        )


def test_escalation_action_values_are_valid():
    esc = _load("escalation")
    valid_actions = set(esc["actions"].keys())
    for rule in esc["escalation_rules"]:
        assert rule["action"] in valid_actions, (
            f"Rule {rule['rule_id']}: action '{rule['action']}' not in actions dict"
        )


def test_criticality_regions_have_required_fields():
    crit = _load("criticality")
    for region_id, rec in crit["regions"].items():
        for key in ("criticality_weight", "escalation_class"):
            assert key in rec, f"Region {region_id} missing criticality key '{key}'"
        assert 0.0 <= rec["criticality_weight"] <= 1.0
        assert rec["escalation_class"] in crit["escalation_classes"]


def test_tag_map_entries_have_required_fields():
    tm = _load("tag_map")
    for tag_id, meta in tm["tags"].items():
        for key in ("semantic_type", "component_id", "region_id"):
            assert key in meta, f"Tag {tag_id} missing key '{key}'"


def test_modes_have_required_region_rules():
    modes = _load("modes")
    for mode_name, mode_data in modes["modes"].items():
        assert "region_rules" in mode_data, f"Mode {mode_name} missing 'region_rules'"
        rr = mode_data["region_rules"]
        assert "__all__" in rr, f"Mode {mode_name} missing '__all__' in region_rules"
        all_rules = rr["__all__"]
        for key in ("permitted_judgements", "forbidden_judgements"):
            assert key in all_rules, f"Mode {mode_name}.__all__ missing '{key}'"


# ---------------------------------------------------------------------------
# C. Referential integrity
# ---------------------------------------------------------------------------

def test_escalation_criticality_classes_are_defined():
    esc = _load("escalation")
    crit = _load("criticality")
    defined_classes = set(crit["escalation_classes"].keys()) | {"__any__", "__other__"}
    for rule in esc["escalation_rules"]:
        cls = rule["criticality_class"]
        assert cls in defined_classes, (
            f"Rule {rule['rule_id']}: criticality_class '{cls}' not defined"
        )


def test_physical_relations_regions_match_criticality():
    phys = _load("physical_relations")
    crit = _load("criticality")
    defined_regions = set(crit["regions"].keys())
    for region_id in phys["relations_by_region"]:
        assert region_id in defined_regions, (
            f"physical_relations references undefined region: {region_id}"
        )


def test_temporal_relations_regions_match_criticality():
    temp = _load("temporal_relations")
    crit = _load("criticality")
    defined_regions = set(crit["regions"].keys())
    for region_id in temp["relations_by_region"]:
        assert region_id in defined_regions, (
            f"temporal_relations references undefined region: {region_id}"
        )


def test_tag_map_regions_exist_in_criticality():
    tm = _load("tag_map")
    crit = _load("criticality")
    defined_regions = set(crit["regions"].keys())
    for tag_id, meta in tm["tags"].items():
        rid = meta.get("region_id", "")
        if rid:
            assert rid in defined_regions, (
                f"Tag {tag_id} references undefined region: {rid}"
            )


# ---------------------------------------------------------------------------
# D. ScotfordProfile typed accessors
# ---------------------------------------------------------------------------

def test_scotford_profile_loads_without_error():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    assert profile is not None


def test_scotford_profile_get_concrescence_weights_returns_dict():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    w = profile.get_concrescence_weights()
    assert isinstance(w, dict)
    assert all(isinstance(v, float) for v in w.values())
    for ch in ("topological", "physical", "historical", "mode"):
        assert ch in w


def test_scotford_profile_get_concrescence_gamma_returns_float():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    gamma = profile.get_concrescence_gamma()
    assert isinstance(gamma, float)
    assert 0.0 < gamma < 2.0


def test_scotford_profile_get_concrescence_thresholds_returns_dict():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    t = profile.get_concrescence_thresholds()
    assert isinstance(t, dict)
    for key in ("concrescence_warning", "strain_warning", "strain_critical"):
        assert key in t
        assert isinstance(t[key], float)


def test_scotford_profile_get_criticality_returns_dict():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    crit = profile.get_criticality("HC01-Containment")
    assert isinstance(crit, dict)
    assert "escalation_class" in crit
    assert crit["escalation_class"] == "A+"


def test_scotford_profile_get_criticality_unknown_region_returns_empty():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    crit = profile.get_criticality("NONEXISTENT-REGION")
    assert isinstance(crit, dict)
    assert len(crit) == 0


def test_scotford_profile_get_physical_relations_returns_list():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    rels = profile.get_physical_relations("HC01-FeedLoop", "steady_state")
    assert isinstance(rels, list)
    assert len(rels) > 0


def test_scotford_profile_get_temporal_relations_returns_list():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    rels = profile.get_temporal_relations("HC01-FeedLoop", "steady_state")
    assert isinstance(rels, list)
    assert len(rels) > 0


def test_scotford_profile_get_mode_rules_returns_dict():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    rules = profile.get_mode_rules("steady_state", "HC01-FeedLoop")
    assert isinstance(rules, dict)
    assert "permitted_judgements" in rules
    assert "forbidden_judgements" in rules


def test_scotford_profile_get_escalation_rules_returns_list():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    esc = profile.get_escalation_rules()
    assert isinstance(esc, list)
    assert len(esc) > 0


def test_scotford_profile_get_tag_map_returns_dict():
    from profiles.scotford_profile import get_scotford_profile
    profile = get_scotford_profile()
    tm = profile.get_tag_map()
    assert isinstance(tm, dict)
    assert "PT-8812" in tm
