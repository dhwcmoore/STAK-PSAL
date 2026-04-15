"""
validation/tep/reports/tep_sii_report.py

SII (Structural Instability Index) benchmark runner for the TEP dataset.

For each case:
  1. Run the coupled topology ↔ rupture runner to get full trace.
  2. Extract per-window stress, β₁ deviation, CP energy, and SJ label series.
  3. Compute four-component temporal memory state.
  4. Derive SII inputs and compute SII time series.
  5. Record first Watch / High / Critical index and lead time relative to
     fault onset.

Output
------
  Prints a summary table.
  Writes:
    validation/tep/reports/tep_sii_summary.csv
    validation/tep/reports/tep_sii_report.json   (full per-case trace)

Usage
-----
    python3 validation/tep/reports/tep_sii_report.py
"""
from __future__ import annotations

import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

# ── path setup ────────────────────────────────────────────────────────────────
_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "src" / "python"))

from validation.tep.adapters.tep_adapter import TEPAdapter, TEPAdapterError
from validation.tep.runners.coupled_runner import run_coupled
from validation.core.memory import TEP_MEMORY_PROFILE_V1

from structura_sentinel.temporal.memory_profiles import TEP_MEMORY_PROFILE_V1 as SII_MEM_PROFILE
from structura_sentinel.temporal.temporal_memory_layer import (
    compute_temporal_memory,
    memory_burden,
)
from structura_sentinel.fusion.structural_instability_index import (
    SIIWeights,
    SIIThresholds,
    compute_sii,
)

# ── case registry ─────────────────────────────────────────────────────────────

_BRIDGE = _ROOT / "validation" / "tep" / "configs" / "ontological_bridge.json"
_REAL   = _ROOT / "validation" / "tep" / "datasets" / "real"

CASES = [
    {
        "name":           "IDV0_nominal",
        "csv":            _REAL / "real_idv0_test.csv",
        "fault_onset":    None,
        "expected_sj":    "SJ_SAFE",
        "expected_mech":  "NOMINAL",
        "expected_level": "Nominal",
    },
    {
        "name":           "IDV1_transient",
        "csv":            _REAL / "real_idv1_test.csv",
        "fault_onset":    None,
        "expected_sj":    "SJ_SHIFT",
        "expected_mech":  "TRANSIENT_BREAK",
        "expected_level": "Watch",
    },
    {
        "name":           "IDV2_closed_loop",
        "csv":            _REAL / "real_idv2_test.csv",
        "fault_onset":    None,
        "expected_sj":    "SJ_SHIFT",
        "expected_mech":  "CONTROLLED_INVARIANCE",
        "expected_level": "Watch",
    },
    {
        "name":           "IDV6_collapse",
        "csv":            _REAL / "real_idv6_test.csv",
        "fault_onset":    None,
        "expected_sj":    "SJ_RUPTURE",
        "expected_mech":  "DEGENERATE_SATURATION",
        "expected_level": "Critical",
    },
]

_SJ_SEVERITY = {"SJ_SAFE": 0, "SJ_SHIFT": 1, "SJ_RUPTURE": 2}


# ── SII input derivation ──────────────────────────────────────────────────────

def _derive_sii_inputs(
    trace: dict,
    fault_onset: int,
) -> dict[str, np.ndarray]:
    """
    Extract per-window SII input arrays from a coupled runner trace JSON.

    Mapping
    -------
    strain            — per_window_stress (β₁ deviation / baseline)
    rupture_tendency  — combined_energy normalised to [0,1] at window positions
    topology_loss     — per-window SJ_SHIFT or SJ_RUPTURE indicator (0/1)
    propagation_risk  — cumulative fraction of windows at or above SJ_SHIFT
                        after fault_onset; zero before onset
    """
    gt = trace["global_topology"]
    cpd = trace["change_point_detection"]

    per_window_stress = np.array(gt["per_window_stress"], dtype=float)
    window_starts     = np.array(gt.get("window_starts", []), dtype=int)
    beta1_series      = np.array(gt["beta1_series"], dtype=float)
    baseline_b1       = float(gt["baseline_beta1"])
    combined_energy   = np.array(cpd["combined_energy"], dtype=float)

    W = len(per_window_stress)
    if W == 0:
        empty = np.zeros(0, dtype=float)
        return dict(
            strain=empty, rupture_tendency=empty,
            topology_loss=empty, propagation_risk=empty,
        )

    # strain = per_window_stress (already normalised β₁ deviation)
    strain = per_window_stress.copy()

    # rupture_tendency: map combined_energy at each window's start index
    N_raw = len(combined_energy)
    if N_raw > 0 and len(window_starts) == W:
        indices = np.clip(window_starts, 0, N_raw - 1)
        raw_energy = combined_energy[indices]
        mn, mx = raw_energy.min(), raw_energy.max()
        if mx - mn > 1e-10:
            rupture_tendency = (raw_energy - mn) / (mx - mn)
        else:
            rupture_tendency = np.zeros(W, dtype=float)
    else:
        rupture_tendency = np.zeros(W, dtype=float)

    # topology_loss: SJ ≥ SJ_SHIFT at this window
    # Reconstruct from per_window_stress: stress above shift threshold
    shift_threshold = 0.25   # heuristic: window stress > 0.25 → topology loss
    topology_loss = (strain > shift_threshold).astype(float)

    # propagation_risk: cumulative fraction of post-onset windows at SJ_SHIFT
    post_mask = (window_starts >= fault_onset).astype(float)
    cum_post_count = np.cumsum(post_mask)
    cum_shift_count = np.cumsum(topology_loss * post_mask)
    with np.errstate(invalid="ignore", divide="ignore"):
        propagation_risk = np.where(
            cum_post_count > 0,
            cum_shift_count / cum_post_count,
            0.0,
        )

    return dict(
        strain=strain,
        rupture_tendency=rupture_tendency,
        topology_loss=topology_loss,
        propagation_risk=propagation_risk,
    )


