"""
domain/occasion.py — Structura Sentinel
Typed representation of a single tagged observation as a process occasion.

ActualOccasion is a richer wrapper around a raw TaggedObservation that carries
the semantic type, provenance, and quality information needed for coherence scoring.
It is the domain-layer unit of analysis, distinct from the schema-layer TaggedObservation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class ActualOccasion:
    """
    A single tagged sensor reading elevated to a process-meaningful occasion.

    Wraps the raw observation with:
      - a semantic type string (e.g. "pressure_reading", "valve_state_transition")
      - region and node membership
      - mode context at time of observation
      - quality assessment
      - provenance metadata

    The ActualOccasion is the atom that coherence layers reason over.
    Multiple occasions from the same sensor in one window form a micro-history.
    """

    tag: str                    # Canonical sensor tag, e.g. "PT-8812"
    node_id: str                # Component this observation belongs to, e.g. "R-101"
    region_id: str              # Region this node is a member of
    semantic_type: str          # e.g. "pressure_reading", "flow_reading", "valve_state"
    timestamp: str              # ISO-8601 string
    value: Any                  # Numeric or boolean measurement value
    mode: str                   # Operating mode at time of observation

    quality: Dict[str, Any] = field(default_factory=dict)
    # e.g. {"status": "good", "confidence": 0.97, "source": "historian"}

    provenance: Dict[str, Any] = field(default_factory=dict)
    # e.g. {"ingestion_adapter": "CSVHistorianAdapter", "raw_tag": "HC1_PT_8812"}

    def is_good_quality(self) -> bool:
        return self.quality.get("status", "good") == "good"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag":           self.tag,
            "node_id":       self.node_id,
            "region_id":     self.region_id,
            "semantic_type": self.semantic_type,
            "timestamp":     self.timestamp,
            "value":         self.value,
            "mode":          self.mode,
            "quality":       self.quality,
            "provenance":    self.provenance,
        }
