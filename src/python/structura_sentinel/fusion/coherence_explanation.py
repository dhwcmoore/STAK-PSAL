"""
fusion/coherence_explanation.py — Human-readable explanation of coherence results.

Produces structured explanations at three levels:

  1. Region-level: why this region's concrescence is what it is
  2. Channel breakdown: T vs P vs H vs M contribution
  3. Memory trace: how historical strain shaped the current value
  4. System-level: global interpretation with propagation context

Explanations are deterministic — same inputs always yield same text.
They are structured dicts (not free text) so they can be rendered in any
format (JSON, PDF, DCS overlay, CLI).

Public API
----------
explain_region(region_state, conc_result, global_result, history_store)
    -> RegionExplanation

explain_system(global_result, region_explanations, mode)
    -> SystemExplanation
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Explanation dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ChannelExplanation:
    channel: str                    # "topological" | "physical" | "historical" | "mode"
    score: float                    # fractional-memory smoothed value used in product
    raw_score: float                # unsmoothed raw score from evaluator
    weight: float                   # exponent weight in concrescence product
    contribution: float             # score^weight — this channel's multiplicative share
    status: str                     # "ok" | "degraded" | "failing"
    detail: str                     # one-line human explanation


@dataclass
class MemoryTrace:
    history_len: int                # number of historical values available
    gamma: float                    # decay exponent used
    trend: str                      # "stable" | "improving" | "degrading" | "volatile"
    delta_strain: float             # strain velocity (current - previous)
    smoothing_effect: float         # smoothed - raw (negative = smoothing pulled score down)
    detail: str


@dataclass
class RegionExplanation:
    region_id: str
    concrescence: float
    strain: float
    rupture_tendency: float
    status: str                     # "normal" | "watch" | "warning" | "critical"
    headline: str                   # one sentence for DCS display
    channels: List[ChannelExplanation] = field(default_factory=list)
    memory: Optional[MemoryTrace] = None
    labels: List[str] = field(default_factory=list)
    escalation_actions: List[str] = field(default_factory=list)
    propagation_risk_incoming: float = 0.0
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "region_id":          self.region_id,
            "concrescence":       round(self.concrescence, 4),
            "strain":             round(self.strain, 4),
            "rupture_tendency":   round(self.rupture_tendency, 4),
            "status":             self.status,
            "headline":           self.headline,
            "channels": [
                {
                    "channel":      c.channel,
                    "score":        round(c.score, 4),
                    "raw_score":    round(c.raw_score, 4),
                    "weight":       round(c.weight, 4),
                    "contribution": round(c.contribution, 4),
                    "status":       c.status,
                    "detail":       c.detail,
                }
                for c in self.channels
            ],
            "memory": {
                "history_len":      self.memory.history_len,
                "gamma":            self.memory.gamma,
                "trend":            self.memory.trend,
                "delta_strain":     round(self.memory.delta_strain, 4),
                "smoothing_effect": round(self.memory.smoothing_effect, 4),
                "detail":           self.memory.detail,
            } if self.memory else None,
            "labels":                     self.labels,
            "escalation_actions":         self.escalation_actions,
            "propagation_risk_incoming":  round(self.propagation_risk_incoming, 4),
            "detail":                     self.detail,
        }


@dataclass
class SystemExplanation:
    mode: str
    network_concrescence: float
    global_strain: float
    global_rupture_tendency: float
    status: str
    headline: str
    weakest_region: str
    dominant_failure_channel: str
    coupled_collapse_pairs: List[Tuple[str, str]] = field(default_factory=list)
    critical_path: List[str] = field(default_factory=list)
    region_headlines: Dict[str, str] = field(default_factory=dict)
    recommended_action: str = ""
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "mode":                     self.mode,
            "network_concrescence":     round(self.network_concrescence, 4),
            "global_strain":            round(self.global_strain, 4),
            "global_rupture_tendency":  round(self.global_rupture_tendency, 4),
            "status":                   self.status,
            "headline":                 self.headline,
            "weakest_region":           self.weakest_region,
            "dominant_failure_channel": self.dominant_failure_channel,
            "coupled_collapse_pairs":   [list(p) for p in self.coupled_collapse_pairs],
            "critical_path":            self.critical_path,
            "region_headlines":         self.region_headlines,
            "recommended_action":       self.recommended_action,
            "detail":                   self.detail,
        }


# ---------------------------------------------------------------------------
# Status classification
# ---------------------------------------------------------------------------

def _status_from_concrescence(c: float) -> str:
    if c >= 0.85:
        return "normal"
    if c >= 0.70:
        return "watch"
    if c >= 0.55:
        return "warning"
    return "critical"


def _status_from_channel(score: float) -> str:
    if score >= 0.80:
        return "ok"
    if score >= 0.65:
        return "degraded"
    return "failing"


def _trend_from_delta(delta: float, history_len: int) -> str:
    if history_len < 3:
        return "insufficient data"
    if abs(delta) < 0.01:
        return "stable"
    if delta > 0.05:
        return "degrading"
    if delta < -0.05:
        return "improving"
    return "volatile"


# ---------------------------------------------------------------------------
# Channel detail text generators
# ---------------------------------------------------------------------------

_CHANNEL_LABELS = {
    "topological": "Structural topology",
    "physical":    "Physical process values",
    "historical":  "Temporal stability",
    "mode":        "Operating mode coherence",
}

_CHANNEL_FAILING_HINTS = {
    "topological": "Check component connectivity — isolation or redundancy loss likely.",
    "physical":    "Process values outside operating envelope or ratio violation.",
    "historical":  "Trending instability — values moving beyond allowed drift rate.",
    "mode":        "Detected structural conditions conflict with current operating mode.",
}

def _channel_detail(channel: str, score: float, raw: float) -> str:
    label = _CHANNEL_LABELS.get(channel, channel)
    status = _status_from_channel(score)
    if status == "ok":
        return f"{label} is within normal limits (score {score:.3f})."
    hint = _CHANNEL_FAILING_HINTS.get(channel, "Review this channel.")
    if status == "degraded":
        return f"{label} is degraded (score {score:.3f}). {hint}"
    return f"{label} is failing (score {score:.3f}). {hint}"


# ---------------------------------------------------------------------------
# Region explanation builder
# ---------------------------------------------------------------------------

def explain_region(
    region_state,
    conc_result,
    global_result=None,
    history_store: Optional[Dict] = None,
) -> RegionExplanation:
    """
    Build a RegionExplanation from a RegionState and its ConcrescenceResult.

    Parameters
    ----------
    region_state : RegionState
    conc_result : ConcrescenceResult
    global_result : GlobalConcrescenceResult, optional
    history_store : dict, optional
        {region_id: {key: [values]}} — used to build memory trace.
    """
    region_id = conc_result.region_id
    c = conc_result.concrescence
    strain = conc_result.strain
    status = _status_from_concrescence(c)

    # --- Channel explanations ---
    channels: List[ChannelExplanation] = []
    diag = conc_result.diagnostics

    for ch in ("topological", "physical", "historical", "mode"):
        smoothed = conc_result.components.get(ch, 1.0)
        raw_key = f"{ch[0]}_raw"   # t_raw, p_raw, h_raw, m_raw
        raw = diag.get(raw_key, smoothed)
        w = conc_result.weights.get(ch, 0.25)
        contribution = max(1e-9, smoothed) ** w

        channels.append(ChannelExplanation(
            channel=ch,
            score=smoothed,
            raw_score=raw,
            weight=w,
            contribution=round(contribution, 4),
            status=_status_from_channel(smoothed),
            detail=_channel_detail(ch, smoothed, raw),
        ))

    # Find the weakest channel
    weakest_ch = min(channels, key=lambda c: c.score)

    # --- Memory trace ---
    memory = None
    if history_store is not None:
        strain_hist = list(history_store.get(region_id, {}).get("strain", []))
        hist_len = len(strain_hist)
        delta = strain - strain_hist[-1] if strain_hist else 0.0
        trend = _trend_from_delta(delta, hist_len)
        t_smooth = diag.get("t_smooth", diag.get("t_raw", 1.0))
        t_raw = diag.get("t_raw", 1.0)
        smoothing_effect = t_smooth - t_raw
        gamma = diag.get("gamma", 0.7)

        if hist_len < 2:
            mem_detail = "Insufficient history for memory analysis."
        elif trend == "stable":
            mem_detail = f"Strain has been stable over {hist_len} windows (δ={delta:+.3f})."
        elif trend == "degrading":
            mem_detail = (
                f"Strain is increasing over {hist_len} windows (δ={delta:+.3f}). "
                f"Fractional memory (γ={gamma}) is accumulating this trend."
            )
        elif trend == "improving":
            mem_detail = (
                f"Strain is decreasing over {hist_len} windows (δ={delta:+.3f}). "
                f"Recovery in progress."
            )
        else:
            mem_detail = f"Strain is volatile over {hist_len} windows (δ={delta:+.3f})."

        memory = MemoryTrace(
            history_len=hist_len,
            gamma=gamma,
            trend=trend,
            delta_strain=round(delta, 4),
            smoothing_effect=round(smoothing_effect, 4),
            detail=mem_detail,
        )

    # --- Propagation risk ---
    prop_risk = 0.0
    if global_result is not None:
        prop_risk = global_result.propagation_risks.get(region_id, 0.0)

    # --- Escalation actions ---
    esc_actions: List[str] = []
    esc_results = getattr(region_state, "diagnostics", {}).get("escalation", [])
    for er in esc_results:
        action = er.get("action", "")
        risk = er.get("risk", "")
        label = er.get("triggered_label", "")
        if action:
            esc_actions.append(f"[{risk}] {label}: {action}")

    # --- Headline ---
    if status == "normal":
        headline = f"{region_id} — coherent (C={c:.3f})"
    elif status == "watch":
        headline = f"{region_id} — watch: {weakest_ch.channel} degrading (C={c:.3f})"
    elif status == "warning":
        headline = (
            f"{region_id} — WARNING: {weakest_ch.channel} failing, "
            f"strain {strain:.3f} (C={c:.3f})"
        )
    else:
        headline = (
            f"{region_id} — CRITICAL: coherence collapse, "
            f"strain {strain:.3f}, rupture {conc_result.rupture_tendency:.3f}"
        )

    # --- Detail paragraph ---
    detail_parts = [
        f"Concrescence: {c:.4f} (strain: {strain:.4f}, rupture tendency: {conc_result.rupture_tendency:.4f}).",
        f"Weakest channel: {weakest_ch.channel} ({weakest_ch.score:.3f}).",
    ]
    if prop_risk > 0.15:
        detail_parts.append(
            f"Upstream propagation risk: {prop_risk:.3f} — upstream strain coupling is active."
        )
    if conc_result.criticality_boost > 0:
        detail_parts.append(
            f"Criticality boost applied: +{conc_result.criticality_boost:.3f} "
            f"(region is safety-critical)."
        )

    return RegionExplanation(
        region_id=region_id,
        concrescence=c,
        strain=strain,
        rupture_tendency=conc_result.rupture_tendency,
        status=status,
        headline=headline,
        channels=channels,
        memory=memory,
        labels=getattr(region_state, "labels", []),
        escalation_actions=esc_actions,
        propagation_risk_incoming=prop_risk,
        detail=" ".join(detail_parts),
    )


# ---------------------------------------------------------------------------
# System explanation builder
# ---------------------------------------------------------------------------

def explain_system(
    global_result,
    region_explanations: Dict[str, RegionExplanation],
    mode: str,
) -> SystemExplanation:
    """
    Build a SystemExplanation from GlobalConcrescenceResult and region explanations.
    """
    gc = global_result.network_concrescence
    gs = global_result.global_strain
    grt = global_result.global_rupture_tendency
    status = _status_from_concrescence(gc)

    # Region headlines
    region_headlines = {
        rid: exp.headline
        for rid, exp in region_explanations.items()
    }

    # Recommended action
    if status == "normal":
        action = "No action required. Continue monitoring."
    elif status == "watch":
        action = (
            f"Monitor {global_result.weakest_region} and "
            f"{global_result.dominant_failure_channel} channel. No immediate intervention."
        )
    elif status == "warning":
        pairs_str = ""
        if global_result.coupled_collapse_pairs:
            pairs_str = (
                f" Coupled regions: "
                + ", ".join(f"{a}↔{b}" for a, b in global_result.coupled_collapse_pairs)
                + "."
            )
        action = (
            f"Operator review of {global_result.weakest_region} required. "
            f"Dominant failure: {global_result.dominant_failure_channel}."
            f"{pairs_str}"
        )
    else:
        pairs_str = ""
        if global_result.coupled_collapse_pairs:
            pairs_str = (
                f" Coupled escalation detected: "
                + ", ".join(f"{a}↔{b}" for a, b in global_result.coupled_collapse_pairs)
                + "."
            )
        action = (
            f"IMMEDIATE ACTION: {global_result.weakest_region} in coherence collapse. "
            f"Rupture tendency: {grt:.3f}.{pairs_str} "
            f"Escalate per site emergency procedure."
        )

    # Headline
    if status == "normal":
        headline = f"System coherent in {mode} mode (C={gc:.3f})"
    else:
        headline = (
            f"System {status.upper()} in {mode} mode — "
            f"weakest: {global_result.weakest_region} "
            f"(C={gc:.3f}, rupture {grt:.3f})"
        )

    # Detail
    detail_parts = [
        f"Network concrescence: {gc:.4f}.",
        f"Weakest link: {global_result.weakest_region} "
        f"(C={global_result.min_link_concrescence:.4f}).",
        f"Critical path invariant: {global_result.topological_invariant:.4f}.",
    ]
    if global_result.coupled_collapse_pairs:
        detail_parts.append(
            f"{len(global_result.coupled_collapse_pairs)} coupled-collapse pair(s) detected."
        )
    cycles = global_result.diagnostics.get("cycle_count", 0)
    if cycles:
        detail_parts.append(f"Region graph contains {cycles} feedback cycle(s).")

    return SystemExplanation(
        mode=mode,
        network_concrescence=gc,
        global_strain=gs,
        global_rupture_tendency=grt,
        status=status,
        headline=headline,
        weakest_region=global_result.weakest_region,
        dominant_failure_channel=global_result.dominant_failure_channel,
        coupled_collapse_pairs=global_result.coupled_collapse_pairs,
        critical_path=global_result.diagnostics.get("critical_path", []),
        region_headlines=region_headlines,
        recommended_action=action,
        detail=" ".join(detail_parts),
    )