# ── per-case runner ───────────────────────────────────────────────────────────

def _run_case(
    case: dict,
    adapter: TEPAdapter,
    tmp_dir: Path,
    weights: SIIWeights,
    thresholds: SIIThresholds,
) -> dict | None:
    csv_path = Path(case["csv"])
    if not csv_path.exists():
        print(f"  SKIP {case['name']} — CSV not found: {csv_path}", flush=True)
        return None

    adapted_path = tmp_dir / f"{case['name']}_adapted.json"
    coupled_path = tmp_dir / f"{case['name']}_coupled.json"

    try:
        adapter.adapt_csv_to_json(csv_path, adapted_path)
    except TEPAdapterError as e:
        print(f"  ERROR adapting {case['name']}: {e}", flush=True)
        return None

    summary = run_coupled(
        payload_path   = adapted_path,
        output_path    = coupled_path,
        window_size    = 40,
        stride         = 5,
        cp_half_width  = 50,
        cp_min_sep     = 50,
        normalise      = True,
        memory_profile = TEP_MEMORY_PROFILE_V1,
    )

    with coupled_path.open() as f:
        trace = json.load(f)

    fault_onset = int(trace.get("fault_onset_index") or 0)

    # ── temporal memory ───────────────────────────────────────────────────────
    stress_series = np.array(
        trace["global_topology"]["per_window_stress"], dtype=float
    )
    mem_state = compute_temporal_memory(stress_series, SII_MEM_PROFILE)
    mem_burden = memory_burden(mem_state)   # per-window burden array

    # ── SII inputs ────────────────────────────────────────────────────────────
    inputs = _derive_sii_inputs(trace, fault_onset)
    W = len(inputs["strain"])

    # Align memory burden to window count (it's already window-length)
    mem_burden_aligned = mem_burden[:W] if len(mem_burden) >= W else np.pad(
        mem_burden, (0, W - len(mem_burden))
    )

    sii = compute_sii(
        strain           = inputs["strain"],
        rupture_tendency = inputs["rupture_tendency"],
        topology_loss    = inputs["topology_loss"],
        propagation_risk = inputs["propagation_risk"],
        memory_burden    = mem_burden_aligned,
        weights          = weights,
        thresholds       = thresholds,
    )

    # ── lead-time relative to fault onset ────────────────────────────────────
    # Convert window index → raw time index using window_starts
    window_starts = np.array(
        trace["global_topology"].get("window_starts", list(range(W))), dtype=int
    )

    def _lead_time(window_idx: int | None) -> int | None:
        if window_idx is None:
            return None
        t = int(window_starts[window_idx]) if window_idx < len(window_starts) else None
        if t is None:
            return None
        return fault_onset - t   # positive = detected before onset

    # Dominant memory mode
    state_finals = {
        "short_memory":         float(mem_state.short_memory[-1]) if W > 0 else 0.0,
        "long_memory":          float(mem_state.long_memory[-1])  if W > 0 else 0.0,
        "burst_memory":         float(mem_state.burst_memory[-1]) if W > 0 else 0.0,
        "cyclical_reminiscence": float(mem_state.cyclical_reminiscence[-1]) if W > 0 else 0.0,
    }
    dominant_mode = max(state_finals, key=lambda k: state_finals[k])

    return {
        "case":                 case["name"],
        "expected_sj":          case["expected_sj"],
        "expected_mech":        case["expected_mech"],
        "expected_level":       case["expected_level"],
        "fused_sj":             summary["fused_sj"],
        "mechanism":            summary["mechanism"],
        "topology_stress":      round(summary["topology_stress"], 4),
        "fault_onset_index":    fault_onset,
        "n_windows":            W,
        # SII summary
        "sii": {
            "first_watch_index":    sii.first_watch_index,
            "first_high_index":     sii.first_high_index,
            "first_critical_index": sii.first_critical_index,
            "max_score":            round(sii.max_score, 4),
            "level_at_onset":       (
                sii.levels[
                    int(np.searchsorted(window_starts, fault_onset))
                ]
                if fault_onset < window_starts[-1] and W > 0
                else "N/A"
            ),
            "watch_lead_time":    _lead_time(sii.first_watch_index),
            "high_lead_time":     _lead_time(sii.first_high_index),
            "critical_lead_time": _lead_time(sii.first_critical_index),
        },
        # Temporal memory summary
        "temporal_memory": {
            "profile":                     SII_MEM_PROFILE.name,
            "short_memory_final":          round(state_finals["short_memory"], 4),
            "long_memory_final":           round(state_finals["long_memory"],  4),
            "burst_memory_final":          round(state_finals["burst_memory"], 4),
            "cyclical_reminiscence_final": round(state_finals["cyclical_reminiscence"], 4),
            "memory_burden_final":         round(float(mem_burden_aligned[-1]) if W > 0 else 0.0, 4),
            "dominant_memory_mode":        dominant_mode,
        },
    }


