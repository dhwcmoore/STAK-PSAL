"""
site_profiles/scotford.py — VeriStrain Scotford
Site-specific configuration for the Scotford Upgrader deployment.

Contains:
  - Area definitions and safety criticality
  - Essential redundancy declarations
  - Escalation policies per area
  - Required sensor lists per unit
  - Tag normalisation map
  - Expected operating modes per unit
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from industrial_schema import OperatingMode, SafetyCriticality
from topology_model import PlantRegion


# ---------------------------------------------------------------------------
# Site identity
# ---------------------------------------------------------------------------

SITE_NAME              = "Scotford"
SITE_DESCRIPTION       = "Scotford Upgrader — Alberta, Canada"
PROFILE_VERSION        = "scotford_profile_0.3"
RULESET_VERSION        = "industrial_rules_0.5"
TOPOLOGY_MODEL_VERSION = "scotford_topo_0.3"


# ---------------------------------------------------------------------------
# Area definitions
# ---------------------------------------------------------------------------

@dataclass
class AreaDefinition:
    area_id:            str
    display_name:       str
    safety_criticality: SafetyCriticality
    process_type:       str           # "upgrader" | "utility" | "offsites"
    expected_modes:     List[OperatingMode]
    critical_unit_ids:  List[str]
    notes:              Optional[str] = None


SCOTFORD_AREAS: List[AreaDefinition] = [
    AreaDefinition(
        area_id            = "UPGRADER",
        display_name       = "Upgrader Process",
        safety_criticality = SafetyCriticality.SAFETY_CRITICAL,
        process_type       = "upgrader",
        expected_modes     = [
            OperatingMode.STEADY_STATE,
            OperatingMode.PARTIAL_LOAD,
            OperatingMode.STARTUP,
            OperatingMode.SHUTDOWN,
        ],
        critical_unit_ids  = ["Hydrocracker-01", "Hydrocracker-02", "Fractionator-01"],
        notes              = "Primary upgrading process — highest consequence area",
    ),
    AreaDefinition(
        area_id            = "HYDROTREATER",
        display_name       = "Hydrotreater",
        safety_criticality = SafetyCriticality.HIGH,
        process_type       = "upgrader",
        expected_modes     = [
            OperatingMode.STEADY_STATE,
            OperatingMode.PARTIAL_LOAD,
            OperatingMode.STARTUP,
            OperatingMode.SHUTDOWN,
            OperatingMode.RECYCLE_MODE,
        ],
        critical_unit_ids  = ["Hydrotreater-01", "Hydrotreater-02"],
    ),
    AreaDefinition(
        area_id            = "FEED_PREP",
        display_name       = "Feed Preparation",
        safety_criticality = SafetyCriticality.HIGH,
        process_type       = "upgrader",
        expected_modes     = [
            OperatingMode.STEADY_STATE,
            OperatingMode.STARTUP,
            OperatingMode.SHUTDOWN,
            OperatingMode.MAINTENANCE_BYPASS,
        ],
        critical_unit_ids  = ["FeedPrep-01"],
    ),
    AreaDefinition(
        area_id            = "UTILITY",
        display_name       = "Utilities",
        safety_criticality = SafetyCriticality.MODERATE,
        process_type       = "utility",
        expected_modes     = [OperatingMode.STEADY_STATE, OperatingMode.PARTIAL_LOAD],
        critical_unit_ids  = [],
        notes              = "Peripheral utility area — moderate consequence weighting",
    ),
    AreaDefinition(
        area_id            = "OFFSITES",
        display_name       = "Offsites and Storage",
        safety_criticality = SafetyCriticality.LOW,
        process_type       = "offsites",
        expected_modes     = [OperatingMode.STEADY_STATE],
        critical_unit_ids  = [],
    ),
]


def area_by_id(area_id: str) -> Optional[AreaDefinition]:
    for a in SCOTFORD_AREAS:
        if a.area_id == area_id:
            return a
    return None


def criticality_for_area(area_id: str) -> str:
    area = area_by_id(area_id)
    return area.safety_criticality.value if area else SafetyCriticality.MODERATE.value


# ---------------------------------------------------------------------------
# Required sensors per unit
# ---------------------------------------------------------------------------

# These are the tags that must be present for a result to be considered
# fully observable. Missing tags degrade observability status.
REQUIRED_SENSORS_BY_UNIT: Dict[str, List[str]] = {
    "Hydrocracker-01": [
        "PT-8801", "PT-8802", "PT-8812", "FT-8801", "FT-8802",
        "TT-8801", "TT-8802", "LT-8801", "XV-8801", "XV-8802",
    ],
    "Hydrocracker-02": [
        "PT-8901", "PT-8902", "FT-8901", "FT-8902",
        "TT-8901", "LT-8901", "XV-8901",
    ],
    "Fractionator-01": [
        "PT-9001", "PT-9002", "FT-9001", "TT-9001", "TT-9002",
        "LT-9001", "LT-9002",
    ],
    "Hydrotreater-01": [
        "PT-7001", "PT-7002", "FT-7001", "TT-7001", "XV-7001",
    ],
    "Hydrotreater-02": [
        "PT-7101", "PT-7102", "FT-7101", "TT-7101", "XV-7101",
    ],
    "FeedPrep-01": [
        "PT-6001", "FT-6001", "FT-6002", "LT-6001", "XV-6001",
    ],
}


def required_sensors_for_area(area_id: str) -> List[str]:
    """All required sensors for every unit in the given area."""
    area = area_by_id(area_id)
    if area is None:
        return []
    sensors: List[str] = []
    for unit_id in area.critical_unit_ids:
        sensors.extend(REQUIRED_SENSORS_BY_UNIT.get(unit_id, []))
    return sensors


# ---------------------------------------------------------------------------
# Redundancy declarations
# ---------------------------------------------------------------------------
# Pairs of component IDs that form essential redundancy loops.
# If either half of a pair is unavailable, redundancy is flagged as lost.

ESSENTIAL_REDUNDANCY_PAIRS: List[tuple[str, str]] = [
    ("P-204A", "P-204B"),   # Hydrocracker feed pumps
    ("P-205A", "P-205B"),   # Hydrocracker charge pumps
    ("K-301A", "K-301B"),   # Recycle gas compressors
    ("E-401A", "E-401B"),   # Feed/effluent heat exchangers
    ("XV-8801", "XV-8802"),  # Hydrocracker block valves
]


# ---------------------------------------------------------------------------
# Tag normalisation map
# ---------------------------------------------------------------------------
# Maps raw plant historian tag variants to canonical internal sensor IDs.
# Keys are lower-case normalised forms; values are canonical IDs.

def _build_tag_map() -> Dict[str, str]:
    """
    Generates a normalisation dictionary.
    Raw tags may arrive as any of:
      "PT-8812" / "pt_8812" / "Pressure_8812" / "HC1_PT_8812"
    All should resolve to "PT-8812".
    """
    canonical_tags = [
        "PT-8801", "PT-8802", "PT-8812",
        "FT-8801", "FT-8802",
        "TT-8801", "TT-8802",
        "LT-8801",
        "XV-8801", "XV-8802",
        "PT-8901", "PT-8902",
        "FT-8901", "FT-8902",
        "TT-8901", "LT-8901", "XV-8901",
        "PT-9001", "PT-9002",
        "FT-9001", "TT-9001", "TT-9002",
        "LT-9001", "LT-9002",
        "PT-7001", "PT-7002",
        "FT-7001", "TT-7001", "XV-7001",
        "PT-7101", "PT-7102",
        "FT-7101", "TT-7101", "XV-7101",
        "PT-6001", "FT-6001", "FT-6002",
        "LT-6001", "XV-6001",
    ]
    tag_map: Dict[str, str] = {}
    for tag in canonical_tags:
        # Direct match (uppercase)
        tag_map[tag.lower()] = tag
        # Underscore variant: PT_8812
        tag_map[tag.lower().replace("-", "_")] = tag
        # Type + number only: pressure_8812
        parts = tag.split("-")
        if len(parts) == 2:
            type_part, num_part = parts
            type_names = {
                "PT": ["pressure", "press", "pt"],
                "FT": ["flow", "ft"],
                "TT": ["temperature", "temp", "tt"],
                "LT": ["level", "lt"],
                "XV": ["valve", "xv"],
            }
            for alias in type_names.get(type_part, []):
                tag_map[f"{alias}_{num_part}".lower()] = tag
            # Unit-prefixed variant: HC1_PT_8812
            for prefix in ("HC1", "HC2", "HT1", "HT2", "FP1", "FR1"):
                tag_map[f"{prefix.lower()}_{tag.lower().replace('-', '_')}"] = tag
    return tag_map


TAG_NORMALISATION_MAP: Dict[str, str] = _build_tag_map()


# ---------------------------------------------------------------------------
# Nominal loop structures
# ---------------------------------------------------------------------------
# Describes the expected closed-loop flow paths for each major unit.
# Used to construct the baseline physical topology.

@dataclass
class NominalLoopDeclaration:
    loop_id:      str
    unit_id:      str
    components:   List[str]   # ordered component IDs forming the loop
    loop_type:    str         # "feed" | "recycle" | "discharge" | "relief"
    stream_ids:   List[str]   # stream IDs on this loop


NOMINAL_LOOPS: List[NominalLoopDeclaration] = [
    NominalLoopDeclaration(
        loop_id    = "HC01-FeedLoop",
        unit_id    = "Hydrocracker-01",
        components = ["FeedLine-17", "P-204A", "E-401A", "R-101", "E-401B", "FeedLine-17"],
        loop_type  = "feed",
        stream_ids = ["FeedLine-17"],
    ),
    NominalLoopDeclaration(
        loop_id    = "HC01-RecycleLoop",
        unit_id    = "Hydrocracker-01",
        components = ["R-101", "K-301A", "H2-MakeupLine", "R-101"],
        loop_type  = "recycle",
        stream_ids = ["H2-MakeupLine"],
    ),
    NominalLoopDeclaration(
        loop_id    = "HC01-ReliefPath",
        unit_id    = "Hydrocracker-01",
        components = ["R-101", "PSV-8801", "Flare-Header"],
        loop_type  = "relief",
        stream_ids = ["ReliefLine-01"],
    ),
]


# ---------------------------------------------------------------------------
# Escalation policy overrides per area
# ---------------------------------------------------------------------------

@dataclass
class AreaEscalationPolicy:
    """
    Defines how the fusion engine should weight results for a given area.
    Used by scotford_pipeline to configure FusionConfig criticality multipliers.
    """
    area_id:                    str
    criticality_multiplier:     float
    require_dual_confirmation:  bool    # require both structural and signal evidence
    auto_escalate_threshold:    float   # composite score above which always escalate
    suppression_modes:          List[OperatingMode]  # modes where rules are suppressed


AREA_ESCALATION_POLICIES: List[AreaEscalationPolicy] = [
    AreaEscalationPolicy(
        area_id                   = "UPGRADER",
        criticality_multiplier    = 1.7,
        require_dual_confirmation = False,
        auto_escalate_threshold   = 5.0,
        suppression_modes         = [OperatingMode.MAINTENANCE_BYPASS, OperatingMode.SHUTDOWN],
    ),
    AreaEscalationPolicy(
        area_id                   = "HYDROTREATER",
        criticality_multiplier    = 1.3,
        require_dual_confirmation = False,
        auto_escalate_threshold   = 6.0,
        suppression_modes         = [OperatingMode.SHUTDOWN],
    ),
    AreaEscalationPolicy(
        area_id                   = "FEED_PREP",
        criticality_multiplier    = 1.3,
        require_dual_confirmation = True,
        auto_escalate_threshold   = 6.5,
        suppression_modes         = [OperatingMode.MAINTENANCE_BYPASS, OperatingMode.SHUTDOWN],
    ),
    AreaEscalationPolicy(
        area_id                   = "UTILITY",
        criticality_multiplier    = 1.0,
        require_dual_confirmation = True,
        auto_escalate_threshold   = 7.5,
        suppression_modes         = [OperatingMode.MAINTENANCE_BYPASS],
    ),
    AreaEscalationPolicy(
        area_id                   = "OFFSITES",
        criticality_multiplier    = 0.8,
        require_dual_confirmation = True,
        auto_escalate_threshold   = 8.0,
        suppression_modes         = [OperatingMode.MAINTENANCE_BYPASS, OperatingMode.SHUTDOWN],
    ),
]


def policy_for_area(area_id: str) -> Optional[AreaEscalationPolicy]:
    for p in AREA_ESCALATION_POLICIES:
        if p.area_id == area_id:
            return p
    return None


# ---------------------------------------------------------------------------
# Pre-built PlantRegion objects for Scotford topology
# ---------------------------------------------------------------------------

def build_scotford_regions() -> List[PlantRegion]:
    return [
        PlantRegion(
            region_id           = "HC01-FeedLoop",
            region_type         = "unit",
            member_components   = {"FeedLine-17", "P-204A", "P-204B", "E-401A", "E-401B", "R-101"},
            boundary_components = {"FeedLine-17", "R-101"},
            required_sensors    = ["PT-8812", "FT-8801", "FT-8802", "TT-8801"],
            safety_criticality  = SafetyCriticality.SAFETY_CRITICAL.value,
        ),
        PlantRegion(
            region_id           = "HC01-RecycleLoop",
            region_type         = "unit",
            member_components   = {"R-101", "K-301A", "K-301B", "H2-MakeupLine"},
            boundary_components = {"R-101", "H2-MakeupLine"},
            required_sensors    = ["PT-8801", "PT-8802", "FT-8801"],
            safety_criticality  = SafetyCriticality.HIGH.value,
        ),
        PlantRegion(
            region_id           = "HC01-Containment",
            region_type         = "containment",
            member_components   = {"R-101", "PSV-8801", "Flare-Header"},
            boundary_components = {"PSV-8801"},
            required_sensors    = ["PT-8812"],
            safety_criticality  = SafetyCriticality.SAFETY_CRITICAL.value,
            notes               = "Hydrocracker reactor containment boundary",
        ),
        PlantRegion(
            region_id           = "HC01-HighPressure",
            region_type         = "high_pressure",
            member_components   = {"R-101", "E-401A", "E-401B", "P-204A", "P-204B"},
            boundary_components = {"P-204A", "P-204B"},
            required_sensors    = ["PT-8801", "PT-8802", "PT-8812"],
            safety_criticality  = SafetyCriticality.SAFETY_CRITICAL.value,
        ),
        PlantRegion(
            region_id           = "HT01-FeedLoop",
            region_type         = "unit",
            member_components   = {"HT-Feed-01", "Hydrotreater-01", "HT-Effluent-01"},
            boundary_components = {"HT-Feed-01", "HT-Effluent-01"},
            required_sensors    = ["PT-7001", "PT-7002", "FT-7001", "TT-7001"],
            safety_criticality  = SafetyCriticality.HIGH.value,
        ),
    ]


# ---------------------------------------------------------------------------
# Profile summary (for audit output)
# ---------------------------------------------------------------------------

def scotford_profile_dict() -> Dict[str, Any]:
    return {
        "site":                  SITE_NAME,
        "description":           SITE_DESCRIPTION,
        "profile_version":       PROFILE_VERSION,
        "ruleset_version":       RULESET_VERSION,
        "topology_model_version": TOPOLOGY_MODEL_VERSION,
        "area_count":            len(SCOTFORD_AREAS),
        "areas":                 [a.area_id for a in SCOTFORD_AREAS],
        "essential_redundancy_pair_count": len(ESSENTIAL_REDUNDANCY_PAIRS),
        "nominal_loop_count":    len(NOMINAL_LOOPS),
    }


# ---------------------------------------------------------------------------
# Physical relations
# ---------------------------------------------------------------------------
# Each relation dict describes a physically expected relationship between one
# or two component node values in a RegionState.
#
# Supported types:
#   "range_check"    — single-node: value should lie in [lo, hi].
#                      target=None.
#   "ratio_invariant"— two-node: source/target should lie in [lo, hi].
#   "directional"    — two-node: source > target (e.g. upstream P > downstream P).
#
# weight: relative importance of this relation within the region.
# All relations are mode-specific; relations are suppressed in other modes by
# returning an empty list (see get_physical_relations).

_PHYSICAL_RELATIONS: Dict[str, Dict[str, List[Dict[str, Any]]]] = {

    "HC01-FeedLoop": {
        "steady_state": [
            {
                "relation_id": "phys.hc01.feed.flow_range",
                "source": "P-204A",
                "target": None,
                "type": "range_check",
                "lo": 600.0,
                "hi": 1600.0,
                "weight": 0.7,
                "description": "Feed pump flow within nominal operating range (m³/h)",
            },
            {
                "relation_id": "phys.hc01.feed.reactor_pressure_range",
                "source": "R-101",
                "target": None,
                "type": "range_check",
                "lo": 150.0,
                "hi": 225.0,
                "weight": 0.5,
                "description": "Reactor pressure within safe operating envelope (psi)",
            },
        ],
        "partial_load": [
            {
                "relation_id": "phys.hc01.feed.flow_range_partialload",
                "source": "P-204A",
                "target": None,
                "type": "range_check",
                "lo": 300.0,
                "hi": 900.0,
                "weight": 0.7,
                "description": "Feed pump flow within partial-load envelope (m³/h)",
            },
            {
                "relation_id": "phys.hc01.feed.reactor_pressure_range_pl",
                "source": "R-101",
                "target": None,
                "type": "range_check",
                "lo": 120.0,
                "hi": 225.0,
                "weight": 0.5,
                "description": "Reactor pressure within partial-load safe envelope (psi)",
            },
        ],
    },

    "HC01-HighPressure": {
        "steady_state": [
            {
                "relation_id": "phys.hc01.hp.reactor_pressure_range",
                "source": "R-101",
                "target": None,
                "type": "range_check",
                "lo": 150.0,
                "hi": 250.0,
                "weight": 0.9,
                "description": "Reactor pressure within high-pressure containment limit (psi)",
            },
            {
                "relation_id": "phys.hc01.hp.pump_flow_ratio",
                "source": "P-204A",
                "target": "P-204B",
                "type": "ratio_invariant",
                "lo": 0.75,
                "hi": 1.33,
                "weight": 0.6,
                "description": "Redundant pump flows within 33% of each other (active-active mode)",
            },
        ],
        "partial_load": [
            {
                "relation_id": "phys.hc01.hp.reactor_pressure_range_pl",
                "source": "R-101",
                "target": None,
                "type": "range_check",
                "lo": 120.0,
                "hi": 250.0,
                "weight": 0.9,
                "description": "Reactor pressure within partial-load containment limit (psi)",
            },
        ],
    },

    "HC01-RecycleLoop": {
        "steady_state": [
            {
                "relation_id": "phys.hc01.recycle.reactor_pressure_range",
                "source": "R-101",
                "target": None,
                "type": "range_check",
                "lo": 150.0,
                "hi": 225.0,
                "weight": 0.8,
                "description": "Reactor pressure within recycle loop steady-state envelope (psi)",
            },
        ],
    },

    "HC01-Containment": {
        "steady_state": [
            {
                "relation_id": "phys.hc01.contain.reactor_pressure_limit",
                "source": "R-101",
                "target": None,
                "type": "range_check",
                "lo": 0.0,
                "hi": 250.0,
                "weight": 1.0,
                "description": "Reactor pressure must not exceed containment design limit (psi)",
            },
        ],
    },

    "HT01-FeedLoop": {
        "steady_state": [],   # no common sensor observations in current demo
    },
}


# ---------------------------------------------------------------------------
# Temporal relations
# ---------------------------------------------------------------------------
# Each relation describes an expected temporal behaviour of a node's history.
#
# Supported types:
#   "monotonic_stability" — single-node: value should NOT trend in `direction`
#                           beyond `threshold_rate` units per history interval.
#                           direction: "increase" | "decrease" | "any"
#                           target=None.
#   "lag_fit"             — two-node: target should respond to source changes
#                           within `expected_lag_steps` history steps.
#                           (Phase 3 full implementation; Phase 4 stub only)

_TEMPORAL_RELATIONS: Dict[str, Dict[str, List[Dict[str, Any]]]] = {

    "HC01-FeedLoop": {
        "steady_state": [
            {
                "relation_id": "temp.hc01.feed.flow_stability",
                "source": "P-204A",
                "target": None,
                "type": "monotonic_stability",
                "direction": "decrease",
                "threshold_rate": 100.0,
                "weight": 0.8,
                "description": "Feed pump flow should not trend significantly downward in steady state (m³/h per step)",
            },
            {
                "relation_id": "temp.hc01.feed.reactor_pressure_stability",
                "source": "R-101",
                "target": None,
                "type": "monotonic_stability",
                "direction": "increase",
                "threshold_rate": 2.0,
                "weight": 0.6,
                "description": "Reactor pressure should not trend upward in steady state (psi per step)",
            },
        ],
        "partial_load": [
            {
                "relation_id": "temp.hc01.feed.flow_stability_pl",
                "source": "P-204A",
                "target": None,
                "type": "monotonic_stability",
                "direction": "decrease",
                "threshold_rate": 150.0,
                "weight": 0.6,
                "description": "Feed flow stability threshold relaxed during partial-load ramp (m³/h per step)",
            },
        ],
    },

    "HC01-HighPressure": {
        "steady_state": [
            {
                "relation_id": "temp.hc01.hp.reactor_pressure_stability",
                "source": "R-101",
                "target": None,
                "type": "monotonic_stability",
                "direction": "increase",
                "threshold_rate": 3.0,
                "weight": 0.9,
                "description": "Reactor pressure in high-pressure zone must not trend upward in steady state (psi per step)",
            },
        ],
    },

    "HC01-RecycleLoop": {
        "steady_state": [
            {
                "relation_id": "temp.hc01.recycle.reactor_pressure_stability",
                "source": "R-101",
                "target": None,
                "type": "monotonic_stability",
                "direction": "any",
                "threshold_rate": 5.0,
                "weight": 0.7,
                "description": "Reactor pressure in recycle loop should not drift in steady state (psi per step)",
            },
        ],
    },

    "HC01-Containment": {
        "steady_state": [
            {
                "relation_id": "temp.hc01.contain.reactor_pressure_stability",
                "source": "R-101",
                "target": None,
                "type": "monotonic_stability",
                "direction": "increase",
                "threshold_rate": 1.5,
                "weight": 1.0,
                "description": "Containment reactor pressure: stricter drift limit (psi per step)",
            },
        ],
    },

    "HT01-FeedLoop": {
        "steady_state": [],
    },
}


# ---------------------------------------------------------------------------
# Mode rules
# ---------------------------------------------------------------------------
# Describe which structural conditions are authorised in each operating mode.
# Used by compute_mode_coherence to score mode-specific coherence.
#
# Keys:
#   "permitted_judgements":  SJ_* values that are expected/tolerated in this mode
#   "forbidden_judgements":  SJ_* values that are never acceptable in this mode
#   "require_dual_confirmation": bool
#   "auto_escalate_threshold":  composite score at which mode forces escalation
#   "note":  human-readable rationale

_MODE_RULES: Dict[str, Dict[str, Dict[str, Any]]] = {
    "steady_state": {
        "__all__": {
            "permitted_judgements":      ["SJ_Normal"],
            "forbidden_judgements":      [
                "SJ_ContainmentRisk",
                "SJ_CoupledEscalationRisk",
                "SJ_NonClosableState",
            ],
            "require_dual_confirmation": False,
            "auto_escalate_threshold":   5.0,
            "note": "Steady state: only SJ_Normal is expected; containment and coupled risks always escalate",
        },
        "HC01-Containment": {
            "permitted_judgements":      ["SJ_Normal"],
            "forbidden_judgements":      [
                "SJ_ContainmentRisk",
                "SJ_CoupledEscalationRisk",
                "SJ_NonClosableState",
                "SJ_FullPartition",
            ],
            "require_dual_confirmation": False,
            "auto_escalate_threshold":   3.0,
            "note": "Containment zone has tighter limits in steady state",
        },
    },
    "partial_load": {
        "__all__": {
            "permitted_judgements":      ["SJ_Normal", "SJ_CycleLoss", "SJ_IsolationEmerging"],
            "forbidden_judgements":      ["SJ_ContainmentRisk", "SJ_CoupledEscalationRisk"],
            "require_dual_confirmation": True,
            "auto_escalate_threshold":   6.0,
            "note": "Partial load: cycle loss acceptable; containment risk still forbidden",
        },
    },
    "startup": {
        "__all__": {
            "permitted_judgements":      [
                "SJ_Normal", "SJ_CycleLoss", "SJ_RedundancyLoss",
                "SJ_IsolationEmerging", "SJ_PathMismatch",
            ],
            "forbidden_judgements":      ["SJ_ContainmentRisk", "SJ_CoupledEscalationRisk"],
            "require_dual_confirmation": True,
            "auto_escalate_threshold":   7.0,
            "note": "Startup: many structural transitions are expected",
        },
    },
    "shutdown": {
        "__all__": {
            "permitted_judgements":      [
                "SJ_Normal", "SJ_CycleLoss", "SJ_RedundancyLoss",
                "SJ_FullPartition", "SJ_IsolationEmerging", "SJ_PathMismatch",
                "SJ_PartialPartition",
            ],
            "forbidden_judgements":      ["SJ_CoupledEscalationRisk"],
            "require_dual_confirmation": True,
            "auto_escalate_threshold":   8.0,
            "note": "Shutdown: partitions expected; only coupled escalation is forbidden",
        },
    },
    "maintenance_bypass": {
        "__all__": {
            "permitted_judgements":      [
                "SJ_Normal", "SJ_CycleLoss", "SJ_RedundancyLoss",
                "SJ_IsolationEmerging", "SJ_PathMismatch",
            ],
            "forbidden_judgements":      [
                "SJ_ContainmentRisk",
                "SJ_CoupledEscalationRisk",
                "SJ_NonClosableState",
            ],
            "require_dual_confirmation": True,
            "auto_escalate_threshold":   7.5,
            "note": "Maintenance bypass: isolation expected but containment risk is always forbidden",
        },
    },
    "recycle_mode": {
        "__all__": {
            "permitted_judgements":      ["SJ_Normal", "SJ_CycleLoss", "SJ_PathMismatch"],
            "forbidden_judgements":      ["SJ_ContainmentRisk", "SJ_CoupledEscalationRisk"],
            "require_dual_confirmation": False,
            "auto_escalate_threshold":   6.0,
            "note": "Recycle mode: cycle changes are expected",
        },
    },
}


# ---------------------------------------------------------------------------
# Default coherence weights and classifier thresholds
# ---------------------------------------------------------------------------

_SCOTFORD_DEFAULT_WEIGHTS: Dict[str, float] = {
    "topological": 0.40,
    "physical":    0.25,
    "historical":  0.20,
    "mode":        0.15,
}

_SCOTFORD_DEFAULT_THRESHOLDS: Dict[str, float] = {
    "topological_warning":  0.70,
    "topological_alert":    0.50,
    "physical_warning":     0.70,
    "historical_warning":   0.65,
    "mode_warning":         0.60,
    "mem_strain_warning":   0.45,
    "mem_strain_alert":     0.75,
    "concrescence_warning": 0.65,
    "strain_warning":       0.35,
    "strain_critical":      0.60,
}

_SCOTFORD_CONCRESCENCE_WEIGHTS: Dict[str, float] = {
    "topological": 0.30,
    "physical":    0.30,
    "historical":  0.25,
    "mode":        0.15,
}

_SCOTFORD_CONCRESCENCE_GAMMA: float = 0.7

_SCOTFORD_CRITICALITY: Dict[str, Dict[str, Any]] = {
    "HC01-FeedLoop":     {"criticality_weight": 0.95, "escalation_class": "A"},
    "HC01-RecycleLoop":  {"criticality_weight": 0.85, "escalation_class": "A"},
    "HC01-Containment":  {"criticality_weight": 1.00, "escalation_class": "A+"},
    "HC01-HighPressure": {"criticality_weight": 1.00, "escalation_class": "A+"},
    "HT01-FeedLoop":     {"criticality_weight": 0.75, "escalation_class": "B"},
}

_CRITICALITY_BOOST: Dict[str, float] = {
    "A+": 0.10,
    "A":  0.05,
    "B":  0.0,
    "C":  0.0,
}


# ---------------------------------------------------------------------------
# ScotfordProfile: compiled profile object
# ---------------------------------------------------------------------------

class ScotfordProfile:
    """
    Compiled Scotford site profile.

    Provides the interface consumed by the coherence layers:
      get_physical_relations(region_id, mode)  → List[dict]
      get_temporal_relations(region_id, mode)  → List[dict]
      get_mode_rules(mode, region_id)          → dict
      list_region_ids()                        → List[str]
      default_weights                          → dict
      thresholds                               → dict
      regions                                  → List[PlantRegion]

    Phase 4: this object is constructed from hard-coded dicts above.
    Phase 4+ target: loader.py compiles it from profile_data/ JSON files.
    """

    def __init__(self, loaded_data: Optional[Dict[str, Any]] = None) -> None:
        self._regions: List[PlantRegion] = build_scotford_regions()
        self._loaded: Optional[Dict[str, Any]] = loaded_data

    # ------------------------------------------------------------------
    # Criticality
    # ------------------------------------------------------------------

    def get_criticality(self, region_id: str) -> Dict[str, Any]:
        """Return criticality record for region_id."""
        if self._loaded:
            try:
                return self._loaded["criticality"]["regions"].get(region_id, {})
            except (KeyError, TypeError):
                pass
        return dict(_SCOTFORD_CRITICALITY.get(region_id, {}))

    def get_criticality_boost(self, region_id: str) -> float:
        """Return strain boost for the criticality class of region_id."""
        crit = self.get_criticality(region_id)
        cls = crit.get("escalation_class", "B")
        if self._loaded:
            try:
                boost_map = self._loaded["calibration"]["concrescence"].get(
                    "criticality_boost", {}
                )
                return float(boost_map.get(cls, 0.0))
            except (KeyError, TypeError):
                pass
        return _CRITICALITY_BOOST.get(cls, 0.0)

    # ------------------------------------------------------------------
    # Concrescence calibration
    # ------------------------------------------------------------------

    def get_concrescence_weights(self) -> Dict[str, float]:
        if self._loaded:
            try:
                return dict(self._loaded["calibration"]["concrescence"]["weights"])
            except (KeyError, TypeError):
                pass
        return dict(_SCOTFORD_CONCRESCENCE_WEIGHTS)

    def get_concrescence_gamma(self) -> float:
        if self._loaded:
            try:
                return float(self._loaded["calibration"]["concrescence"]["gamma"])
            except (KeyError, TypeError):
                pass
        return _SCOTFORD_CONCRESCENCE_GAMMA

    def get_concrescence_thresholds(self) -> Dict[str, float]:
        if self._loaded:
            try:
                return dict(self._loaded["calibration"]["concrescence"]["thresholds"])
            except (KeyError, TypeError):
                pass
        return {
            "concrescence_warning": _SCOTFORD_DEFAULT_THRESHOLDS["concrescence_warning"],
            "strain_warning":       _SCOTFORD_DEFAULT_THRESHOLDS["strain_warning"],
            "strain_critical":      _SCOTFORD_DEFAULT_THRESHOLDS["strain_critical"],
        }

    def get_escalation_rules(self) -> List[Dict[str, Any]]:
        if self._loaded:
            try:
                return list(self._loaded["escalation"].get("escalation_rules", []))
            except (KeyError, TypeError):
                pass
        return []

    def get_tag_map(self) -> Dict[str, Any]:
        if self._loaded:
            try:
                return dict(self._loaded["tag_map"].get("tags", {}))
            except (KeyError, TypeError):
                pass
        return {}

    # ------------------------------------------------------------------
    # Physical relations
    # ------------------------------------------------------------------

    def get_physical_relations(
        self,
        region_id: str,
        mode: str,
    ) -> List[Dict[str, Any]]:
        """
        Return physical relation dicts for a region in a given operating mode.
        Falls back to the __all__ entry if no region-specific or mode-specific
        entry exists.
        """
        mode_key = mode.lower().replace("-", "_").replace(" ", "_")
        if self._loaded:
            try:
                rb = self._loaded["physical_relations"]["relations_by_region"]
                return list(rb.get(region_id, {}).get(mode_key, []))
            except (KeyError, TypeError):
                pass
        region_block = _PHYSICAL_RELATIONS.get(region_id, {})
        return list(region_block.get(mode_key, []))

    # ------------------------------------------------------------------
    # Temporal relations
    # ------------------------------------------------------------------

    def get_temporal_relations(
        self,
        region_id: str,
        mode: str,
    ) -> List[Dict[str, Any]]:
        """
        Return temporal relation dicts for a region in a given operating mode.
        """
        mode_key = mode.lower().replace("-", "_").replace(" ", "_")
        if self._loaded:
            try:
                rb = self._loaded["temporal_relations"]["relations_by_region"]
                return list(rb.get(region_id, {}).get(mode_key, []))
            except (KeyError, TypeError):
                pass
        region_block = _TEMPORAL_RELATIONS.get(region_id, {})
        return list(region_block.get(mode_key, []))

    # ------------------------------------------------------------------
    # Mode rules
    # ------------------------------------------------------------------

    def get_mode_rules(
        self,
        mode: str,
        region_id: str,
    ) -> Dict[str, Any]:
        """
        Return mode rules for a given mode + region combination.
        Region-specific rules override the __all__ fallback.
        Returns empty dict if no rules are declared.
        """
        mode_key = mode.lower().replace("-", "_").replace(" ", "_")
        if self._loaded:
            try:
                modes_data = self._loaded["modes"]["modes"]
                mode_block = modes_data.get(mode_key, {})
                region_rules = mode_block.get("region_rules", {})
                if region_id in region_rules:
                    base = dict(region_rules.get("__all__", {}))
                    base.update(region_rules[region_id])
                    return base
                return dict(region_rules.get("__all__", {}))
            except (KeyError, TypeError):
                pass
        mode_block = _MODE_RULES.get(mode_key, {})
        # Region-specific rules take precedence over the wildcard
        if region_id in mode_block:
            return dict(mode_block[region_id])
        return dict(mode_block.get("__all__", {}))

    # ------------------------------------------------------------------
    # Region access
    # ------------------------------------------------------------------

    def list_region_ids(self) -> List[str]:
        return [r.region_id for r in self._regions]

    @property
    def regions(self) -> List[PlantRegion]:
        return list(self._regions)

    # ------------------------------------------------------------------
    # Coherence configuration
    # ------------------------------------------------------------------

    @property
    def default_weights(self) -> Dict[str, float]:
        return dict(_SCOTFORD_DEFAULT_WEIGHTS)

    @property
    def thresholds(self) -> Dict[str, float]:
        return dict(_SCOTFORD_DEFAULT_THRESHOLDS)

    # ------------------------------------------------------------------
    # Audit summary
    # ------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return {
            **scotford_profile_dict(),
            "region_count": len(self._regions),
            "regions":      self.list_region_ids(),
            "profile_class": "ScotfordProfile",
        }


def get_scotford_profile() -> ScotfordProfile:
    """
    Return a compiled ScotfordProfile instance.

    Tries to load profile data from the scotford/profile_data/ JSON files.
    Falls back silently to the hard-coded defaults if any file is missing or
    the loader package is not importable.
    """
    # profiles/scotford/ is added directly to sys.path by conftest, so the flat
    # import works.  Avoid "from scotford.loader import …" — site_profiles/scotford.py
    # shadows the scotford package on sys.path, causing an "not a package" error.
    try:
        from loader import load_scotford_profile_data as _load
        loaded_data = _load()
        return ScotfordProfile(loaded_data=loaded_data)
    except Exception:
        return ScotfordProfile()
