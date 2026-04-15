"""
topology/topo_coherence.py — Structura Sentinel
Per-region topological coherence scoring.

Delegates to the whole-plant StructuralAnalyser result and projects a
0–1 topological score per region.  A region is only penalised if its own
components or paths have confirmed faults — not just because the plant-level
topology comparison flagged it as disconnected (which can happen when the
bundle doen't include all of the regions components in the topology metadata).

Public API
----------
    compute_topological_coherence(region_state, structural_result, context)
        -> {"score": float, "diagnostics": dict}
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from domain.region_state import RegionState
    from structure.structural_analysis import StructuralAnalysisResult


# ---------------------------------------------------------------------------
# Default weight: how much a region's affected status raises the penalty
# ---------------------------------------------------------------------------

_REGION_AFFECTED_WEIGHT = 1.0   # full penalty if region is directly in affected list
_REGION_ADJACENT_WEIGHT = 0.4   # partial penalty if only adjacent regions are affected


def compute_topological_coherence(
    region_state: "RegionState",
    structural_result: "StructuralAnalysisResult",
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Derive a per-region topological coherence score.

    Score: 1.0 = fully coherent topology, 0.0 = fully broken.
    Converts the whole-plant invariant_score (0–10) and applies
    a region-specific penalty based on confirmed component/path faults.
    """
    context = context or {}
    return _structural_topology_adapter(region_state, structural_result, context)


# ---------------------------------------------------------------------------

def _structural_topology_adapter(
    region_state: "RegionState",
    structural_result: "StructuralAnalysisResult",
    context: Dict[str, Any],
) -> Dict[str, Any]:
    region_id = region_state.region_id
    region_nodes = set(region_state.node_values.keys())

    # Is this region directly named in the whole-plant affected list?
    directly_affected = region_id in structural_result.affected_regions

    # Are any of the region's own component nodes in the affected component list?
    affected_components = set(structural_result.affected_components)
    component_overlap = region_nodes & affected_components
    partially_affected = bool(component_overlap) and not directly_affected

    # Check for confirmed faults vs the disconnected_regions heuristic which fires
    # when a region's components are simply absent from the bundle topology —
    # that's a data-coverage gap, not an actual structural fault.
    path_overlap = any(
        e.source in region_nodes or e.target in region_nodes
        for e in list(structural_result.lost_material_paths)
               + list(structural_result.lost_relief_paths)
    )
    confirmed_fault = bool(component_overlap) or path_overlap

    # Convert whole-plant invariant_score (0–10) to a 0–1 base disruption level
    base_disruption = min(1.0, structural_result.invariant_score / 10.0)

    # Apply region-specific weighting
    if directly_affected and confirmed_fault:
        # Confirmed structural fault touches this region's own components/paths
        disruption = base_disruption * _REGION_AFFECTED_WEIGHT
    elif partially_affected:
        disruption = base_disruption * _REGION_ADJACENT_WEIGHT
    elif directly_affected:
        # Region is "disconnected" only because its components aren't in the
        # bundle topology model — not a confirmed fault.  Score by coverage.
        coverage = getattr(region_state, "coverage", 1.0)
        disruption = base_disruption * 0.1 * (1.0 - coverage)
    else:
        # Region is not named and has no component overlap — minimal exposure
        disruption = base_disruption * 0.1

    score = max(0.0, min(1.0, 1.0 - disruption))

    # Map computed score to a region-level judgement.
    # We dont forward the whole-plant judgement here — it can be misleading when
    # the bundle is missing components for some regions.
    if score >= 0.90:
        region_judgement = "SJ_Normal"
    elif score >= 0.70:
        region_judgement = "SJ_TopologicalWarning"
    elif score >= 0.50:
        region_judgement = "SJ_TopologicalAlert"
    else:
        # genuinely low — use the plant-level judgement
        region_judgement = structural_result.primary_judgement.value

    diagnostics = {
        "primary_judgement":   region_judgement,
        "secondary_judgements": [],
        "whole_plant_primary_judgement": structural_result.primary_judgement.value,
        "directly_affected":   directly_affected,
        "partially_affected":  partially_affected,
        "overlapping_components": sorted(component_overlap),
        "whole_plant_invariant_score": round(structural_result.invariant_score, 4),
        "cycle_penalty": getattr(structural_result, "_cycle_penalty", None),
        "lost_material_paths": [
            {"source": e.source, "target": e.target}
            for e in structural_result.lost_material_paths
            if e.source in region_nodes or e.target in region_nodes
        ],
        "lost_relief_paths": [
            {"source": e.source, "target": e.target}
            for e in structural_result.lost_relief_paths
            if e.source in region_nodes or e.target in region_nodes
        ],
    }

    return {"score": score, "diagnostics": diagnostics}
