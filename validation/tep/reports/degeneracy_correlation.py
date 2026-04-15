"""
validation/tep/reports/degeneracy_correlation.py

Phase 2C analysis: correlate old degeneracy signals with new dispersion metrics.

For each accepted CP across all real TEP cases, dumps a table of:
  case | cp | beta1_ratio | saturation_flag | degeneracy_flag | cov_trace | median_dist

Sorted by cov_trace ascending so the most-collapsed cases appear at the top.

Agreement patterns to look for:
  Case A — all low                  → consistent evidence of collapse
  Case B — old flags set, new low   → old proxy is firing without metric collapse
  Case C — new low, old flags clear → collapse not caught by old proxy

Also prints per-case global stress_components including degeneracy_penalty
and the new global dispersion metrics.

Usage
-----
    python3 validation/tep/reports/degeneracy_correlation.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(_ROOT))

from validation.tep.runners.coupled_runner import run_coupled
from validation.core.memory import TEP_MEMORY_PROFILE_V1

# ─── case registry ────────────────────────────────────────────────────────────

_REAL_RUNS = _ROOT / "validation" / "tep" / "outputs" / "real_runs"

CASES = [
    {"name": "IDV0_nominal",    "run_dir": "real_idv0_test", "expected": "SJ_SAFE"},
    {"name": "IDV1_transient",  "run_dir": "real_idv1_test", "expected": "SJ_SHIFT"},
    {"name": "IDV2_closed_loop","run_dir": "real_idv2_test", "expected": "SJ_SHIFT"},
    {"name": "IDV6_collapse",   "run_dir": "real_idv6_test", "expected": "SJ_RUPTURE"},
]

# ─── collect ──────────────────────────────────────────────────────────────────

def collect_rows() -> tuple[list[dict], list[dict]]:
    cp_rows: list[dict]     = []
    global_rows: list[dict] = []

    for case in CASES:
        adapted = _REAL_RUNS / case["run_dir"] / "adapted.json"
        if not adapted.exists():
            print(f"  SKIP {case['name']} — adapted.json not found", flush=True)
            continue

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "coupled.json"
            run_coupled(
                payload_path   = adapted,
                output_path    = out,
                window_size    = 40,
                stride         = 5,
                cp_half_width  = 50,
                cp_min_sep     = 50,
                normalise      = True,
                memory_profile = TEP_MEMORY_PROFILE_V1,
            )
            with out.open() as f:
                payload = json.load(f)

        sc = payload["global_topology"]["stress_components"]
        global_rows.append({
            "case":                  case["name"],
            "topology_stress":       round(payload["global_topology"]["topology_stress"], 4),
            "degeneracy_penalty":    sc.get("degeneracy_penalty"),
            "cov_trace_global":      sc.get("covariance_trace_global"),
            "mpd_global":            sc.get("median_pairwise_distance_global"),
            "fused_sj":              payload["final"]["sj"],
            "mechanism":             payload["final"]["mechanism"],
        })

        for chk in payload["local_topology_checks"]:
            cp_rows.append({
                "case":             case["name"],
                "cp":               chk["cp"],
                "beta1_ratio":      chk.get("beta1_ratio"),
                "saturation_flag":  chk.get("saturation_flag", False),
                "degeneracy_flag":  chk.get("degeneracy_flag", False),
                "post_variance":    chk.get("post_variance"),
                "cov_trace":        chk.get("covariance_trace"),
                "median_dist":      chk.get("median_pairwise_distance"),
                "mechanism":        chk.get("mechanism"),
            })

    # Sort by cov_trace ascending (None last)
    cp_rows.sort(key=lambda r: (r["cov_trace"] is None, r["cov_trace"] or 0.0))
    return cp_rows, global_rows


# ─── classify agreement ───────────────────────────────────────────────────────

def _agreement(row: dict) -> str:
    """
    Categorise the old-vs-new agreement for a single CP row.

    Thresholds are provisional — the whole point of this table is to
    discover what the actual thresholds should be.
    """
    old_flags = row["saturation_flag"] or row["degeneracy_flag"]
    # 'low' means the new metric suggests collapse
    ct  = row["cov_trace"]
    mpd = row["median_dist"]
    new_low = (ct is not None and ct < 0.1) or (mpd is not None and mpd < 0.5)

    if old_flags and new_low:
        return "A_agree_collapse"
    if old_flags and not new_low:
        return "B_old_only"          # old proxy firing alone
    if not old_flags and new_low:
        return "C_new_only"          # new metric sees collapse, old missed it
    return "D_agree_normal"


# ─── display ──────────────────────────────────────────────────────────────────

SEP = "─" * 120

def _print_global(global_rows: list[dict]) -> None:
    print("\nGlobal stress components")
    print(SEP)
    print(f"{'Case':<22} {'stress':>7} {'deg_pen':>8} {'cov_global':>12} {'mpd_global':>12} "
          f"{'sj':<12} {'mechanism'}")
    print(SEP)
    for r in global_rows:
        print(
            f"{r['case']:<22} "
            f"{r['topology_stress']:>7.4f} "
            f"{str(r['degeneracy_penalty']):>8} "
            f"{_fmt(r['cov_trace_global']):>12} "
            f"{_fmt(r['mpd_global']):>12} "
            f"{r['fused_sj']:<12} "
            f"{r['mechanism']}"
        )
    print(SEP)


def _fmt(v) -> str:
    if v is None:
        return "None"
    return f"{v:.4f}"


def _print_cp_table(cp_rows: list[dict]) -> None:
    print("\nPer-CP dispersion table  (sorted by cov_trace ↑)")
    print(SEP)
    print(f"{'Case':<22} {'cp':>5} {'β₁_ratio':>9} {'sat':>4} {'deg':>4} "
          f"{'post_var':>10} {'cov_trace':>10} {'median_dist':>12} "
          f"{'agreement':<20} {'mechanism'}")
    print(SEP)
    for r in cp_rows:
        ag = _agreement(r)
        marker = "  <--" if ag in ("B_old_only", "C_new_only") else ""
        print(
            f"{r['case']:<22} "
            f"{r['cp']:>5} "
            f"{_fmt(r['beta1_ratio']):>9} "
            f"{'T' if r['saturation_flag'] else 'F':>4} "
            f"{'T' if r['degeneracy_flag'] else 'F':>4} "
            f"{_fmt(r['post_variance']):>10} "
            f"{_fmt(r['cov_trace']):>10} "
            f"{_fmt(r['median_dist']):>12} "
            f"{ag:<20} "
            f"{r['mechanism']}{marker}"
        )
    print(SEP)

    # Summary counts
    from collections import Counter
    counts = Counter(_agreement(r) for r in cp_rows)
    print(f"\nAgreement breakdown:  {dict(counts)}")
    print(f"Total accepted CPs:   {len(cp_rows)}")


def _print_top10(cp_rows: list[dict]) -> None:
    print("\nTop 10 lowest cov_trace (most collapsed post-windows)")
    print(SEP)
    print(f"{'Case':<22} {'cp':>5} {'cov_trace':>10} {'median_dist':>12} "
          f"{'sat':>4} {'deg':>4} {'post_var':>10} {'mechanism'}")
    print(SEP)
    for r in cp_rows[:10]:
        print(
            f"{r['case']:<22} "
            f"{r['cp']:>5} "
            f"{_fmt(r['cov_trace']):>10} "
            f"{_fmt(r['median_dist']):>12} "
            f"{'T' if r['saturation_flag'] else 'F':>4} "
            f"{'T' if r['degeneracy_flag'] else 'F':>4} "
            f"{_fmt(r['post_variance']):>10} "
            f"{r['mechanism']}"
        )
    print(SEP)


# ─── main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Collecting per-CP dispersion data …\n")
    cp_rows, global_rows = collect_rows()

    _print_global(global_rows)
    _print_cp_table(cp_rows)
    _print_top10(cp_rows)

    out_path = Path(__file__).parent / "degeneracy_correlation_results.json"
    with out_path.open("w") as f:
        json.dump({"global": global_rows, "per_cp": cp_rows}, f, indent=2, default=str)
    print(f"\nFull results → {out_path}")
