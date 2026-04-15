"""
scripts/run_stak_demo.py

End-to-end STAK-PSAL demo: latent observation → witness projection → classification.

The classification logic mirrors the Rocq theorem exactly:
  admissible  iff  beta0 == 1 and beta1 == 0
  ViolatesAcyclicity      if beta0 == 1 and beta1 != 0
  ViolatesConnectedness   if beta0 != 1

Run from repo root:
    python scripts/run_stak_demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "python"))

from structura_sentinel.stak_psal.latent_observation import (
    LatentEdge,
    LatentNode,
    ProjectionError,
    TGNNEmitter,
    WitnessPayload,
)


# ---------------------------------------------------------------------------
# Observation generators
# ---------------------------------------------------------------------------

def generate_tree_observation(emitter: TGNNEmitter):
    nodes = [LatentNode(f"n{i+1}") for i in range(4)]
    edges = [
        LatentEdge("n1", "n2"),
        LatentEdge("n2", "n3"),
        LatentEdge("n3", "n4"),
    ]
    return emitter.emit_observation(
        observation_id="tree_example",
        timestamp=0,
        nodes=nodes,
        edges=edges,
        notes="Tree observation",
    )


def generate_cycle_observation(emitter: TGNNEmitter):
    nodes = [LatentNode(f"n{i+1}") for i in range(4)]
    edges = [
        LatentEdge("n1", "n2"),
        LatentEdge("n2", "n3"),
        LatentEdge("n3", "n4"),
        LatentEdge("n4", "n1"),
    ]
    return emitter.emit_observation(
        observation_id="cycle_example",
        timestamp=0,
        nodes=nodes,
        edges=edges,
        notes="Cycle observation",
    )


def generate_disconnected_observation(emitter: TGNNEmitter):
    nodes = [LatentNode(f"n{i+1}") for i in range(4)]
    edges = [
        LatentEdge("n1", "n2"),
        LatentEdge("n3", "n4"),
    ]
    return emitter.emit_observation(
        observation_id="disconnected_example",
        timestamp=0,
        nodes=nodes,
        edges=edges,
        notes="Disconnected observation",
    )


# ---------------------------------------------------------------------------
# Classification — mirrors the Rocq structural_negation_detected theorem
# ---------------------------------------------------------------------------

def classify_witness(witness: WitnessPayload) -> str:
    if witness.beta0 == 1 and witness.beta1 == 0:
        return "admissible"
    elif witness.beta0 != 1:
        return "violation: ViolatesConnectedness"
    else:
        return "violation: ViolatesAcyclicity"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    emitter = TGNNEmitter()

    examples = [
        ("tree",         generate_tree_observation(emitter)),
        ("cycle",        generate_cycle_observation(emitter)),
        ("disconnected", generate_disconnected_observation(emitter)),
    ]

    for case_name, obs in examples:
        try:
            witness = emitter.project_to_witness(obs)
            result = classify_witness(witness)
            print(f"CASE: {case_name}\n→ {result}\n")
        except ProjectionError as exc:
            print(f"CASE: {case_name}\n→ error: {exc}\n")
