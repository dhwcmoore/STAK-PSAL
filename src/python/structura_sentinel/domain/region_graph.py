"""
domain/region_graph.py — Region adjacency graph with cycle detection.

Captures the structural coupling between named plant regions.  Edges encode
how a disturbance in one region can propagate into another — whether through
shared equipment, common pressure boundary, or material flow.

This is separate from the PlantTopologyModel (which describes component-level
edges).  Here the nodes are regions; edges are inter-region relationships.

Edge types
----------
MATERIAL_FLOW    source feeds material directly into target
PRESSURE_COUPLE  shared pressure boundary — failure in one stresses the other
REDUNDANCY_LINK  backup path — if source is lost, load shifts to target
SHARED_BOUNDARY  common containment or isolation boundary

Public API
----------
RegionGraph
    add_edge(source, target, edge_type, weight)
    neighbours(region_id) -> List[str]
    is_coupled(r1, r2) -> bool
    detect_cycles() -> List[List[str]]
    coupling_path(source, target) -> Optional[List[str]]
    propagation_risk(region_id, concrescence_map) -> float
    to_dict() -> dict

build_scotford_region_graph() -> RegionGraph
    Factory for the Scotford Upgrader region adjacency graph.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# Edge type vocabulary
# ---------------------------------------------------------------------------

MATERIAL_FLOW     = "material_flow"
PRESSURE_COUPLE   = "pressure_couple"
REDUNDANCY_LINK   = "redundancy_link"
SHARED_BOUNDARY   = "shared_boundary"


@dataclass
class RegionEdge:
    source: str
    target: str
    edge_type: str
    weight: float = 1.0        # coupling strength in [0, 1]
    directed: bool = True      # if False, edge is treated as bidirectional
    description: str = ""


# ---------------------------------------------------------------------------
# RegionGraph
# ---------------------------------------------------------------------------

class RegionGraph:
    """
    Directed graph of plant regions with typed, weighted edges.

    Internal representation: adjacency list of RegionEdge objects.
    Supports directed and undirected edges (undirected → two directed edges).
    """

    def __init__(self) -> None:
        # {source_region_id: [RegionEdge, ...]}
        self._adj: Dict[str, List[RegionEdge]] = defaultdict(list)
        self._nodes: Set[str] = set()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def add_node(self, region_id: str) -> None:
        self._nodes.add(region_id)

    def add_edge(
        self,
        source: str,
        target: str,
        edge_type: str = MATERIAL_FLOW,
        weight: float = 1.0,
        directed: bool = True,
        description: str = "",
    ) -> None:
        self._nodes.add(source)
        self._nodes.add(target)
        edge = RegionEdge(source, target, edge_type, weight, directed, description)
        self._adj[source].append(edge)
        if not directed:
            rev = RegionEdge(target, source, edge_type, weight, directed, description)
            self._adj[target].append(rev)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    @property
    def nodes(self) -> List[str]:
        return sorted(self._nodes)

    def neighbours(self, region_id: str) -> List[str]:
        """Regions directly reachable from region_id."""
        return [e.target for e in self._adj.get(region_id, [])]

    def edges_from(self, region_id: str) -> List[RegionEdge]:
        return list(self._adj.get(region_id, []))

    def is_coupled(self, r1: str, r2: str) -> bool:
        """True if there is at least one directed edge r1 → r2."""
        return any(e.target == r2 for e in self._adj.get(r1, []))

    def coupling_weight(self, r1: str, r2: str) -> float:
        """Max weight of all directed edges r1 → r2 (0.0 if none)."""
        weights = [e.weight for e in self._adj.get(r1, []) if e.target == r2]
        return max(weights) if weights else 0.0

    # ------------------------------------------------------------------
    # Path finding (BFS)
    # ------------------------------------------------------------------

    def coupling_path(self, source: str, target: str) -> Optional[List[str]]:
        """
        Shortest directed path from source to target (BFS).
        Returns None if unreachable.
        """
        if source == target:
            return [source]

        visited: Set[str] = {source}
        queue: deque = deque([[source]])

        while queue:
            path = queue.popleft()
            current = path[-1]
            for nbr in self.neighbours(current):
                if nbr == target:
                    return path + [nbr]
                if nbr not in visited:
                    visited.add(nbr)
                    queue.append(path + [nbr])
        return None

    def reachable_from(self, region_id: str) -> Set[str]:
        """All regions reachable from region_id (BFS)."""
        visited: Set[str] = set()
        queue: deque = deque([region_id])
        while queue:
            current = queue.popleft()
            for nbr in self.neighbours(current):
                if nbr not in visited:
                    visited.add(nbr)
                    queue.append(nbr)
        return visited

    # ------------------------------------------------------------------
    # Cycle detection (DFS-based)
    # ------------------------------------------------------------------

    def detect_cycles(self) -> List[List[str]]:
        """
        Find all simple cycles in the directed graph.
        Uses DFS with a recursion stack.

        Returns list of cycles, where each cycle is a list of region_ids
        (the last element connects back to the first).
        """
        cycles: List[List[str]] = []
        visited: Set[str] = set()
        rec_stack: List[str] = []
        path_set: Set[str] = set()

        def dfs(node: str) -> None:
            visited.add(node)
            rec_stack.append(node)
            path_set.add(node)

            for nbr in self.neighbours(node):
                if nbr not in visited:
                    dfs(nbr)
                elif nbr in path_set:
                    # Found a back edge → extract cycle
                    idx = rec_stack.index(nbr)
                    cycle = rec_stack[idx:] + [nbr]
                    cycles.append(cycle)

            rec_stack.pop()
            path_set.discard(node)

        for node in self._nodes:
            if node not in visited:
                dfs(node)

        return cycles

    def has_cycles(self) -> bool:
        return len(self.detect_cycles()) > 0

    # ------------------------------------------------------------------
    # Propagation risk
    # ------------------------------------------------------------------

    def propagation_risk(
        self,
        region_id: str,
        concrescence_map: Dict[str, float],
    ) -> float:
        """
        Compute the propagation risk arriving at region_id from upstream regions.

        For each upstream region R_u with edge (R_u → region_id):
            contribution = (1 - C(R_u)) * edge_weight

        Returns the maximum contribution across all upstream regions.
        A value near 1.0 means a heavily strained upstream is strongly coupled here.

        This is not a full diffusion model — it is a first-order coupling signal.
        """
        max_risk = 0.0
        for src, edges in self._adj.items():
            for edge in edges:
                if edge.target == region_id:
                    upstream_strain = 1.0 - concrescence_map.get(src, 1.0)
                    risk = upstream_strain * edge.weight
                    max_risk = max(max_risk, risk)
        return round(max_risk, 6)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        edges = []
        for src, edge_list in self._adj.items():
            for e in edge_list:
                edges.append({
                    "source":      e.source,
                    "target":      e.target,
                    "edge_type":   e.edge_type,
                    "weight":      e.weight,
                    "directed":    e.directed,
                    "description": e.description,
                })
        return {
            "nodes":       self.nodes,
            "edges":       edges,
            "cycle_count": len(self.detect_cycles()),
        }


# ---------------------------------------------------------------------------
# Scotford factory
# ---------------------------------------------------------------------------

def build_scotford_region_graph() -> RegionGraph:
    """
    Build the inter-region coupling graph for the Scotford Hydrocracker-01 unit.

    HC01-FeedLoop → HC01-HighPressure
        Feed enters the high-pressure zone via P-204A/B. Feed-loop instability
        directly loads the HP zone.

    HC01-HighPressure → HC01-Containment
        Overpressure in the HP zone propagates to the containment boundary.
        This is the primary risk path.

    HC01-HighPressure ↔ HC01-RecycleLoop
        Hydrogen recycle is a pressure-coupled bidirectional path.
        HP zone pressure affects recycle, and recycle affects HP zone.

    HC01-RecycleLoop → HC01-FeedLoop
        Recycle instability (K-301A/B) can cause feed-path perturbations.

    HT01-FeedLoop → HC01-FeedLoop
        Hydrotreater output feeds the hydrocracker. Reduced HT throughput
        degrades HC feed quality and volume.
    """
    g = RegionGraph()

    # Feed → High Pressure (material flow, strong coupling)
    g.add_edge(
        "HC01-FeedLoop", "HC01-HighPressure",
        edge_type=MATERIAL_FLOW,
        weight=0.85,
        directed=True,
        description="Feed pump output pressurises the HP reactor zone",
    )

    # High Pressure → Containment (pressure coupling, maximum weight)
    g.add_edge(
        "HC01-HighPressure", "HC01-Containment",
        edge_type=PRESSURE_COUPLE,
        weight=1.00,
        directed=True,
        description="HP zone overpressure propagates to containment boundary",
    )

    # High Pressure ↔ Recycle Loop (bidirectional pressure coupling)
    g.add_edge(
        "HC01-HighPressure", "HC01-RecycleLoop",
        edge_type=PRESSURE_COUPLE,
        weight=0.70,
        directed=False,   # bidirectional
        description="Hydrogen recycle loop is pressure-coupled to HP zone",
    )

    # Recycle Loop → Feed Loop (instability feedback)
    g.add_edge(
        "HC01-RecycleLoop", "HC01-FeedLoop",
        edge_type=MATERIAL_FLOW,
        weight=0.40,
        directed=True,
        description="Recycle compressor instability creates feed-path perturbations",
    )

    # Hydrotreater feed → Hydrocracker feed (upstream supply coupling)
    g.add_edge(
        "HT01-FeedLoop", "HC01-FeedLoop",
        edge_type=MATERIAL_FLOW,
        weight=0.55,
        directed=True,
        description="Hydrotreater output feeds hydrocracker; HT degradation reduces HC feed quality",
    )

    return g
