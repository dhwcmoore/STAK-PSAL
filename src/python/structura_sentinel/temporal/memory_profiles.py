"""
temporal/memory_profiles.py — Structura Sentinel

SII memory profiles for the four-component temporal memory model.

Each profile parameterises:
  short_alpha      — EWMA smoothing factor for short-term memory (0 < α < 1)
  long_alpha       — EWMA smoothing factor for long-term memory  (short < long < 1)
  burst_threshold  — absolute level above which a shock registers in burst memory
  burst_decay      — exponential decay rate for burst memory (0 < δ < 1)
  recurrence_similarity_threshold — minimum Pearson r to count as a recurrence event

Public profiles
---------------
  NO_SII_MEMORY           — all components zeroed; SII computes with no memory.
  TEP_MEMORY_PROFILE_V1   — calibrated defaults for the Tennessee Eastman Process.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SIIMemoryProfile:
    name: str
    short_alpha: float
    long_alpha: float
    burst_threshold: float
    burst_decay: float
    recurrence_similarity_threshold: float


# ── profiles ──────────────────────────────────────────────────────────────────

NO_SII_MEMORY = SIIMemoryProfile(
    name="no_memory",
    short_alpha=0.0,
    long_alpha=0.0,
    burst_threshold=float("inf"),
    burst_decay=0.0,
    recurrence_similarity_threshold=2.0,   # unreachable — disables recurrence
)

TEP_MEMORY_PROFILE_V1 = SIIMemoryProfile(
    name="tep_v1",
    short_alpha=0.65,
    long_alpha=0.85,
    burst_threshold=1.5,
    burst_decay=0.70,
    recurrence_similarity_threshold=0.90,
)
