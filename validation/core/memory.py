"""
validation/core/memory.py

Memory profile definitions for the coupled runner.

Two profiles are defined:
  NO_MEMORY_PROFILE   — disables temporal memory; pure topology-stress thresholding.
  TEP_MEMORY_PROFILE_V1 — two-component memory active:
      short_memory  exponential kernel on cp_energy_series
      long_memory   Caputo fractional-integral kernel on per-window stress series
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MemoryComponentSpec:
    name: str
    component_type: str
    observable_name: str
    kernel_type: str
    influence_targets: list[str]
    params: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    weight: float = 1.0


@dataclass
class MemoryProfile:
    name: str
    components: list[MemoryComponentSpec] = field(default_factory=list)

    def is_active(self) -> bool:
        return len(self.components) > 0


# ─── profiles ─────────────────────────────────────────────────────────────────

NO_MEMORY_PROFILE = MemoryProfile(name="no_memory", components=[])

TEP_MEMORY_PROFILE_V1 = MemoryProfile(
    name="tep_memory_v1",
    components=[
        MemoryComponentSpec(
            name="short_memory",
            component_type="short_memory",
            observable_name="cp_energy_series",
            kernel_type="exponential",
            influence_targets=["threshold_modulation", "transient_break"],
            params={"decay_rate": 0.95},
            metadata={"component_metadata": {}, "observable_metadata": {}, "weight": 1.0},
            weight=1.0,
        ),
        MemoryComponentSpec(
            name="long_memory",
            component_type="long_memory",
            observable_name="stress_series",
            kernel_type="caputo",
            influence_targets=["persistent_weakening", "final_fusion"],
            params={"alpha": 0.5},
            metadata={"component_metadata": {}, "observable_metadata": {}, "weight": 1.0},
            weight=1.0,
        ),
    ],
)
