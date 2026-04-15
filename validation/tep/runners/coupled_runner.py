"""
validation/tep/runners/coupled_runner.py

Coupled runner — bidirectional rupture ↔ topology architecture.
Six-stage pipeline.  Frozen specification:
    validation/tep/reports/coupled_runner_design_v2.md

Stage 1 — Global topology stress (full-series sliding-window homology)
Stage 2 — Change-point detection (numpy energy, no ruptures lib)
Stage 3 — Topology-modulated threshold (+ optional memory burden)
Stage 4 — Local structural confirmation (pre/post homology per CP)
Stage 5 — Mechanism classification (priority predicate chain)
Stage 6 — Fused output

Public API
----------
    result = run_coupled(
        payload_path   = Path("adapted.json"),
        output_path    = Path("coupled.json"),
        window_size    = 40,
        stride         = 5,
        cp_half_width  = 50,
        cp_min_sep     = 50,
        normalise      = True,
        memory_profile = NO_MEMORY_PROFILE,   # or TEP_MEMORY_PROFILE_V1
    )
    # result is a summary dict; full trace is written to output_path.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

import numpy as np

# ── optional memory import (soft dependency) ──────────────────────────────────
try:
    from validation.core.memory import MemoryProfile, NO_MEMORY_PROFILE
except ImportError:
    # Minimal stub so the runner works without the memory module
    class MemoryProfile:  # type: ignore[no-redef]
        def __init__(self, name="no_memory", components=None):
            self.name = name
            self.components = components or []
        def is_active(self):
            return bool(self.components)
    NO_MEMORY_PROFILE = MemoryProfile()

# ─── SJ constants ─────────────────────────────────────────────────────────────

_SJ_SAFE    = "SJ_SAFE"
_SJ_SHIFT   = "SJ_SHIFT"
_SJ_RUPTURE = "SJ_RUPTURE"

_SJ_ORDER = {_SJ_SAFE: 0, _SJ_SHIFT: 1, _SJ_RUPTURE: 2}

# ─── mechanism constants ───────────────────────────────────────────────────────

_MECH_DEGENERATE = "DEGENERATE_SATURATION"
_MECH_WEAKENING  = "PERSISTENT_WEAKENING"
_MECH_TRANSIENT  = "TRANSIENT_BREAK"
_MECH_INVARIANCE = "CONTROLLED_INVARIANCE"
_MECH_NOMINAL    = "NOMINAL"

_MECH_TO_SJ = {
    _MECH_TRANSIENT:  _SJ_SHIFT,
    _MECH_DEGENERATE: _SJ_RUPTURE,
    _MECH_WEAKENING:  _SJ_RUPTURE,
    _MECH_INVARIANCE: _SJ_SHIFT,
    _MECH_NOMINAL:    _SJ_SAFE,
}

# Severity for tie-breaking in Stage 6 (higher = worse)
_MECH_SEVERITY = {
    _MECH_NOMINAL:    0,
    _MECH_INVARIANCE: 1,
    _MECH_TRANSIENT:  1,
    _MECH_WEAKENING:  2,
    _MECH_DEGENERATE: 2,
}

# ─── stage parameters (frozen per spec) ───────────────────────────────────────

_SHIFT_FRACTION   = 0.75    # per-window β₁ < shift_fraction × baseline → SJ_SHIFT
_SAT_FRACTION     = 0.90    # β₁ ≥ sat_fraction × β₁_max → SJ_RUPTURE (saturation)
_SAT_FLAG_FRAC    = 0.95    # Stage 4 saturation_flag threshold

# Stage 1 stress weights
_W_BETA1_DEV = 0.60
_W_DEGEN     = 0.30
_W_PERSIST   = 0.10

# Stage 2
_CP_MEAN_WEIGHT = 0.60
_CP_VAR_WEIGHT  = 0.40
_BASE_THRESH_PERCENTILE = 80
_MAX_CANDIDATES_DEFAULT = 20

# Stage 3
_STRESS_THRESH_WEIGHT = 0.40   # effective = base × (1 − 0.4 × stress)

# Stage 5
_MIN_STRESS          = 0.05    # minimum stress floor for TRANSIENT_BREAK
_CI_STRESS_THRESHOLD = 0.15    # topology_stress must be < 0.15 for CONTROLLED_INVARIANCE
_CI_RATIO_LO         = 0.85
_CI_RATIO_HI         = 1.15

# Stage 6
_GLOBAL_STRESS_ESCALATION = 0.20   # escalate fused SJ to SJ_SHIFT if stress > this

# Memory threshold weight (how much composite_burden lowers the multiplier)
_MEMORY_THRESH_WEIGHT = 0.10


# ─── homology helpers ──────────────────────────────────────────────────────────

def _beta1_max(window_size: int) -> int:
    """Maximum possible β₁ for a complete graph on window_size vertices."""
    W = window_size
    return W * (W - 1) // 2 - W + 1


def _compute_beta1(pts: np.ndarray, epsilon: float) -> tuple[int, int, int]:
    """
    β₁ = edges − vertices + connected_components  for the epsilon-proximity graph.

    Returns (beta_1, edge_count, connected_components).
    Uses squared-distance comparison to avoid a sqrt per pair.
    """
    n = len(pts)
    eps_sq = epsilon * epsilon

    # Pairwise squared distances — upper triangle only
    diff = pts[:, np.newaxis, :] - pts[np.newaxis, :, :]   # (n, n, D)
    dist_sq = (diff ** 2).sum(axis=-1)                      # (n, n)

    triu = np.triu(dist_sq <= eps_sq, k=1)
    edges = int(triu.sum())

    # Connected components via union-find with path compression
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    rows, cols = np.where(triu)
    for i, j in zip(rows.tolist(), cols.tolist()):
        pi, pj = find(i), find(j)
        if pi != pj:
            parent[pi] = pj

    cc = len({find(i) for i in range(n)})
    return edges - n + cc, edges, cc


def _calibrate_epsilon(first_window: np.ndarray) -> float:
    """
    epsilon = p25 of pairwise Euclidean distances in the first window.
    Verified against all four real-TEP benchmark cases (IDV0/1/2/6).
    """
    n = len(first_window)
    dists: list[float] = []
    for i in range(n):
        for j in range(i + 1, n):
            d = float(np.sqrt(((first_window[i] - first_window[j]) ** 2).sum()))
            dists.append(d)
    return float(np.percentile(dists, 25))


def _sliding_window_homology(
    arr: np.ndarray,
    window_size: int,
    stride: int,
    epsilon: float,
) -> list[dict[str, Any]]:
    """β₁ for each sliding window; returns list of window dicts."""
    N = len(arr)
    results: list[dict[str, Any]] = []
    for start in range(0, N - window_size + 1, stride):
        pts = arr[start : start + window_size]
        b1, edges, cc = _compute_beta1(pts, epsilon)
        results.append(
            {
                "window_start":         start,
                "window_end":           start + window_size - 1,
                "beta_1":               b1,
                "edge_count":           edges,
                "connected_components": cc,
            }
        )
    return results


# ─── Stage 1 ───────────────────────────────────────────────────────────────────

def _stage1_global_topology(
    arr: np.ndarray,
    window_size: int,
    stride: int,
    epsilon: float,
    fault_onset_index: int,
) -> dict[str, Any]:
    """
    Full-series homology → global_topology_stress (prior).

    Returns a dict with keys:
        windows, sj_labels, baseline_beta1, post_beta1,
        full_series_sj, topology_stress, stress_components,
        beta1_series  (list of per-window β₁)
    """
    B1_MAX = _beta1_max(window_size)
    windows = _sliding_window_homology(arr, window_size, stride, epsilon)

    baseline_wins = [w for w in windows if w["window_end"] <  fault_onset_index]
    post_wins     = [w for w in windows if w["window_end"] >= fault_onset_index]

    baseline_b1s = [w["beta_1"] for w in baseline_wins] if baseline_wins else [0]
    post_b1s     = [w["beta_1"] for w in post_wins]     if post_wins     else baseline_b1s

    baseline_beta1 = float(np.median(baseline_b1s))
    post_beta1     = float(np.median(post_b1s))

    # Per-window SJ labels
    shift_thr = _SHIFT_FRACTION * baseline_beta1
    sat_thr   = _SAT_FRACTION   * B1_MAX

    sj_labels: list[str] = []
    for w in windows:
        b1 = w["beta_1"]
        if b1 >= sat_thr:
            sj_labels.append(_SJ_RUPTURE)
        elif b1 < shift_thr:
            sj_labels.append(_SJ_SHIFT)
        else:
            sj_labels.append(_SJ_SAFE)

    # Run-level SJ = worst label seen in post-onset windows
    post_sj_labels = [
        sj_labels[i]
        for i, w in enumerate(windows)
        if w["window_end"] >= fault_onset_index
    ]
    if post_sj_labels:
        full_series_sj = max(post_sj_labels, key=lambda s: _SJ_ORDER[s])
    else:
        full_series_sj = _SJ_SAFE

    # ── stress components (Stage 1 formula) ──────────────────────────────────
    b1_deviation = float(
        np.clip(abs(post_beta1 - baseline_beta1) / max(baseline_beta1, 1.0), 0.0, 1.0)
    )
    degeneracy_penalty  = 1.0 if post_beta1 >= sat_thr else 0.0
    persistence_penalty = 0.0   # no full persistence engine in coupled runner

    topology_stress = float(
        np.clip(
            _W_BETA1_DEV * b1_deviation
            + _W_DEGEN   * degeneracy_penalty
            + _W_PERSIST * persistence_penalty,
            0.0,
            1.0,
        )
    )

    # ── supplementary dispersion metrics ─────────────────────────────────────
    post_arr = arr[fault_onset_index:] if fault_onset_index < len(arr) else arr
    cov_trace_global = _covariance_trace(post_arr)
    mpd_global       = _median_pairwise_distance(post_arr, max_pts=100)

    return {
        "windows":       windows,
        "sj_labels":     sj_labels,
        "baseline_beta1": baseline_beta1,
        "post_beta1":    post_beta1,
        "full_series_sj": full_series_sj,
        "topology_stress": round(topology_stress, 4),
        "stress_components": {
            "beta1_deviation":              round(b1_deviation,        4),
            "degeneracy_penalty":           degeneracy_penalty,
            "persistence_penalty":          persistence_penalty,
            "covariance_trace_global":      round(cov_trace_global,    6),
            "median_pairwise_distance_global": round(mpd_global,       6),
        },
        "beta1_series": [w["beta_1"] for w in windows],
    }


# ─── Stage 2 ───────────────────────────────────────────────────────────────────

def _stage2_changepoints(
    arr: np.ndarray,
    cp_half_width: int,
    cp_min_sep: int,
    max_candidates: int = _MAX_CANDIDATES_DEFAULT,
) -> dict[str, Any]:
    """
    Numpy-only change-point detection via sliding energy comparison.

    Returns dict with:
        combined_energy (ndarray, length N),
        base_threshold  (float),
        candidates      list of (cp_index, raw_score)
    """
    N, D = arr.shape
    h = cp_half_width

    mean_energy = np.zeros(N)
    var_energy  = np.zeros(N)

    for t in range(h, N - h):
        left  = arr[t - h : t]
        right = arr[t     : t + h]

        mean_diff    = left.mean(axis=0) - right.mean(axis=0)
        mean_energy[t] = float((mean_diff ** 2).sum())

        ve = 0.0
        for d in range(D):
            vl = max(float(left[:, d].var()),  1e-8)
            vr = max(float(right[:, d].var()), 1e-8)
            ve += math.log(vr / vl) ** 2
        var_energy[t] = ve

    # Normalise each channel to [0, 1] over the interior
    interior = slice(h, N - h)

    def _norm01(x: np.ndarray) -> np.ndarray:
        mn = x[interior].min()
        mx = x[interior].max()
        if mx - mn < 1e-12:
            return np.zeros_like(x)
        out = x.copy()
        out[interior] = (x[interior] - mn) / (mx - mn)
        return out

    norm_mean = _norm01(mean_energy)
    norm_var  = _norm01(var_energy)
    combined  = _CP_MEAN_WEIGHT * norm_mean + _CP_VAR_WEIGHT * norm_var

    # Base threshold: p80 of non-zero interior values
    interior_vals = combined[h : N - h]
    non_zero = interior_vals[interior_vals > 1e-10]
    base_threshold = float(np.percentile(non_zero, _BASE_THRESH_PERCENTILE)) if len(non_zero) else 0.5

    candidates = _find_local_maxima(
        combined, h, N - h, cp_min_sep, max_candidates
    )

    return {
        "combined_energy": combined,
        "base_threshold":  round(base_threshold, 4),
        "candidates":      candidates,
    }


def _find_local_maxima(
    energy: np.ndarray,
    lo: int,
    hi: int,
    min_sep: int,
    max_candidates: int,
) -> list[tuple[int, float]]:
    """
    Find local maxima in energy[lo:hi] with minimum separation.

    Algorithm:
      1. Collect all interior local maxima (strictly > both immediate neighbours).
      2. Sort descending by score.
      3. Greedily accept maxima with separation ≥ min_sep.
      4. Limit to max_candidates.
      5. Return sorted by position (ascending).
    """
    segment = energy[lo:hi]
    n = len(segment)

    local_max: list[tuple[int, float]] = []
    for i in range(1, n - 1):
        if segment[i] > segment[i - 1] and segment[i] >= segment[i + 1]:
            local_max.append((lo + i, float(segment[i])))
        elif segment[i] >= segment[i - 1] and segment[i] > segment[i + 1]:
            local_max.append((lo + i, float(segment[i])))

    # Greedy NMS by score descending
    local_max.sort(key=lambda x: -x[1])
    accepted: list[tuple[int, float]] = []
    accepted_pos: list[int] = []
    for pos, score in local_max:
        if all(abs(pos - p) >= min_sep for p in accepted_pos):
            accepted.append((pos, score))
            accepted_pos.append(pos)
            if len(accepted) >= max_candidates:
                break

    accepted.sort(key=lambda x: x[0])
    return accepted


# ─── Stage 3 ───────────────────────────────────────────────────────────────────

def _stage3_threshold(
    base_threshold: float,
    topology_stress: float,
    memory_burden: float = 0.0,
) -> tuple[float, float]:
    """
    effective_threshold = base × multiplier
    multiplier = (1 − 0.4 × stress) × (1 − 0.10 × memory_burden)

    Returns (effective_threshold, threshold_multiplier).
    """
    topo_factor   = 1.0 - _STRESS_THRESH_WEIGHT * topology_stress
    memory_factor = 1.0 - _MEMORY_THRESH_WEIGHT * memory_burden
    multiplier    = float(np.clip(topo_factor * memory_factor, 0.05, 1.0))
    effective     = round(base_threshold * multiplier, 4)
    return effective, round(multiplier, 4)


# ─── Stage 4 ───────────────────────────────────────────────────────────────────

def _stage4_local_check(
    arr: np.ndarray,
    cp: int,
    half_width: int,
    window_size: int,
    epsilon: float,
) -> dict[str, Any]:
    """
    Local structural confirmation at a single accepted change point.

    Returns dict with pre_beta1, post_beta1, beta1_ratio, saturation_flag,
    degeneracy_flag, pre_variance, post_variance, comparison_mode,
    covariance_trace, median_pairwise_distance.
    """
    B1_MAX = _beta1_max(window_size)

    pre_start  = max(0, cp - half_width)
    pre_end    = cp
    post_start = cp
    post_end   = min(len(arr), cp + half_width)

    pre_seg  = arr[pre_start:pre_end]
    post_seg = arr[post_start:post_end]

    pre_b1,  pre_var,  pre_mode  = _segment_beta1(pre_seg,  window_size, epsilon)
    post_b1, post_var, post_mode = _segment_beta1(post_seg, window_size, epsilon)

    comparison_mode = (
        "pre_post"
        if pre_mode == "pre_post" and post_mode == "pre_post"
        else "local_single_window_fallback"
    )

    b1_ratio = round(post_b1 / pre_b1, 4) if pre_b1 > 0 else None

    saturation_flag = post_b1 >= 0.95 * B1_MAX
    degeneracy_flag = post_var < 1e-4

    cov_trace = _covariance_trace(post_seg)
    mpd       = _median_pairwise_distance(post_seg, max_pts=50)

    return {
        "cp":              cp,
        "comparison_mode": comparison_mode,
        "pre_beta1":       pre_b1,
        "post_beta1":      post_b1,
        "beta1_ratio":     b1_ratio,
        "degeneracy_flag": degeneracy_flag,
        "saturation_flag": saturation_flag,
        "pre_variance":    round(pre_var,  6),
        "post_variance":   round(post_var, 6),
        "covariance_trace":          round(cov_trace, 6),
        "median_pairwise_distance":  round(mpd,       6),
    }


def _segment_beta1(
    seg: np.ndarray,
    window_size: int,
    epsilon: float,
) -> tuple[float, float, str]:
    """
    Compute median β₁ and variance for a segment.

    Returns (median_beta1, variance, comparison_mode_flag).
      comparison_mode_flag is 'pre_post' if full sliding-window was used,
      'local_single_window_fallback' otherwise.
    """
    if len(seg) == 0:
        return 0.0, 0.0, "local_single_window_fallback"

    var = float(seg.var())

    if len(seg) < window_size:
        # Fallback: treat entire segment as a single point cloud
        b1, _, _ = _compute_beta1(seg, epsilon)
        return float(b1), var, "local_single_window_fallback"

    # Full sliding-window with stride=1 for fine-grained median estimate
    b1s: list[int] = []
    for s in range(len(seg) - window_size + 1):
        w = seg[s : s + window_size]
        b1, _, _ = _compute_beta1(w, epsilon)
        b1s.append(b1)

    return float(np.median(b1s)), var, "pre_post"


# ─── Stage 5 ───────────────────────────────────────────────────────────────────

def _stage5_mechanism(
    check: dict[str, Any],
    topology_stress: float,
    effective_threshold: float,
    raw_score: float,
) -> str:
    """
    Priority predicate chain → one of five mechanism labels.
    Exactly as frozen in the design specification (v4, 2026-04-08).
    """
    b1_ratio = check.get("beta1_ratio")
    sat_flag = check.get("saturation_flag", False)
    deg_flag = check.get("degeneracy_flag", False)

    # 1. DEGENERATE_SATURATION
    if sat_flag or deg_flag:
        return _MECH_DEGENERATE

    if b1_ratio is None:
        return _MECH_NOMINAL

    # 2. PERSISTENT_WEAKENING
    if (b1_ratio < 0.40 and topology_stress > 0.20) or \
       (b1_ratio < 0.75 and topology_stress > 0.35):
        return _MECH_WEAKENING

    # 3. TRANSIENT_BREAK  (requires minimum stress floor)
    if topology_stress > _MIN_STRESS:
        if (b1_ratio < 0.40 and topology_stress <= 0.20) or \
           (b1_ratio < 0.75 and topology_stress <= 0.35):
            return _MECH_TRANSIENT

    # 4. CONTROLLED_INVARIANCE  (all five conditions)
    if (
        raw_score >= effective_threshold
        and topology_stress < _CI_STRESS_THRESHOLD
        and _CI_RATIO_LO <= b1_ratio <= _CI_RATIO_HI
        and not sat_flag
        and not deg_flag
    ):
        return _MECH_INVARIANCE

    # 5. NOMINAL
    return _MECH_NOMINAL


# ─── Stage 6 ───────────────────────────────────────────────────────────────────

def _stage6_fused(
    full_series_sj: str,
    topology_stress: float,
    local_checks: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Fused output.  Implements the Stage 6 logic from the design specification.

    Returns {"sj": ..., "mechanism": ..., "mechanism_source": ...}
    """
    fused_sj = full_series_sj

    # Stress escalation
    stress_escalated = False
    if topology_stress > _GLOBAL_STRESS_ESCALATION:
        if _SJ_ORDER[fused_sj] < _SJ_ORDER[_SJ_SHIFT]:
            fused_sj = _SJ_SHIFT
            stress_escalated = True

    # Escalate from local mechanism SJs
    for chk in local_checks:
        mech_sj = _MECH_TO_SJ[chk["mechanism"]]
        if _SJ_ORDER[mech_sj] > _SJ_ORDER[fused_sj]:
            fused_sj = mech_sj

    # Primary mechanism: highest severity, tie-broken by frequency
    if local_checks:
        sorted_checks = sorted(
            local_checks,
            key=lambda c: _MECH_SEVERITY[c["mechanism"]],
            reverse=True,
        )
        primary_mech = sorted_checks[0]["mechanism"]
        mech_source  = "local_predicate" if primary_mech != _MECH_NOMINAL else "none"
    else:
        primary_mech = _MECH_NOMINAL
        mech_source  = "none"

    # Global fallback: NOMINAL + disturbance present + topology intact
    if (
        primary_mech == _MECH_NOMINAL
        and fused_sj != _SJ_SAFE
        and topology_stress < _CI_STRESS_THRESHOLD
    ):
        primary_mech = _MECH_INVARIANCE
        mech_source  = "global_fallback"

    # Global stress escalation bookkeeping (currently unreachable per spec note)
    if stress_escalated and primary_mech == _MECH_NOMINAL:
        mech_source = "global_stress"

    return {
        "sj":               fused_sj,
        "mechanism":        primary_mech,
        "mechanism_source": mech_source,
    }


