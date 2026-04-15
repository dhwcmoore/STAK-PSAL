"""
validation/tep/reports/tep_memory_comparison.py

Phase 2A paired comparison: memory-enabled vs memory-disabled on the
five known TEP cases.

For each case the runner is called twice:
  1. NO_MEMORY_PROFILE  — pure topology-stress thresholding (baseline)
  2. TEP_MEMORY_PROFILE_V1 — short + long memory active

Reported columns per case
--------------------------
  topology_stress       full-series stress scalar
  base_threshold        p80 of CP energies (same for both runs)
  thr_no_mem            effective threshold without memory
  thr_with_mem          effective threshold with memory
  thr_delta             thr_with_mem - thr_no_mem   (negative = lower bar)
  total_cps             total candidates detected
  accepted_no_mem       candidates accepted without memory
  accepted_with_mem     candidates accepted with memory
  accepted_delta        accepted_with_mem - accepted_no_mem
  full_sj               single-pass SJ (topology only)
  fused_no_mem          fused SJ without memory
  fused_with_mem        fused SJ with memory
  mech_no_mem           primary mechanism without memory
  mech_with_mem         primary mechanism with memory
  mem_burden            composite memory burden (TEP profile run)
  dominant_mode         dominant memory component

Usage
-----
    python3 validation/tep/reports/tep_memory_comparison.py

Output
------
  Prints a TSV comparison table.
  Writes validation/tep/reports/memory_comparison_results.json
  with full per-run coupled.json payloads for deeper inspection.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

# ─── path setup ───────────────────────────────────────────────────────────────
_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(_ROOT))

from validation.tep.adapters.tep_adapter import TEPAdapter, TEPAdapterError
from validation.tep.runners.coupled_runner import run_coupled
from validation.core.memory import NO_MEMORY_PROFILE, TEP_MEMORY_PROFILE_V1


# ─── case registry ────────────────────────────────────────────────────────────

_BRIDGE = _ROOT / "validation" / "tep" / "configs" / "ontological_bridge.json"
_REAL   = _ROOT / "validation" / "tep" / "datasets" / "real"

CASES = [
    {
        "name":        "IDV0_nominal",
        "csv":         _REAL / "real_idv0_test.csv",
        "fault_onset": None,
        "expected_sj": "SJ_SAFE",
        "expected_mech": "NOMINAL",
    },
    {
        "name":        "IDV1_transient",
        "csv":         _REAL / "real_idv1_test.csv",
        "fault_onset": None,
        "expected_sj": "SJ_SHIFT",
        "expected_mech": "TRANSIENT_BREAK",
    },
    {
        "name":        "IDV2_closed_loop",
        "csv":         _REAL / "real_idv2_test.csv",
        "fault_onset": None,
        "expected_sj": "SJ_SHIFT",
        "expected_mech": "CONTROLLED_INVARIANCE",
    },
    {
        "name":        "IDV6_collapse",
        "csv":         _REAL / "real_idv6_test.csv",
        "fault_onset": None,
        "expected_sj": "SJ_RUPTURE",
        "expected_mech": "DEGENERATE_SATURATION",
    },
]


# ─── runner wrapper ───────────────────────────────────────────────────────────

def _run_one(
    adapted_path: Path,
    output_path:  Path,
    profile,
    window_size:  int = 40,
    stride:       int = 5,
    cp_half_width: int = 50,
    cp_min_sep:   int = 50,
) -> dict:
    return run_coupled(
        payload_path   = adapted_path,
        output_path    = output_path,
        window_size    = window_size,
        stride         = stride,
        cp_half_width  = cp_half_width,
        cp_min_sep     = cp_min_sep,
        normalise      = True,
        memory_profile = profile,
    )


# ─── comparison ───────────────────────────────────────────────────────────────

def run_comparison(verbose: bool = True) -> list[dict]:
    adapter = TEPAdapter(str(_BRIDGE))
    rows: list[dict] = []
    full_outputs: dict[str, dict] = {}

    for case in CASES:
        csv_path = Path(case["csv"])
        if not csv_path.exists():
            print(f"  SKIP {case['name']} — CSV not found: {csv_path}", flush=True)
            continue

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            adapted_path   = tmp / "adapted.json"
            out_no_mem     = tmp / "coupled_no_mem.json"
            out_with_mem   = tmp / "coupled_with_mem.json"

            try:
                adapter.adapt_csv_to_json(csv_path, adapted_path)
            except TEPAdapterError as e:
                print(f"  ERROR adapting {case['name']}: {e}", flush=True)
                continue

            r_no  = _run_one(adapted_path, out_no_mem,   NO_MEMORY_PROFILE)
            r_yes = _run_one(adapted_path, out_with_mem, TEP_MEMORY_PROFILE_V1)

            # Read coupled.json payloads for detailed inspection
            with out_no_mem.open() as f:
                payload_no = json.load(f)
            with out_with_mem.open() as f:
                payload_yes = json.load(f)

            # Extract effective thresholds
            cpd_no  = payload_no["change_point_detection"]
            cpd_yes = payload_yes["change_point_detection"]

            thr_no   = cpd_no["effective_threshold"]
            thr_yes  = cpd_yes["effective_threshold"]
            base     = cpd_no["base_threshold"]

            accepted_no  = sum(1 for c in cpd_no["candidates"]  if c["accepted"])
            accepted_yes = sum(1 for c in cpd_yes["candidates"] if c["accepted"])
            total        = len(cpd_no["candidates"])

            tm   = payload_yes.get("temporal_memory", {})

            row = {
                "case":             case["name"],
                "expected_sj":      case["expected_sj"],
                "expected_mech":    case["expected_mech"],
                "topology_stress":  round(r_no["topology_stress"], 4),
                "base_threshold":   round(base, 4),
                "thr_no_mem":       round(thr_no, 4),
                "thr_with_mem":     round(thr_yes, 4),
                "thr_delta":        round(thr_yes - thr_no, 4),
                "total_cps":        total,
                "accepted_no_mem":  accepted_no,
                "accepted_with_mem": accepted_yes,
                "accepted_delta":   accepted_yes - accepted_no,
                "full_sj":          r_no["full_series_sj"],
                "fused_no_mem":     r_no["fused_sj"],
                "fused_with_mem":   r_yes["fused_sj"],
                "mech_no_mem":      r_no["mechanism"],
                "mech_with_mem":    r_yes["mechanism"],
                "sj_changed":       r_no["fused_sj"] != r_yes["fused_sj"],
                "mech_changed":     r_no["mechanism"] != r_yes["mechanism"],
                "mem_burden":       round(r_yes.get("memory_burden", 0.0), 4),
                "dominant_mode":    r_yes.get("dominant_memory_mode"),
                "correct_no_mem":   r_no["fused_sj"] == case["expected_sj"],
                "correct_with_mem": r_yes["fused_sj"] == case["expected_sj"],
            }
            rows.append(row)
            full_outputs[case["name"]] = {
                "no_memory":   payload_no,
                "with_memory": payload_yes,
            }

    if verbose:
        _print_table(rows)

    return rows, full_outputs


# ─── display ──────────────────────────────────────────────────────────────────

def _print_table(rows: list[dict]) -> None:
    if not rows:
        print("No results.")
        return

    sep = "─" * 110
    print(sep)
    print(f"{'Case':<22} {'stress':>7} {'base':>6} {'thr_no':>7} {'thr_w':>7} {'Δthr':>7} "
          f"{'tot':>4} {'acc_n':>6} {'acc_w':>6} {'Δacc':>5} "
          f"{'burden':>7} {'dom_mode':<14} {'SJ?':>4} {'mech?':>5}")
    print(sep)

    for r in rows:
        sj_mark   = "  !" if r["sj_changed"]   else "   "
        mech_mark = "  !" if r["mech_changed"]  else "   "
        print(
            f"{r['case']:<22} "
            f"{r['topology_stress']:>7.4f} "
            f"{r['base_threshold']:>6.4f} "
            f"{r['thr_no_mem']:>7.4f} "
            f"{r['thr_with_mem']:>7.4f} "
            f"{r['thr_delta']:>+7.4f} "
            f"{r['total_cps']:>4} "
            f"{r['accepted_no_mem']:>6} "
            f"{r['accepted_with_mem']:>6} "
            f"{r['accepted_delta']:>+5} "
            f"{r['mem_burden']:>7.4f} "
            f"{(r['dominant_mode'] or 'none'):<14} "
            f"{sj_mark}   "
            f"{mech_mark}"
        )

    print(sep)
    print()
    print("Mechanism / SJ comparison")
    print(sep)
    hdr = f"{'Case':<22} {'exp_sj':<12} {'fused_no_mem':<14} {'fused_w_mem':<14} "  \
          f"{'mech_no_mem':<26} {'mech_w_mem':<26} {'ok_no':>6} {'ok_w':>5}"
    print(hdr)
    print(sep)

    for r in rows:
        print(
            f"{r['case']:<22} "
            f"{r['expected_sj']:<12} "
            f"{r['fused_no_mem']:<14} "
            f"{r['fused_with_mem']:<14} "
            f"{r['mech_no_mem']:<26} "
            f"{r['mech_with_mem']:<26} "
            f"{'✓' if r['correct_no_mem'] else '✗':>6} "
            f"{'✓' if r['correct_with_mem'] else '✗':>5}"
        )

    print(sep)
    n = len(rows)
    ok_no  = sum(1 for r in rows if r["correct_no_mem"])
    ok_yes = sum(1 for r in rows if r["correct_with_mem"])
    changed_sj   = sum(1 for r in rows if r["sj_changed"])
    changed_mech = sum(1 for r in rows if r["mech_changed"])
    print(f"\nSummary: {n} cases   "
          f"SJ correct (no mem): {ok_no}/{n}   "
          f"SJ correct (with mem): {ok_yes}/{n}   "
          f"SJ changed by memory: {changed_sj}   "
          f"mech changed: {changed_mech}")


# ─── main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Paired TEP memory comparison: enabled vs disabled."
    )
    parser.add_argument(
        "--output", default=None,
        help="Write full JSON results to this path (default: memory_comparison_results.json next to this script).",
    )
    args = parser.parse_args()

    print("Running paired TEP comparisons …\n")
    rows, full_outputs = run_comparison(verbose=True)

    out_path = Path(args.output) if args.output else Path(__file__).parent / "memory_comparison_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    summary = {
        "summary_rows": rows,
        "full_outputs":  full_outputs,
    }
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)

    print(f"\nFull results written to: {out_path}")
