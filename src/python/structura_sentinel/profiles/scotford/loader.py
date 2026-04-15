"""
loader.py — Reads Scotford profile JSON files and returns a compiled data dict
suitable for constructing a ScotfordProfile.

All JSON files live alongside this module in profile_data/.
"""

import json
import os
from typing import Any, Dict

_PROFILE_DATA_DIR = os.path.join(os.path.dirname(__file__), "profile_data")

_REQUIRED_FILES = [
    "site_profile",
    "regions",
    "criticality",
    "tag_map",
    "modes",
    "physical_relations",
    "temporal_relations",
    "rules",
    "escalation",
    "calibration",
]

_OPTIONAL_FILES = [
    "topology",
    "data_requirements",
]


def _load_json(name: str) -> Dict[str, Any]:
    path = os.path.join(_PROFILE_DATA_DIR, f"{name}.json")
    with open(path, "r") as fh:
        return json.load(fh)


def load_scotford_profile_data() -> Dict[str, Any]:
    """
    Load all profile JSON files and return a merged data dictionary.

    Raises FileNotFoundError or json.JSONDecodeError if any required file
    is missing or malformed.  Optional files are loaded silently if present.
    """
    data: Dict[str, Any] = {}

    for name in _REQUIRED_FILES:
        data[name] = _load_json(name)

    for name in _OPTIONAL_FILES:
        try:
            data[name] = _load_json(name)
        except FileNotFoundError:
            pass

    return data


def get_physical_relations(data: Dict[str, Any], region_id: str, mode: str):
    """Return physical relations list for (region_id, mode) from loaded data."""
    relations_by_region = data["physical_relations"].get("relations_by_region", {})
    region_block = relations_by_region.get(region_id, {})
    return region_block.get(mode, [])


def get_temporal_relations(data: Dict[str, Any], region_id: str, mode: str):
    """Return temporal relations list for (region_id, mode) from loaded data."""
    relations_by_region = data["temporal_relations"].get("relations_by_region", {})
    region_block = relations_by_region.get(region_id, {})
    return region_block.get(mode, [])


def get_mode_rules(data: Dict[str, Any], mode: str, region_id: str = None):
    """
    Return mode rule dict for the given mode, applying region override if present.
    Falls back to __all__ if region_id is not found.
    """
    mode_block = data["modes"]["modes"].get(mode, {})
    region_rules = mode_block.get("region_rules", {})

    if region_id and region_id in region_rules:
        base = dict(region_rules.get("__all__", {}))
        base.update(region_rules[region_id])
        return base

    return region_rules.get("__all__", {})


def get_criticality(data: Dict[str, Any], region_id: str) -> Dict[str, Any]:
    """Return criticality record for region_id."""
    return data["criticality"]["regions"].get(region_id, {})


def get_calibration(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return full calibration block."""
    return data.get("calibration", {})


def get_concrescence_weights(data: Dict[str, Any]) -> Dict[str, float]:
    """Return concrescence channel weights from calibration."""
    return data["calibration"]["concrescence"]["weights"]


def get_concrescence_gamma(data: Dict[str, Any]) -> float:
    """Return fractional memory gamma from calibration."""
    return float(data["calibration"]["concrescence"]["gamma"])


def get_concrescence_thresholds(data: Dict[str, Any]) -> Dict[str, float]:
    """Return concrescence thresholds dict from calibration."""
    return data["calibration"]["concrescence"]["thresholds"]


def get_escalation_rules(data: Dict[str, Any]):
    """Return escalation rules list."""
    return data["escalation"].get("escalation_rules", [])


def get_tag_map(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return the tag map dict."""
    return data["tag_map"].get("tags", {})
