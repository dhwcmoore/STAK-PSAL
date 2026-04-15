from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Mapping

from structura_sentinel.stak_psal.latent_observation import (
    LatentEdge,
    LatentNode,
    LatentObservation,
    ProjectionError,
    TGNNEmitter,
)


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------

def _require_field(obj: Mapping[str, Any], name: str) -> Any:
    if name not in obj:
        raise ValueError(f"Missing required field: {name!r}")
    return obj[name]


def _parse_node(raw: Mapping[str, Any]) -> LatentNode:
    node_id = _require_field(raw, "node_id")
    if not isinstance(node_id, str):
        raise ValueError("node_id must be a string")
    embedding = tuple(raw.get("embedding", ()))
    confidence = raw.get("confidence")
    attributes = raw.get("attributes", {})
    if not isinstance(attributes, dict):
        raise ValueError(f"attributes for node {node_id!r} must be an object")
    return LatentNode(
        node_id=node_id,
        embedding=embedding,
        confidence=confidence,
        attributes=attributes,
    )


def _parse_edge(raw: Mapping[str, Any]) -> LatentEdge:
    source = _require_field(raw, "source")
    target = _require_field(raw, "target")
    if not isinstance(source, str) or not isinstance(target, str):
        raise ValueError("edge source and target must be strings")
    attributes = raw.get("attributes", {})
    if not isinstance(attributes, dict):
        raise ValueError(
            f"attributes for edge {source!r} -> {target!r} must be an object"
        )
    return LatentEdge(
        source=source,
        target=target,
        weight=raw.get("weight"),
        relation=raw.get("relation"),
        confidence=raw.get("confidence"),
        attributes=attributes,
    )


def load_latent_observation(path: Path) -> LatentObservation:
    data = json.loads(path.read_text(encoding="utf-8"))

    observation_id    = _require_field(data, "observation_id")
    timestamp         = _require_field(data, "timestamp")
    projection_version = _require_field(data, "projection_version")

    if not isinstance(observation_id, str):
        raise ValueError("observation_id must be a string")
    if not isinstance(timestamp, int):
        raise ValueError("timestamp must be an integer")
    if not isinstance(projection_version, int):
        raise ValueError("projection_version must be an integer")

    raw_nodes = _require_field(data, "nodes")
    raw_edges = _require_field(data, "edges")
    if not isinstance(raw_nodes, list):
        raise ValueError("nodes must be a list")
    if not isinstance(raw_edges, list):
        raise ValueError("edges must be a list")

    source_model       = data.get("source_model", "tgnn_stub")
    notes              = data.get("notes")
    precomputed_beta0  = data.get("precomputed_beta0")
    precomputed_beta1  = data.get("precomputed_beta1")
    metadata           = data.get("metadata", {})

    if not isinstance(source_model, str):
        raise ValueError("source_model must be a string")
    if notes is not None and not isinstance(notes, str):
        raise ValueError("notes must be a string or null")
    if precomputed_beta0 is not None and not isinstance(precomputed_beta0, int):
        raise ValueError("precomputed_beta0 must be an integer or null")
    if precomputed_beta1 is not None and not isinstance(precomputed_beta1, int):
        raise ValueError("precomputed_beta1 must be an integer or null")
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object")

    return LatentObservation(
        observation_id=observation_id,
        timestamp=timestamp,
        nodes=tuple(_parse_node(n) for n in raw_nodes),
        edges=tuple(_parse_edge(e) for e in raw_edges),
        projection_version=projection_version,
        source_model=source_model,
        notes=notes,
        precomputed_beta0=precomputed_beta0,
        precomputed_beta1=precomputed_beta1,
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Project a latent TGNN-style observation into a STAK witness JSON payload."
        )
    )
    parser.add_argument("--input",  required=True,
                        help="Path to latent observation JSON file.")
    parser.add_argument("--output", required=True,
                        help="Path to write the witness JSON file.")
    parser.add_argument("--emit-bundle", action="store_true",
                        help="Write a bundle with both latent_observation and witness_payload.")
    parser.add_argument("--threshold",       default="3/5",
                        help="Provenance threshold as a rational string.")
    parser.add_argument("--padding-delta",   default="1/20",
                        help="Provenance padding_delta as a rational string.")
    parser.add_argument("--min-confidence",  default="7/10",
                        help="Provenance min_confidence as a rational string.")
    parser.add_argument("--max-time-delta",  default=12, type=int,
                        help="Provenance max_time_delta as an integer.")
    parser.add_argument("--ledger-width",    default="5/2",
                        help="Provenance ledger_width as a rational string.")
    parser.add_argument("--projection-version", default=None, type=int,
                        help="Override observation projection_version in emitted provenance.")
    parser.add_argument("--allow-negative", action="store_true",
                        help="Allow negative counts (weakens the boundary discipline).")
    return parser


def main() -> int:
    args = build_argument_parser().parse_args()
    input_path  = Path(args.input)
    output_path = Path(args.output)

    try:
        obs = load_latent_observation(input_path)

        emitter = TGNNEmitter(
            threshold=args.threshold,
            padding_delta=args.padding_delta,
            min_confidence=args.min_confidence,
            max_time_delta=args.max_time_delta,
            ledger_width=args.ledger_width,
            default_projection_version=(
                obs.projection_version
                if args.projection_version is None
                else args.projection_version
            ),
            require_nonnegative_counts=not args.allow_negative,
        )

        if args.emit_bundle:
            payload: Dict[str, Any] = emitter.emit_bundle(obs)
        else:
            payload = emitter.project_to_witness(obs).to_json_dict()

        write_json(output_path, payload)
        print(f"Wrote STAK witness payload to {output_path}")
        return 0

    except (ValueError, ProjectionError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
