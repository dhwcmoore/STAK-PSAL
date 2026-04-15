"""
fusion/global_concrescence.py — System-level concrescence aggregation.

Takes per-region ConcrescenceResult objects and the RegionGraph, and produces
a GlobalConcrescenceResult that captures:

  1. Network-weighted concrescence
       Weighted mean of region concrescences, weighted by criticality.
       This is the "how well is the system holding together overall" number.

  2. Topological invariant (min-link product)
       Product of concrescences along the most-critical path.
       A single weak link on a critical path drags this hard.

  3. Propagation risk vector
       For each region: how much strain is arriving from upstream.

  4. Coupled collapse detection
       Identifies region pairs where both are strained AND are strongly coupled.
       This is the SJ_CoupledEscalationRisk precursor.

  5. Global strain and rupture tendency

Public API
----------
compute_global_concrescence(
    region_results, region_graph, criticality_map, rupture_params
) -> GlobalConcrescenceResult
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from concrescence_result import ConcrescenceResult


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class GlobalConcrescenceResult:
    """
    System-level coherence synthesis across all regions.

    Fields
    ------
    network_concrescence : float
        Criticality-weighted mean of region concrescences.
    min_link_concrescence : float
        Minimum concrescence across all regions (weakest link).
    topological_invariant : float
        Product of concrescences along the highest-weight coupling path.
        One near-zero region on a critical path dominates.
    global_strain : float
        1 - network_concrescence.
    global_rupture_tendency : float
        Sigmoid function of global_strain.
    propagation_risks : Dict[str, float]
        {region_id: upstream_propagation_risk} for each region.
    coupled_collapse_pairs : List[Tuple[str, str]]
        Region pairs where both are strained (strain > threshold) and
        coupling weight is above threshold.
    weakest_region : str
        Region ID with lowest concrescence.
    dominant_failure_channel : str
        Which channel (topological/physical/historical/mode) has the
        lowest mean score across all regions.
    region_contributions : Dict[str, float]
        {region_id: contribution_to_global} — criticality-normalised weight.
    diagnostics : dict
    """

    network_concrescence: float
    min_link_concrescence: float
    topological_invariant: float
    global_strain: float
    global_rupture_tendency: float
    propagation_risks: Dict[str, float] = field(default_factory=dict)
    coupled_collapse_pairs: List[Tuple[str, str]] = field(default_factory=list)
    weakest_region: str = ""
    dominant_failure_channel: str = ""
    region_contributions: Dict[str, float] = field(default_factory=dict)
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "network_concrescence":    round(self.network_concrescence, 4),
            "min_link_concrescence":   round(self.min_link_concrescence, 4),
            "topological_invariant":   round(self.topological_invariant, 4),
            "global_strain":           round(self.global_strain, 4),
            "global_rupture_tendency": round(self.global_rupture_tendency, 4),
            "propagation_risks":       {k: round(v, 4) for k, v in self.propagation_risks.items()},
            "coupled_collapse_pairs":  [list(p) for p in self.coupled_collapse_pairs],
            "weakest_region":          self.weakest_region,
            "dominant_failure_channel": self.dominant_failure_channel,
            "region_contributions":    {k: round(v, 4) for k, v in self.region_contributions.items()},
            "diagnostics":             self.diagnostics,
        }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _find_critical_path(region_graph, criticality_map: Dict[str, float]) -> List[str]:
    """
    Return the ordered list of region IDs forming the highest total-weight path.
    Uses a simple greedy walk from the highest-criticality source.

    This is not full Dijkstra — it's a first-order approximation for
    plants with few (< 20) regions.
    """
    if not region_graph.nodes:
        return []

    # Start from the highest-criticality node
    start = max(
        region_graph.nodes,
        key=lambda r: criticality_map.get(r, 0.5),
    )

    visited = set()
    path = [start]
    visited.add(start)

    current = start
    while True:
        edges = region_graph.edges_from(current)
        if not edges:
            break
        # Follow the highest-weight edge not yet in path
        best = max(
            (e for e in edges if e.target not in visited),
            key=lambda e: e.weight,
            default=None,
        )
        if best is None:
            break
        path.append(best.target)
        visited.add(best.target)
        current = best.target

    return path


def _topological_invariant(
    path: List[str],
    concrescence_map: Dict[str, float],
) -> float:
    """
    Product of concrescences along path.
    Empty path → 1.0.  Single node → its concrescence.
    """
    if not path:
        return 1.0
    product = 1.0
    for region_id in path:
        c = concrescence_map.get(region_id, 1.0)
        product *= max(1e-9, c)
    return product


def _dominant_failure_channel(
    region_results: Dict[str, ConcrescenceResult],
) -> str:
    """
    Return the channel name with the lowest mean score across all regions.
    """
    channel_sums: Dict[str, float] = {
        "topological": 0.0,
        "physical": 0.0,
        "historical": 0.0,
        "mode": 0.0,
    }
    n = len(region_results)
    if n == 0:
        return "unknown"

    for cr in region_results.values():
        for ch in channel_sums:
            channel_sums[ch] += cr.components.get(ch, 1.0)

    means = {ch: total / n for ch, total in channel_sums.items()}
    return min(means, key=means.get)


def _coupled_collapse_pairs(
    region_results: Dict[str, ConcrescenceResult],
    region_graph,
    strain_threshold: float = 0.35,
    coupling_threshold: float = 0.50,
) -> List[Tuple[str, str]]:
    """
    Find pairs (r1, r2) where:
      - strain(r1) > strain_threshold
      - strain(r2) > strain_threshold
      - coupling_weight(r1, r2) > coupling_threshold
    """
    pairs = []
    strained = {
        rid for rid, cr in region_results.items()
        if cr.strain > strain_threshold
    }
    for r1 in strained:
        for r2 in strained:
            if r1 < r2:   # avoid duplicates
                w = region_graph.coupling_weight(r1, r2)
                if w > coupling_threshold:
                    pairs.append((r1, r2))
    return pairs


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------

def compute_global_concrescence(
    region_results: Dict[str, ConcrescenceResult],
    region_graph,
    criticality_map: Optional[Dict[str, float]] = None,
    rupture_params: Optional[Dict[str, float]] = None,
    coupled_strain_threshold: float = 0.35,
    coupled_coupling_threshold: float = 0.50,
) -> GlobalConcrescenceResult:
    """
    Compute system-level concrescence from per-region results.

    Parameters
    ----------
    region_results : dict
        {region_id: ConcrescenceResult}
    region_graph : RegionGraph
        Inter-region coupling graph.
    criticality_map : dict, optional
        {region_id: criticality_weight (0–1)}.  Defaults to uniform 1.0.
    rupture_params : dict, optional
        {"a": float, "b": float} for global rupture tendency.
    coupled_strain_threshold : float
        Strain level above which a region is considered "strained" for
        coupled-collapse detection.
    coupled_coupling_threshold : float
        Edge weight above which two strained regions are a coupled-collapse pair.

    Returns
    -------
    GlobalConcrescenceResult
    """
    rp = rupture_params or {"a": 0.7, "b": 0.3}

    if not region_results:
        return GlobalConcrescenceResult(
            network_concrescence=1.0,
            min_link_concrescence=1.0,
            topological_invariant=1.0,
            global_strain=0.0,
            global_rupture_tendency=0.0,
        )

    crit = criticality_map or {}
    concrescence_map = {rid: cr.concrescence for rid, cr in region_results.items()}

    # --- Network-weighted mean ---
    total_weight = 0.0
    weighted_sum = 0.0
    for rid, cr in region_results.items():
        w = crit.get(rid, 1.0)
        weighted_sum += w * cr.concrescence
        total_weight += w

    network_concrescence = weighted_sum / total_weight if total_weight > 0 else 1.0
    network_concrescence = max(0.0, min(1.0, network_concrescence))

    # --- Min link ---
    min_link = min(cr.concrescence for cr in region_results.values())
    weakest = min(region_results, key=lambda r: region_results[r].concrescence)

    # --- Topological invariant (critical path product) ---
    critical_path = _find_critical_path(region_graph, crit)
    topo_invariant = _topological_invariant(critical_path, concrescence_map)

    # --- Propagation risks ---
    prop_risks = {
        rid: region_graph.propagation_risk(rid, concrescence_map)
        for rid in region_results
    }

    # --- Coupled collapse pairs ---
    coupled_pairs = _coupled_collapse_pairs(
        region_results,
        region_graph,
        strain_threshold=coupled_strain_threshold,
        coupling_threshold=coupled_coupling_threshold,
    )

    # --- Dominant failure channel ---
    dom_channel = _dominant_failure_channel(region_results)

    # --- Region contributions (normalised criticality weights) ---
    contributions = {
        rid: round(crit.get(rid, 1.0) / total_weight, 4) if total_weight > 0 else 0.0
        for rid in region_results
    }

    # --- Global strain and rupture tendency ---
    global_strain = 1.0 - network_concrescence
    # Penalise further if there are coupled collapse pairs
    coupling_penalty = min(0.10, 0.05 * len(coupled_pairs))
    global_strain = min(1.0, global_strain + coupling_penalty)

    # Rupture tendency: weighted by strain and min-link (weakest link bias)
    rupture_input = rp["a"] * global_strain + rp["b"] * (1.0 - min_link)
    global_rupture = _sigmoid(6.0 * (rupture_input - 0.5))

    # --- Diagnostics ---
    diagnostics = {
        "region_count":        len(region_results),
        "critical_path":       critical_path,
        "topo_invariant_path": critical_path,
        "coupling_penalty":    round(coupling_penalty, 4),
        "coupled_pair_count":  len(coupled_pairs),
        "cycle_count":         len(region_graph.detect_cycles()),
        "min_link_region":     weakest,
    }

    return GlobalConcrescenceResult(
        network_concrescence=round(network_concrescence, 6),
        min_link_concrescence=round(min_link, 6),
        topological_invariant=round(topo_invariant, 6),
        global_strain=round(global_strain, 6),
        global_rupture_tendency=round(global_rupture, 6),
        propagation_risks=prop_risks,
        coupled_collapse_pairs=coupled_pairs,
        weakest_region=weakest,
        dominant_failure_channel=dom_channel,
        region_contributions=contributions,
        diagnostics=diagnostics,
    )
