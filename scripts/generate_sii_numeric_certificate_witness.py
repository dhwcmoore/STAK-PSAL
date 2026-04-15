import json
import random
import os
import datetime
from pathlib import Path
import sys

# Ensure imports work when run from project root
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from structura_sentinel.validation.sii_numeric_certificate import (
    deterministic_cases,
    run_certificate_case,
    UNIT_ROUNDOFF,
)
from structura_sentinel.fusion.structural_instability_index import SIIWeights
import numpy as np

def random_monotone_array(rng, n, low, high):
    values = sorted(rng.uniform(low, high) for _ in range(n))
    return np.array(values, dtype=float)

def random_unit_array(rng, n, low=0.0, high=1.0):
    return np.array([rng.uniform(low, high) for _ in range(n)], dtype=float)

def main():
    report_dir = Path("validation/reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    
    # Run deterministic cases
    det_results = []
    det_violations = []
    det_worst_ratio = -1.0
    det_worst_case = None
    
    for payload in deterministic_cases():
        rows = run_certificate_case(**payload)
        for row in rows:
            det_results.append(row)
            if not row["within_bound"]:
                det_violations.append(row)
            if row["margin_ratio"] > det_worst_ratio:
                det_worst_ratio = row["margin_ratio"]
                det_worst_case = row
                
    # Run randomized sweep
    rng = random.Random(20260409)
    weights = SIIWeights(
        strain=1.00,
        strain_velocity=0.75,
        rupture_tendency=1.25,
        topology_loss=1.25,
        propagation_risk=1.00,
        memory_burden=1.10,
        persistence_tendency=0.80,
    )

    rand_total_checked = 0
    rand_violations = []
    rand_worst_ratio = -1.0
    rand_worst_row = None

    for trial in range(1000):
        n = rng.randint(5, 12)
        strain = random_monotone_array(rng, n, 0.05, 0.95)
        rupture_tendency = random_unit_array(rng, n, 0.02, 0.98)
        topology_loss = random_unit_array(rng, n, 0.02, 0.98)
        propagation_risk = random_unit_array(rng, n, 0.02, 0.98)
        memory_burden = random_unit_array(rng, n, 0.02, 0.98)

        rows = run_certificate_case(
            case_name=f"randomised_trial_{trial}",
            strain=strain,
            rupture_tendency=rupture_tendency,
            topology_loss=topology_loss,
            propagation_risk=propagation_risk,
            memory_burden=memory_burden,
            weights=weights,
        )

        for row in rows:
            rand_total_checked += 1
            if row["margin_ratio"] > rand_worst_ratio:
                rand_worst_ratio = row["margin_ratio"]
                rand_worst_row = row
            if not row["within_bound"]:
                rand_violations.append(row)

    total_checked = len(det_results) + rand_total_checked
    all_violations = det_violations + rand_violations
    
    global_worst_ratio = max(det_worst_ratio, rand_worst_ratio)
    global_worst_row = det_worst_case if det_worst_ratio > rand_worst_ratio else rand_worst_row
    
    # Construct JSON
    json_data = {
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "theorem": "sii_float_error Tmax Smax := 7 * u * Tmax + 6 * u * Smax",
            "unit_roundoff": UNIT_ROUNDOFF,
            "certified_constant": "7.0 * u * Wmax + 6.0 * u * Smax",
            "subnormal_note": "Inputs outside the normal regime (e.g. subnormals) are not bound by the standard relative error model."
        },
        "summary": {
            "total_points_checked": total_checked,
            "deterministic_points_checked": len(det_results),
            "randomized_points_checked": rand_total_checked,
            "worst_margin_ratio": global_worst_ratio,
            "violations_found": len(all_violations),
            "worst_case_info": global_worst_row
        },
        "deterministic_cases": det_results,
        "violations": all_violations
    }
    
    json_path = report_dir / "sii_numeric_certificate.json"
    with open(json_path, "w") as f:
        json.dump(json_data, f, indent=2)
        
    # Construct Markdown
    md_lines = [
        "# SII Numeric Certificate Evidence",
        "",
        "This report provides empirical evidence validating the formally proven absolute error bound for the Structural Instability Index (SII) floating-point calculation.",
        "",
        "## Theorem Context",
        f"- **Proved Bound**: `sii_float_error Tmax Smax := 7 * u * Tmax + 6 * u * Smax`",
        f"- **Unit Roundoff (u)**: `{UNIT_ROUNDOFF}`",
        "- **Note**: Subnormal inputs mathematically break the classical relative error model and are excluded from this standard verification.",
        "",
        "## Summary Statistics",
        f"- **Total Points Checked**: {total_checked}",
        f"- **Deterministic Points Checked**: {len(det_results)}",
        f"- **Randomised Points Checked**: {rand_total_checked}",
        f"- **Violations Found**: {len(all_violations)}",
        f"- **Global Worst Margin Ratio**: {global_worst_ratio:.6f}",
        "",
        "## Worst-Case Information",
        "The highest margin ratio observed across all tests was:",
        "```json",
        json.dumps(global_worst_row, indent=2),
        "```",
        "",
        "## Conclusion",
        "✅ **PASS**" if len(all_violations) == 0 else "❌ **FAIL**",
        "The runtime evaluation exactly respects the formally proved error bound across all deterministic cases and randomized sweeps." if len(all_violations) == 0 else "Violations of the certified bound were detected."
    ]
    
    md_path = report_dir / "sii_numeric_certificate.md"
    with open(md_path, "w") as f:
        f.write("\n".join(md_lines) + "\n")
        
    print(f"Generated {json_path} and {md_path}")

if __name__ == "__main__":
    main()