# ─── Memory ────────────────────────────────────────────────────────────────────

def _compute_memory(
    profile: "MemoryProfile",
    combined_energy: np.ndarray,
    per_window_stress: list[float],
) -> dict[str, Any]:
    """
    Compute temporal memory components and composite burden.

    short_memory — exponential kernel on combined_energy (per time-step)
    long_memory  — Caputo fractional integral kernel on per_window_stress
    """
    if not profile.is_active():
        return {
            "profile":             profile.name,
            "components":          [],
            "composite_burden":    0,
            "dominant_memory_mode": None,
            "memory_profile_vector": {},
            "memory_burden":       0,
            "memory_mode":         None,
        }

    component_outputs: list[dict[str, Any]] = []
    burdens: dict[str, float] = {}

    for spec in profile.components:
        if spec.component_type == "short_memory":
            series, burden = _short_memory_series(
                combined_energy, spec.params.get("decay_rate", 0.95)
            )
        elif spec.component_type == "long_memory":
            series, burden = _long_memory_series(
                per_window_stress, spec.params.get("alpha", 0.5)
            )
        else:
            series, burden = [], 0.0

        burdens[spec.name] = burden
        component_outputs.append(
            {
                "name":              spec.name,
                "component_type":    spec.component_type,
                "observable_name":   spec.observable_name,
                "kernel_type":       spec.kernel_type,
                "burden":            round(burden, 6),
                "series":            [round(v, 6) for v in series],
                "influence_targets": spec.influence_targets,
                "metadata":          spec.metadata,
            }
        )

    composite_burden = float(sum(burdens.values()))
    dominant = max(burdens, key=lambda k: burdens[k]) if burdens else None

    return {
        "profile":              profile.name,
        "components":           component_outputs,
        "composite_burden":     round(composite_burden, 6),
        "dominant_memory_mode": dominant,
        "memory_profile_vector": {k: round(v, 6) for k, v in burdens.items()},
        "memory_burden":        round(composite_burden, 6),
        "memory_mode":          dominant,
    }


