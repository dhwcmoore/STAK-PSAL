"""
site_profiles/scotford.py

Re-exports from profiles/scotford_profile.py so that imports from
site_profiles.scotford resolve correctly regardless of which path is used.
"""

from profiles.scotford_profile import (
    PROFILE_VERSION,
    RULESET_VERSION,
    TOPOLOGY_MODEL_VERSION,
    build_scotford_regions,
    criticality_for_area,
    policy_for_area,
    required_sensors_for_area,
    scotford_profile_dict,
    TAG_NORMALISATION_MAP,
    SITE_NAME,
)

__all__ = [
    "PROFILE_VERSION",
    "RULESET_VERSION",
    "TOPOLOGY_MODEL_VERSION",
    "build_scotford_regions",
    "criticality_for_area",
    "policy_for_area",
    "required_sensors_for_area",
    "scotford_profile_dict",
    "TAG_NORMALISATION_MAP",
    "SITE_NAME",
]
