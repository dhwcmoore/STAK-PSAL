"""
cli/scenario_runner.py — Scenario simulation and stress-testing for Structura Sentinel.

Allows injecting anomalies into synthetic sensor bundles and observing how
concrescence evolves over multiple windows.

Two modes
---------
--simulate      Run a named scenario through N windows and print concrescence
                evolution.  Scenarios are defined in SCENARIOS below.

--stress-test   Run all scenarios and report which regions/channels first show
                coherence collapse, and at what window.

Usage
-----
    python3 scenario_runner.py --simulate pressure_ramp --windows 20
    python3 scenario_runner.py --stress-test --output stress_report.json
    python3 scenario_runner.py --simulate pump_degradation --windows 15 --area UPGRADER
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Scenario definitions
# ---------------------------------------------------------------------------

# Each scenario is a dict:
#   "description": str
#   "windows": int             (default number of windows)
#   "perturbations": list of dicts, each:
#       "window":  int          (0-indexed window where perturbation starts)
#       "tag":     str          (sensor tag to perturb)
#       "value":   float | callable(window_idx) -> float
#       "persist": bool         (if True, stays in effect for all subsequent windows)

SCENARIOS: Dict[str, Dict[str, Any]] = {

    "pressure_ramp": {
        "description": "Reactor pressure ramps up steadily — tests monotonic stability detection",
        "windows": 22,
        "perturbations": [
            {
                "window": 0,
                "tag": "PT-8812",
                "value": lambda w: 180.0 + w * 10.0,
                "persist": True,
            }
        ],
    },

    "pump_degradation": {
        "description": "Feed pump A flow degrades slowly — tests physical coherence and redundancy",
        "windows": 15,
        "perturbations": [
            {
                "window": 2,
                "tag": "FT-8801",
                "value": lambda w: max(400.0, 1200.0 - (w - 2) * 80.0),
                "persist": True,
            }
        ],
    },

    "sudden_isolation": {
        "description": "Block valve closes at window 5 — tests containment and mode coherence",
        "windows": 12,
        "perturbations": [
            {
                "window": 5,
                "tag": "XV-8801",
                "value": 0.0,    # valve closed
                "persist": True,
            }
        ],
    },

    "coupled_failure": {
        "description": "Pressure spike + pump loss simultaneously — tests coupled collapse detection",
        "windows": 15,
        "perturbations": [
            {
                "window": 3,
                "tag": "PT-8812",
                "value": lambda w: 240.0 + (w - 3) * 10.0,
                "persist": True,
            },
            {
                "window": 3,
                "tag": "FT-8801",
                "value": lambda w: max(0.0, 1100.0 - (w - 3) * 150.0),
                "persist": True,
            },
        ],
    },

    "recovery": {
        "description": "Flow drops then recovers — tests memory-kernel return to baseline",
        "windows": 18,
        "perturbations": [
            {
                "window": 3,
                "tag": "FT-8801",
                "value": lambda w: 500.0 if w <= 8 else min(1200.0, 500.0 + (w - 9) * 100.0),
                "persist": True,
            }
        ],
    },

    "baseline": {
        "description": "No perturbations — confirm system stays coherent under nominal conditions",
        "windows": 10,
        "perturbations": [],
    },
}


# ---------------------------------------------------------------------------
# Synthetic bundle builder (window-aware)
# ---------------------------------------------------------------------------

def _make_bundle_for_window(
    window_idx: int,
    area_id: str,
    perturbations: List[Dict[str, Any]],
    operating_mode_str: str = "steady_state",
):
    """
    Build a PlantObservationBundle for one simulation window.
    Applies active perturbations on top of nominal values.
    """
    try:
        from industrial_schema import (
            ComponentType, DataQuality, MeasurementType, OperatingMode,
            PlantObservationBundle, RunMode, TaggedObservation, TopologyMetadata,
            RedundancyClass, SafetyCriticality,
        )
        from site_profiles.scotford import SITE_NAME
    except ImportError:
        raise RuntimeError(
            "industrial_schema / site_profiles not on sys.path. "
            "Run from the structura_sentinel package root."
        )

    # Nominal sensor values
    nominal: Dict[str, float] = {
        "PT-8812": 185.0,
        "FT-8801": 1150.0,
        "FT-8802": 1100.0,
        "PT-8801": 190.0,
        "PT-8802": 188.0,
        "XV-8801": 1.0,
        "XV-8802": 1.0,
        "TT-8801": 320.0,
        "TT-8802": 318.0,
        "LT-8801": 1.4,
    }

    # Apply active perturbations
    values = dict(nominal)
    for pert in perturbations:
        if pert.get("persist", False) and window_idx >= pert["window"]:
            tag = pert["tag"]
            v = pert["value"]
            values[tag] = v(window_idx) if callable(v) else float(v)
        elif not pert.get("persist", False) and window_idx == pert["window"]:
            tag = pert["tag"]
            v = pert["value"]
            values[tag] = v(window_idx) if callable(v) else float(v)

    # Build observations
    t0 = datetime(2026, 4, 6, 0, 0, 0, tzinfo=timezone.utc) + timedelta(hours=window_idx)

    # each sensor gets its own component_id — avoids value clobbering when
    # multiple measurement types (pressure, level, flow) map to the same component.
    # profile physical relations reference the id that holds the right measurment.
    _COMP_META = {
        "PT-8812": ("R-101",     ComponentType.VESSEL,         MeasurementType.PRESSURE,    "psi"),
        "FT-8801": ("P-204A",    ComponentType.PUMP,           MeasurementType.FLOW,        "m3/h"),
        "FT-8802": ("P-204B",    ComponentType.PUMP,           MeasurementType.FLOW,        "m3/h"),
        "PT-8801": ("P-204A-PT", ComponentType.PUMP,           MeasurementType.PRESSURE,    "psi"),
        "PT-8802": ("P-204B-PT", ComponentType.PUMP,           MeasurementType.PRESSURE,    "psi"),
        "XV-8801": ("XV-8801",   ComponentType.VALVE,          MeasurementType.VALVE_STATE, "bool"),
        "XV-8802": ("XV-8802",   ComponentType.VALVE,          MeasurementType.VALVE_STATE, "bool"),
        "TT-8801": ("E-401A",    ComponentType.HEAT_EXCHANGER, MeasurementType.TEMPERATURE, "degC"),
        "TT-8802": ("E-401B",    ComponentType.HEAT_EXCHANGER, MeasurementType.TEMPERATURE, "degC"),
        "LT-8801": ("R-101-LT",  ComponentType.VESSEL,         MeasurementType.LEVEL,       "m"),
    }

    observations = []
    for tag, val in values.items():
        meta = _COMP_META.get(tag)
        if meta is None:
            continue
        comp_id, comp_type, meas_type, unit = meta
        observations.append(TaggedObservation(
            site=SITE_NAME,
            plant_area=area_id,
            unit_id="Hydrocracker-01",
            component_id=comp_id,
            component_type=comp_type,
            sensor_id=tag,
            timestamp=t0,
            measurement_type=meas_type,
            value=val,
            unit=unit,
            quality=DataQuality.GOOD,
        ))

    operating_mode = OperatingMode(operating_mode_str)

    topology = [
        TopologyMetadata(
            component_id="P-204A",
            process_area=area_id,
            safety_criticality=SafetyCriticality.SAFETY_CRITICAL,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.PRIMARY,
            nominal_adjacency=["R-101"],
            upstream_component="FeedLine-17",
            downstream_component="R-101",
            process_direction="forward",
        ),
        TopologyMetadata(
            component_id="P-204B",
            process_area=area_id,
            safety_criticality=SafetyCriticality.SAFETY_CRITICAL,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.SECONDARY,
            nominal_adjacency=["R-101"],
            upstream_component="FeedLine-17",
            downstream_component="R-101",
            process_direction="forward",
        ),
        TopologyMetadata(
            component_id="R-101",
            process_area=area_id,
            safety_criticality=SafetyCriticality.SAFETY_CRITICAL,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.NONE,
            nominal_adjacency=[],
        ),
        TopologyMetadata(
            component_id="XV-8801",
            process_area=area_id,
            safety_criticality=SafetyCriticality.HIGH,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.NONE,
            nominal_adjacency=["R-101"],
        ),
    ]

    return PlantObservationBundle(
        site=SITE_NAME,
        plant_area=area_id,
        operating_mode=operating_mode,
        window_start=t0,
        window_end=t0 + timedelta(minutes=59),
        run_mode=RunMode.DEMO,
        observations=observations,
        topology_metadata=topology,
        data_sources=[f"scenario_window_{window_idx:03d}"],
    )


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run_scenario(
    name: str,
    n_windows: Optional[int] = None,
    area_id: str = "UPGRADER",
    operating_mode: str = "steady_state",
    verbose: bool = True,
) -> List[Dict[str, Any]]:
    """
    Run a named scenario for n_windows steps.

    Returns a list of window summaries:
        [{"window": int, "network_concrescence": float, "global_strain": float,
          "weakest_region": str, "system_status": str, "headline": str}, ...]
    """
    scenario = SCENARIOS.get(name)
    if scenario is None:
        raise ValueError(
            f"Unknown scenario: {name!r}. Available: {list(SCENARIOS)}"
        )

    n = n_windows or scenario["windows"]
    perturbations = scenario["perturbations"]

    # Import here to avoid circular deps at module level
    from scotford_pipeline import ScotfordPipeline

    pipeline = ScotfordPipeline(area_id=area_id)
    results = []

    if verbose:
        print(f"\n{'='*60}")
        print(f"Scenario: {name}")
        print(f"  {scenario['description']}")
        print(f"  Windows: {n}  |  Area: {area_id}  |  Mode: {operating_mode}")
        print(f"{'='*60}")
        print(f"{'Win':>4}  {'NetC':>7}  {'Strain':>7}  {'Rupture':>8}  Status      Weakest")
        print(f"{'-'*68}")

    for w in range(n):
        bundle = _make_bundle_for_window(w, area_id, perturbations, operating_mode)
        try:
            sealed = pipeline.run_from_bundle(bundle)
            gc = (sealed._data or {}).get("global_concrescence", {})
            se = (sealed._data or {}).get("system_explanation", {})

            summary = {
                "window": w,
                "network_concrescence": gc.get("network_concrescence", 1.0),
                "min_link_concrescence": gc.get("min_link_concrescence", 1.0),
                "global_strain": gc.get("global_strain", 0.0),
                "global_rupture_tendency": gc.get("global_rupture_tendency", 0.0),
                "weakest_region": gc.get("weakest_region", ""),
                "dominant_failure_channel": gc.get("dominant_failure_channel", ""),
                "coupled_collapse_pairs": gc.get("coupled_collapse_pairs", []),
                "system_status": se.get("status", "unknown"),
                "headline": se.get("headline", ""),
                "recommended_action": se.get("recommended_action", ""),
            }
        except Exception as exc:
            summary = {
                "window": w,
                "network_concrescence": None,
                "global_strain": None,
                "global_rupture_tendency": None,
                "weakest_region": "ERROR",
                "system_status": "error",
                "headline": str(exc),
            }

        results.append(summary)

        if verbose:
            nc = summary.get("network_concrescence")
            gs = summary.get("global_strain")
            grt = summary.get("global_rupture_tendency")
            status = summary.get("system_status", "?")
            weakest = summary.get("weakest_region", "?")
            nc_s  = f"{nc:.4f}" if nc is not None else "  ERR "
            gs_s  = f"{gs:.4f}" if gs is not None else "  ERR "
            grt_s = f"{grt:.4f}" if grt is not None else "  ERR "
            print(f"{w:>4}  {nc_s:>7}  {gs_s:>7}  {grt_s:>8}  {status:<10} {weakest}")

    if verbose:
        print()

    return results


def run_stress_test(
    area_id: str = "UPGRADER",
    output_path: Optional[str] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """
    Run all scenarios and report:
      - first window where system enters 'warning' or 'critical'
      - dominant failure channel per scenario
      - weakest region per scenario
    """
    report = {"scenarios": {}}

    for name, scenario in SCENARIOS.items():
        if verbose:
            print(f"Running: {name} ...", end=" ", flush=True)
        try:
            results = run_scenario(name, area_id=area_id, verbose=False)
        except Exception as exc:
            report["scenarios"][name] = {"error": str(exc)}
            if verbose:
                print(f"ERROR: {exc}")
            continue

        # First window at warning/critical
        first_warn = next(
            (r["window"] for r in results if r.get("system_status") in ("warning", "critical")),
            None,
        )
        first_crit = next(
            (r["window"] for r in results if r.get("system_status") == "critical"),
            None,
        )

        # Min concrescence achieved
        concs = [r.get("network_concrescence") for r in results if r.get("network_concrescence") is not None]
        min_c = min(concs) if concs else None

        # Dominant failure channel (from last non-error window)
        last_good = next((r for r in reversed(results) if r.get("system_status") != "error"), None)
        dom_ch = last_good.get("dominant_failure_channel", "") if last_good else ""
        weakest = last_good.get("weakest_region", "") if last_good else ""

        report["scenarios"][name] = {
            "description": scenario["description"],
            "windows_run": len(results),
            "first_warning_window": first_warn,
            "first_critical_window": first_crit,
            "min_network_concrescence": round(min_c, 4) if min_c is not None else None,
            "dominant_failure_channel": dom_ch,
            "weakest_region_final": weakest,
        }
        if verbose:
            status = "OK (no degradation)" if first_warn is None else f"first_warn={first_warn}"
            print(status)

    if output_path:
        Path(output_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
        if verbose:
            print(f"\nStress test report written to {output_path}")

    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Structura Sentinel — Scenario Runner")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--simulate",    type=str, metavar="SCENARIO",
                      help=f"Run named scenario. Choices: {list(SCENARIOS)}")
    mode.add_argument("--stress-test", action="store_true",
                      help="Run all scenarios and produce a stress report")
    mode.add_argument("--list",        action="store_true",
                      help="List available scenarios and exit")
    p.add_argument("--windows", type=int, default=None,
                   help="Number of windows to simulate (overrides scenario default)")
    p.add_argument("--area",    type=str, default="UPGRADER",
                   help="Plant area ID (default: UPGRADER)")
    p.add_argument("--mode",    type=str, default="steady_state",
                   help="Operating mode (default: steady_state)")
    p.add_argument("--output",  type=str, default=None,
                   help="Write results to this JSON file")
    return p.parse_args()


def main() -> None:
    args = _parse_args()

    if args.list:
        print("\nAvailable scenarios:")
        for name, sc in SCENARIOS.items():
            print(f"  {name:<22} {sc['description']}")
        return

    if args.stress_test:
        report = run_stress_test(area_id=args.area, output_path=args.output)
        if not args.output:
            print(json.dumps(report, indent=2))
        return

    # --simulate
    results = run_scenario(
        name=args.simulate,
        n_windows=args.windows,
        area_id=args.area,
        operating_mode=args.mode,
        verbose=True,
    )
    if args.output:
        Path(args.output).write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"Results written to {args.output}")


if __name__ == "__main__":
    main()