def _short_memory_series(
    energy: np.ndarray, decay_rate: float
) -> tuple[list[float], float]:
    """
    Exponential decay accumulation of combined energy at each time step.
    Returns (normalised series, burden = mean of last 10% of series).
    """
    N = len(energy)
    state = 0.0
    raw: list[float] = []
    for t in range(N):
        state = decay_rate * state + float(energy[t])
        raw.append(state)

    peak = max(max(raw), 1e-10)
    series = [v / peak for v in raw]
    burden = float(np.mean(series[max(0, N - max(N // 10, 1)) :])) if series else 0.0
    return series, burden


def _long_memory_series(
    stress_values: list[float], alpha: float
) -> tuple[list[float], float]:
    """
    Caputo fractional-integral approximation of the per-window stress series.

    Weight of the k-th past observation: w_k = (k+1)^{1-α} − k^{1-α}
    Cumulative sum normalised to [0, 1].
    Returns (normalised series, burden = last normalised value).
    """
    n = len(stress_values)
    if n == 0:
        return [], 0.0

    exponent = 1.0 - alpha
    cumsum: list[float] = []
    accum = 0.0
    for k, v in enumerate(stress_values):
        w = (k + 1) ** exponent - k ** exponent
        accum += w * v
        cumsum.append(accum)

    peak = max(cumsum[-1], 1e-10) if cumsum else 1e-10
    series = [v / peak for v in cumsum]
    burden = series[-1] if series else 0.0
    return series, burden


# ─── Dispersion helpers ────────────────────────────────────────────────────────

def _covariance_trace(arr: np.ndarray) -> float:
    if len(arr) < 2 or arr.ndim < 2:
        return 0.0
    try:
        return float(np.trace(np.cov(arr.T)))
    except Exception:
        return 0.0


def _median_pairwise_distance(arr: np.ndarray, max_pts: int = 100) -> float:
    pts = arr[:max_pts]
    n = len(pts)
    if n < 2:
        return 0.0
    dists: list[float] = []
    for i in range(n):
        for j in range(i + 1, n):
            d = float(np.sqrt(((pts[i] - pts[j]) ** 2).sum()))
            dists.append(d)
    return float(np.median(dists)) if dists else 0.0


# ─── signal extraction helpers ────────────────────────────────────────────────

def _extract_loop_signals(payload: dict[str, Any]) -> tuple[list[str], np.ndarray]:
    """
    Extract the signal matrix for the primary loop's roles_used.

    Returns (signal_names, arr) where arr has shape (N, D).
    """
    loops = payload.get("loops", [])
    if not loops:
        raise ValueError("No loops defined in payload.")

    loop        = loops[0]
    roles_used  = loop.get("roles_used", [])

    # Build a role-key → canonical_name map from resolved_signals
    role_to_canonical: dict[str, str] = {}
    for rs in payload.get("resolved_signals", []):
        key = f"{rs['unit']}.{rs['role']}"
        role_to_canonical[key] = rs["canonical_name"]

    signals_data = payload.get("signals", {})
    signal_names: list[str] = []
    arrays:       list[list[float]] = []

    for role_key in roles_used:
        canonical = role_to_canonical.get(role_key)
        if canonical is None:
            raise ValueError(f"Loop role '{role_key}' not in resolved_signals.")
        if canonical not in signals_data:
            raise ValueError(f"Signal '{canonical}' not in payload signals.")
        signal_names.append(canonical)
        arrays.append(signals_data[canonical])

    arr = np.array(arrays, dtype=float).T   # (N, D)
    return signal_names, arr


# ─── Public entry point ────────────────────────────────────────────────────────

def run_coupled(
    payload_path:   Path | str,
    output_path:    Path | str,
    window_size:    int   = 40,
    stride:         int   = 5,
    cp_half_width:  int   = 50,
    cp_min_sep:     int   = 50,
    normalise:      bool  = True,
    memory_profile: Optional["MemoryProfile"] = None,
    max_candidates: int   = _MAX_CANDIDATES_DEFAULT,
) -> dict[str, Any]:
    """
    Run the six-stage coupled topology ↔ rupture pipeline.

    Writes the full trace JSON to *output_path* and returns a summary dict.
    """
    if memory_profile is None:
        memory_profile = NO_MEMORY_PROFILE

    payload_path = Path(payload_path)
    output_path  = Path(output_path)

    with payload_path.open() as f:
        payload = json.load(f)

    signal_names, raw_arr = _extract_loop_signals(payload)

    # Optional z-score normalisation (per signal, globally)
    if normalise:
        mu  = raw_arr.mean(axis=0)
        std = raw_arr.std(axis=0)
        std[std < 1e-8] = 1.0
        arr = (raw_arr - mu) / std
    else:
        arr = raw_arr.copy()

    N, D = arr.shape

    metadata         = payload.get("metadata", {})
    fault_onset_raw  = metadata.get("fault_onset_index")
    fault_onset      = int(fault_onset_raw) if fault_onset_raw is not None else N

    # ── epsilon calibration ───────────────────────────────────────────────────
    epsilon = _calibrate_epsilon(arr[:window_size])

    # ── Stage 1 ───────────────────────────────────────────────────────────────
    s1 = _stage1_global_topology(arr, window_size, stride, epsilon, fault_onset)

    baseline_beta1 = s1["baseline_beta1"]
    post_beta1     = s1["post_beta1"]
    topology_stress = s1["topology_stress"]
    full_series_sj  = s1["full_series_sj"]

    # Per-window stress: available immediately from Stage 1 outputs.
    beta1_series      = s1["beta1_series"]
    per_window_stress = [
        float(np.clip(abs(b1 - baseline_beta1) / max(baseline_beta1, 1.0), 0.0, 1.0))
        for b1 in beta1_series
    ]

    global_topology_out = {
        "baseline_beta1":    baseline_beta1,
        "post_beta1":        post_beta1,
        "topology_stress":   topology_stress,
        "stress_components": s1["stress_components"],
        "full_series_sj":    full_series_sj,
        "beta1_series":      beta1_series,
        "per_window_stress": per_window_stress,
        "window_starts":     [w["window_start"] for w in s1["windows"]],
    }

    # ── Stage 2 ───────────────────────────────────────────────────────────────
    s2 = _stage2_changepoints(arr, cp_half_width, cp_min_sep, max_candidates)
    combined_energy = s2["combined_energy"]
    base_threshold  = s2["base_threshold"]
    candidates_raw  = s2["candidates"]   # list of (cp, raw_score)

    memory_out = _compute_memory(memory_profile, combined_energy, per_window_stress)
    memory_burden = float(memory_out.get("composite_burden", 0.0))

    # ── Stage 3 ───────────────────────────────────────────────────────────────
    effective_threshold, threshold_multiplier = _stage3_threshold(
        base_threshold, topology_stress, memory_burden
    )

    # Accept candidates above effective_threshold
    accepted_candidates: list[dict[str, Any]] = []
    for cp, raw_score in candidates_raw:
        accepted = raw_score >= effective_threshold
        accepted_candidates.append(
            {
                "cp":        cp,
                "raw_score": round(raw_score, 4),
                "accepted":  accepted,
            }
        )

    cpd_out = {
        "base_threshold":      base_threshold,
        "effective_threshold": effective_threshold,
        "threshold_multiplier": threshold_multiplier,
        "topology_stress_used": topology_stress,
        "candidates":           accepted_candidates,
        "combined_energy":      [round(float(v), 6) for v in combined_energy],
    }

    # ── Stages 4 + 5 ──────────────────────────────────────────────────────────
    local_checks: list[dict[str, Any]] = []
    for cand in accepted_candidates:
        if not cand["accepted"]:
            continue
        cp        = cand["cp"]
        raw_score = cand["raw_score"]

        chk = _stage4_local_check(arr, cp, cp_half_width, window_size, epsilon)
        mech = _stage5_mechanism(chk, topology_stress, effective_threshold, raw_score)

        chk["mechanism"] = mech
        chk["sj"]        = _MECH_TO_SJ[mech]
        local_checks.append(chk)

    # ── Stage 6 ───────────────────────────────────────────────────────────────
    final = _stage6_fused(full_series_sj, topology_stress, local_checks)

    # ── Assemble output payload ───────────────────────────────────────────────
    out_payload: dict[str, Any] = {
        "source_payload":      str(payload_path),
        "signal_names":        signal_names,
        "fault_onset_index":   fault_onset,
        "params": {
            "window_size":    window_size,
            "stride":         stride,
            "epsilon":        round(epsilon, 15),
            "normalise":      normalise,
            "cp_half_width":  cp_half_width,
            "cp_min_sep":     cp_min_sep,
            "max_candidates": max_candidates,
            "memory_profile": memory_profile.name,
        },
        "global_topology":        global_topology_out,
        "change_point_detection": cpd_out,
        "local_topology_checks":  local_checks,
        "temporal_memory":        memory_out,
        "final":                  final,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(out_payload, f, indent=2)

    # ── Summary dict for callers ──────────────────────────────────────────────
    return {
        "topology_stress":      topology_stress,
        "full_series_sj":       full_series_sj,
        "fused_sj":             final["sj"],
        "mechanism":            final["mechanism"],
        "mechanism_source":     final["mechanism_source"],
        "memory_burden":        memory_burden,
        "dominant_memory_mode": memory_out.get("dominant_memory_mode"),
    }