# ── table printer ─────────────────────────────────────────────────────────────

_TABLE_COLS = [
    ("case",                   20, "s"),
    ("fused_sj",               10, "s"),
    ("mechanism",              24, "s"),
    ("topology_stress",         6, ".4f"),
    ("max_score",               7, ".4f"),
    ("level_at_onset",          9, "s"),
    ("watch_lead_time",         12, "s"),
    ("high_lead_time",          11, "s"),
    ("dominant_memory_mode",    22, "s"),
]


def _print_table(rows: list[dict]) -> None:
    def _fmt(row, key, width, spec):
        # Navigate nested sii / temporal_memory dicts
        if key in row:
            val = row[key]
        elif key in row.get("sii", {}):
            val = row["sii"][key]
        elif key in row.get("temporal_memory", {}):
            val = row["temporal_memory"][key]
        else:
            val = "—"
        if val is None:
            val = "—"
        try:
            return format(val, spec).ljust(width)
        except (TypeError, ValueError):
            return str(val).ljust(width)

    header = "  ".join(col.ljust(w) for col, w, _ in _TABLE_COLS)
    sep    = "  ".join("-" * w for _, w, _ in _TABLE_COLS)
    print("\n" + header)
    print(sep)
    for row in rows:
        line = "  ".join(_fmt(row, col, w, s) for col, w, s in _TABLE_COLS)
        print(line)
    print()


# ── CSV writer ────────────────────────────────────────────────────────────────

def _write_csv(rows: list[dict], path: Path) -> None:
    flat_rows = []
    for row in rows:
        flat = {
            "case":                  row["case"],
            "fused_sj":              row["fused_sj"],
            "mechanism":             row["mechanism"],
            "topology_stress":       row["topology_stress"],
            "fault_onset_index":     row["fault_onset_index"],
            "n_windows":             row["n_windows"],
            "sii_max_score":         row["sii"]["max_score"],
            "sii_first_watch":       row["sii"]["first_watch_index"],
            "sii_first_high":        row["sii"]["first_high_index"],
            "sii_first_critical":    row["sii"]["first_critical_index"],
            "sii_level_at_onset":    row["sii"]["level_at_onset"],
            "watch_lead_time":       row["sii"]["watch_lead_time"],
            "high_lead_time":        row["sii"]["high_lead_time"],
            "critical_lead_time":    row["sii"]["critical_lead_time"],
            "mem_short_final":       row["temporal_memory"]["short_memory_final"],
            "mem_long_final":        row["temporal_memory"]["long_memory_final"],
            "mem_burst_final":       row["temporal_memory"]["burst_memory_final"],
            "mem_cycle_final":       row["temporal_memory"]["cyclical_reminiscence_final"],
            "mem_burden_final":      row["temporal_memory"]["memory_burden_final"],
            "dominant_memory_mode":  row["temporal_memory"]["dominant_memory_mode"],
        }
        flat_rows.append(flat)
    if not flat_rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(flat_rows[0].keys()))
        writer.writeheader()
        writer.writerows(flat_rows)


# ── main ──────────────────────────────────────────────────────────────────────

def run_sii_benchmark(
    weights: SIIWeights = SIIWeights(),
    thresholds: SIIThresholds = SIIThresholds(),
    verbose: bool = True,
) -> list[dict]:
    adapter = TEPAdapter(str(_BRIDGE))
    rows: list[dict] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for case in CASES:
            print(f"  Running {case['name']} ...", flush=True)
            result = _run_case(case, adapter, tmp_dir, weights, thresholds)
            if result is not None:
                rows.append(result)

    if verbose:
        _print_table(rows)

    _out_dir = Path(__file__).parent
    _write_csv(rows, _out_dir / "tep_sii_summary.csv")
    with (_out_dir / "tep_sii_report.json").open("w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)

    print(f"Wrote tep_sii_summary.csv and tep_sii_report.json to {_out_dir}")
    return rows


if __name__ == "__main__":
    run_sii_benchmark()
