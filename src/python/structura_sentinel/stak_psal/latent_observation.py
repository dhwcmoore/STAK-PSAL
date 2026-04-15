from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
import json


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Provenance:
    """
    Audit metadata carried alongside the witness.

    Rational-valued fields are kept as strings to avoid accidental float
    normalisation at the JSON boundary.
    """
    projection_version: int
    threshold:          str
    padding_delta:      str
    min_confidence:     str
    max_time_delta:     int
    ledger_width:       str

    def to_json_dict(self) -> Dict[str, Any]:
        return {
            "projection_version": self.projection_version,
            "threshold":          self.threshold,
            "padding_delta":      self.padding_delta,
            "min_confidence":     self.min_confidence,
            "max_time_delta":     self.max_time_delta,
            "ledger_width":       self.ledger_width,
        }


# ---------------------------------------------------------------------------
# Latent graph observation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LatentNode:
    """A node in the latent relational graph emitted by the TGNN layer."""
    node_id:    str
    embedding:  Tuple[float, ...] = ()
    confidence: Optional[float]   = None
    attributes: Mapping[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> Dict[str, Any]:
        return {
            "node_id":    self.node_id,
            "embedding":  list(self.embedding),
            "confidence": self.confidence,
            "attributes": dict(self.attributes),
        }


@dataclass(frozen=True)
class LatentEdge:
    """A boundary/relation between two latent nodes."""
    source:     str
    target:     str
    weight:     Optional[float]   = None
    relation:   Optional[str]     = None
    confidence: Optional[float]   = None
    attributes: Mapping[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> Dict[str, Any]:
        return {
            "source":     self.source,
            "target":     self.target,
            "weight":     self.weight,
            "relation":   self.relation,
            "confidence": self.confidence,
            "attributes": dict(self.attributes),
        }


@dataclass(frozen=True)
class LatentObservation:
    """
    A single emitted graph-shaped observation from the TGNN side.

    This structure is intentionally richer than the witness itself.
    The witness is a compact theorem-facing summary derived from this.
    """
    observation_id:      str
    timestamp:           int
    nodes:               Tuple[LatentNode, ...]
    edges:               Tuple[LatentEdge, ...]
    projection_version:  int
    source_model:        str                  = "tgnn_stub"
    notes:               Optional[str]        = None
    precomputed_beta0:   Optional[int]        = None
    precomputed_beta1:   Optional[int]        = None
    metadata:            Mapping[str, Any]    = field(default_factory=dict)

    def node_count(self) -> int:
        return len(self.nodes)

    def edge_count(self) -> int:
        return len(self.edges)

    def to_json_dict(self) -> Dict[str, Any]:
        return {
            "observation_id":     self.observation_id,
            "timestamp":          self.timestamp,
            "nodes":              [n.to_json_dict() for n in self.nodes],
            "edges":              [e.to_json_dict() for e in self.edges],
            "projection_version": self.projection_version,
            "source_model":       self.source_model,
            "notes":              self.notes,
            "precomputed_beta0":  self.precomputed_beta0,
            "precomputed_beta1":  self.precomputed_beta1,
            "metadata":           dict(self.metadata),
        }


# ---------------------------------------------------------------------------
# Witness-facing projection
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WitnessPayload:
    """JSON shape expected by the OCaml witness decoder."""
    R_count: int
    B_count: int
    beta0:   int
    beta1:   int
    prov:    Provenance

    def euler_holds(self) -> bool:
        return self.beta1 + self.R_count == self.B_count + self.beta0

    def to_json_dict(self) -> Dict[str, Any]:
        return {
            "R_count": self.R_count,
            "B_count": self.B_count,
            "beta0":   self.beta0,
            "beta1":   self.beta1,
            "prov":    self.prov.to_json_dict(),
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_json_dict(), indent=indent, sort_keys=False)


# ---------------------------------------------------------------------------
# Simple graph utilities for the stub
# ---------------------------------------------------------------------------

class ProjectionError(ValueError):
    pass


def _connected_components(
    node_ids: Sequence[str],
    edges: Sequence[LatentEdge],
) -> int:
    """
    Compute beta0 for a simple undirected graph via BFS.

    This is a stub-level graph computation, not a general homology engine.
    It is adequate for tree/cycle/disconnected toy witnesses.
    """
    if not node_ids:
        return 0

    adjacency: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    for edge in edges:
        if edge.source not in adjacency or edge.target not in adjacency:
            raise ProjectionError(
                f"Edge references unknown node(s): {edge.source!r} -> {edge.target!r}"
            )
        adjacency[edge.source].append(edge.target)
        adjacency[edge.target].append(edge.source)

    seen: set = set()
    components = 0
    for start in node_ids:
        if start in seen:
            continue
        components += 1
        stack = [start]
        seen.add(start)
        while stack:
            cur = stack.pop()
            for nxt in adjacency[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)

    return components


def _beta1_from_graph(num_nodes: int, num_edges: int, beta0: int) -> int:
    """
    For a finite undirected graph: beta1 = |E| - |V| + beta0.

    This is the Euler characteristic rearrangement used by the witness.
    """
    return num_edges - num_nodes + beta0


# ---------------------------------------------------------------------------
# TGNNEmitter stub
# ---------------------------------------------------------------------------

class TGNNEmitter:
    """
    Deterministic stub for a TGNN-style emitter.

    Intended role:
    - accept latent observations
    - derive witness-facing summaries
    - serialise them in the exact shape consumed by the OCaml layer

    This class does not train or infer anything. It is the projection
    boundary between the latent graph layer and the formal kernel.
    """

    def __init__(
        self,
        *,
        threshold:                  str  = "3/5",
        padding_delta:              str  = "1/20",
        min_confidence:             str  = "7/10",
        max_time_delta:             int  = 12,
        ledger_width:               str  = "5/2",
        default_projection_version: int  = 1,
        require_nonnegative_counts: bool = True,
    ) -> None:
        self.threshold                  = threshold
        self.padding_delta              = padding_delta
        self.min_confidence             = min_confidence
        self.max_time_delta             = max_time_delta
        self.ledger_width               = ledger_width
        self.default_projection_version = default_projection_version
        self.require_nonnegative_counts = require_nonnegative_counts

    def make_provenance(self, projection_version: Optional[int] = None) -> Provenance:
        return Provenance(
            projection_version=(
                self.default_projection_version
                if projection_version is None
                else projection_version
            ),
            threshold=self.threshold,
            padding_delta=self.padding_delta,
            min_confidence=self.min_confidence,
            max_time_delta=self.max_time_delta,
            ledger_width=self.ledger_width,
        )

    def emit_observation(
        self,
        *,
        observation_id:     str,
        timestamp:          int,
        nodes:              Iterable[LatentNode],
        edges:              Iterable[LatentEdge],
        projection_version: Optional[int]        = None,
        source_model:       str                  = "tgnn_stub",
        notes:              Optional[str]        = None,
        precomputed_beta0:  Optional[int]        = None,
        precomputed_beta1:  Optional[int]        = None,
        metadata:           Optional[Mapping[str, Any]] = None,
    ) -> LatentObservation:
        """Construct a latent observation from already-available graph material."""
        return LatentObservation(
            observation_id=observation_id,
            timestamp=timestamp,
            nodes=tuple(nodes),
            edges=tuple(edges),
            projection_version=(
                self.default_projection_version
                if projection_version is None
                else projection_version
            ),
            source_model=source_model,
            notes=notes,
            precomputed_beta0=precomputed_beta0,
            precomputed_beta1=precomputed_beta1,
            metadata={} if metadata is None else dict(metadata),
        )

    def project_to_witness(self, obs: LatentObservation) -> WitnessPayload:
        """
        Convert a latent observation into a witness payload.

        Policy:
        - If precomputed Betti numbers are supplied, use them.
        - Otherwise compute beta0 from connected components.
        - Derive beta1 from the Euler identity: |E| - |V| + beta0.

        This is honest and limited. It does not claim general persistent
        homology or higher-dimensional topological invariants.
        """
        node_ids = [node.node_id for node in obs.nodes]
        r_count  = len(node_ids)
        b_count  = len(obs.edges)

        beta0 = (
            obs.precomputed_beta0
            if obs.precomputed_beta0 is not None
            else _connected_components(node_ids, obs.edges)
        )
        beta1 = (
            obs.precomputed_beta1
            if obs.precomputed_beta1 is not None
            else _beta1_from_graph(r_count, b_count, beta0)
        )

        if self.require_nonnegative_counts:
            if any(x < 0 for x in (r_count, b_count, beta0, beta1)):
                raise ProjectionError(
                    "Non-negativity failed: R_count, B_count, beta0, beta1 must all be >= 0"
                )

        witness = WitnessPayload(
            R_count=r_count,
            B_count=b_count,
            beta0=beta0,
            beta1=beta1,
            prov=self.make_provenance(obs.projection_version),
        )

        if not witness.euler_holds():
            raise ProjectionError(
                "Homology soundness failed: beta1 + R_count != B_count + beta0"
            )

        return witness

    def emit_witness_json(self, obs: LatentObservation, *, indent: int = 2) -> str:
        """One-shot projection to theorem-facing JSON."""
        return self.project_to_witness(obs).to_json(indent=indent)

    def emit_bundle(self, obs: LatentObservation) -> Dict[str, Any]:
        """
        Return both the richer observation and the compact witness payload.
        Useful for debugging the trust boundary.
        """
        witness = self.project_to_witness(obs)
        return {
            "latent_observation": obs.to_json_dict(),
            "witness_payload":    witness.to_json_dict(),
        }


# ---------------------------------------------------------------------------
# Example observations
# ---------------------------------------------------------------------------

def _example_tree_observation() -> LatentObservation:
    emitter = TGNNEmitter()
    nodes = [
        LatentNode(node_id="n1", embedding=(0.1, 0.2), confidence=0.95),
        LatentNode(node_id="n2", embedding=(0.0, 0.4), confidence=0.91),
        LatentNode(node_id="n3", embedding=(0.3, 0.6), confidence=0.93),
        LatentNode(node_id="n4", embedding=(0.2, 0.1), confidence=0.88),
    ]
    edges = [
        LatentEdge(source="n1", target="n2", relation="adjacent", confidence=0.89),
        LatentEdge(source="n2", target="n3", relation="adjacent", confidence=0.90),
        LatentEdge(source="n3", target="n4", relation="adjacent", confidence=0.92),
    ]
    return emitter.emit_observation(
        observation_id="obs_tree_001",
        timestamp=1713072000,
        nodes=nodes,
        edges=edges,
        notes="Connected acyclic stub observation",
    )


def _example_cycle_observation() -> LatentObservation:
    emitter = TGNNEmitter()
    nodes = [
        LatentNode(node_id="a"),
        LatentNode(node_id="b"),
        LatentNode(node_id="c"),
        LatentNode(node_id="d"),
    ]
    edges = [
        LatentEdge(source="a", target="b"),
        LatentEdge(source="b", target="c"),
        LatentEdge(source="c", target="d"),
        LatentEdge(source="d", target="a"),
    ]
    return emitter.emit_observation(
        observation_id="obs_cycle_001",
        timestamp=1713072100,
        nodes=nodes,
        edges=edges,
        notes="Connected cyclic stub observation",
    )


if __name__ == "__main__":
    emitter = TGNNEmitter()

    tree_obs = _example_tree_observation()
    print("=== TREE WITNESS JSON ===")
    print(emitter.emit_witness_json(tree_obs))

    cycle_obs = _example_cycle_observation()
    print("\n=== CYCLE WITNESS JSON ===")
    print(emitter.emit_witness_json(cycle_obs))
