"""
domain/region_state.py — Structura Sentinel
Runtime state object for a single named plant region across one evaluation window.

RegionState is the primary data carrier from ingestion through to audit.
Every coherence layer reads from and writes back to this object.
It is NOT a configuration object — it is populated at runtime by the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from occasion import ActualOccasion


@dataclass
class RegionState:
    """
    Runtime representation of a named plant region in one evaluation window.

    Fields are populated in layers as the pipeline progresses:
      1. Pipeline builds the object from bundle observations (node_values, coverage)
      2. Topological coherence layer sets topological_score
      3. Physical coherence layer sets physical_score
      4. Historical coherence layer sets historical_score
      5. Mode coherence layer sets mode_score
      6. Process coherence layer sets process_coherence and strain
      7. Memory kernel sets memory_weighted_strain
      8. Classifier sets labels
      9. Explanation engine populates explanations
    """

    # Identity
    region_id: str
    unit_name: str
    mode: str

    # Runtime observations: latest value per component node
    node_values: Dict[str, float] = field(default_factory=dict)

    # Per-node time series: list of (iso_timestamp, value) pairs, oldest first
    node_histories: Dict[str, List[Tuple[str, float]]] = field(default_factory=dict)

    # Fraction of required sensors observed (0–1)
    coverage: float = 0.0

    # ActualOccasion instances that contributed to this region in this window
    occasions: List[Any] = field(default_factory=list)

    # Coherence scores (0–1, higher = more coherent)
    topological_score: Optional[float] = None
    physical_score: Optional[float] = None
    historical_score: Optional[float] = None
    mode_score: Optional[float] = None

    # Process coherence and its inverse
    process_coherence: Optional[float] = None
    strain: Optional[float] = None

    # Exponentially weighted moving average of strain across windows
    memory_weighted_strain: Optional[float] = None

    # Classifier output
    labels: List[str] = field(default_factory=list)

    # Diagnostics keyed by coherence family
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    # Structured explanations produced by explanation layer
    explanations: List[Dict[str, Any]] = field(default_factory=list)

    def scores_complete(self) -> bool:
        """True when all four coherence layers have populated their score."""
        return all(s is not None for s in (
            self.topological_score,
            self.physical_score,
            self.historical_score,
            self.mode_score,
        ))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "region_id": self.region_id,
            "unit_name": self.unit_name,
            "mode": self.mode,
            "coverage": round(self.coverage, 4),
            "scores": {
                "topological": round(self.topological_score, 4) if self.topological_score is not None else None,
                "physical":    round(self.physical_score, 4)    if self.physical_score    is not None else None,
                "historical":  round(self.historical_score, 4)  if self.historical_score  is not None else None,
                "mode":        round(self.mode_score, 4)        if self.mode_score        is not None else None,
            },
            "process_coherence":      round(self.process_coherence, 4)      if self.process_coherence      is not None else None,
            "strain":                 round(self.strain, 4)                 if self.strain                 is not None else None,
            "memory_weighted_strain": round(self.memory_weighted_strain, 4) if self.memory_weighted_strain is not None else None,
            "labels":      self.labels,
            "diagnostics": self.diagnostics,
            "explanations": self.explanations,
        }
