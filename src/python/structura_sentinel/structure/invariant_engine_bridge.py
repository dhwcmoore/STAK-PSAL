import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[4]
SRC_PYTHON = PROJECT_ROOT / "src" / "python"
if str(SRC_PYTHON) not in sys.path:
    sys.path.insert(0, str(SRC_PYTHON))

INVARIANT_DIR = PROJECT_ROOT / "src" / "python" / "structura_sentinel" / "invariants"
OCAML_DIR = PROJECT_ROOT / "src" / "ocaml"
STRUCTURAL_CLASSIFIER = OCAML_DIR / "_build" / "default" / "structural_judgement.exe"


def build_structural_classifier() -> None:
    if not OCAML_DIR.exists():
        raise FileNotFoundError(f"OCaml directory not found: {OCAML_DIR}")

    proc = subprocess.run(
        [
            "dune",
            "build",
            "--root",
            str(OCAML_DIR),
            "structural_judgement.exe",
        ],
        text=True,
        capture_output=True,
        check=False,
    )

    if proc.returncode != 0:
        raise RuntimeError(
            "Failed to build structural_judgement.exe.\n\n"
            f"STDOUT:\n{proc.stdout}\n\n"
            f"STDERR:\n{proc.stderr}"
        )


def classify_structural_judgement(nominal_betti: dict, fault_betti: dict) -> str:
    if not nominal_betti or not fault_betti:
        return "SJ_NoBreak"

    if not STRUCTURAL_CLASSIFIER.exists():
        build_structural_classifier()

    nominal_b0 = nominal_betti.get("b0", 0)
    nominal_b1 = nominal_betti.get("b1", 0)
    fault_b0 = fault_betti.get("b0", 0)
    fault_b1 = fault_betti.get("b1", 0)

    proc = subprocess.run(
        [
            str(STRUCTURAL_CLASSIFIER),
            str(nominal_b0),
            str(nominal_b1),
            str(fault_b0),
            str(fault_b1),
        ],
        cwd=str(OCAML_DIR),
        text=True,
        capture_output=True,
        check=False,
    )

    if proc.returncode != 0:
        raise RuntimeError(
            "Structural classifier failed.\n\n"
            f"STDOUT:\n{proc.stdout}\n\n"
            f"STDERR:\n{proc.stderr}"
        )

    return proc.stdout.strip()


def generate_advisories(nominal_betti: dict, fault_betti: dict) -> list[dict]:
    advisories = []

    db0 = fault_betti.get("b0", 0) - nominal_betti.get("b0", 0)
    db1 = fault_betti.get("b1", 0) - nominal_betti.get("b1", 0)

    if db0 > 0:
        advisories.append(
            {
                "code": "CONNECTIVITY_PARTITION",
                "severity": "CRITICAL",
                "delta_b0": db0,
                "message": (
                    f"Connected components increased from {nominal_betti.get('b0')} "
                    f"to {fault_betti.get('b0')}."
                ),
            }
        )

    if db1 < 0:
        advisories.append(
            {
                "code": "CLUSTER_RING_VIOLATED",
                "severity": "WARNING",
                "delta_b1": db1,
                "message": (
                    f"Cycle count dropped from {nominal_betti.get('b1')} "
                    f"to {fault_betti.get('b1')}."
                ),
            }
        )

    if db1 > 0:
        advisories.append(
            {
                "code": "UNEXPECTED_CYCLE",
                "severity": "WARNING",
                "delta_b1": db1,
                "message": (
                    f"Cycle count increased from {nominal_betti.get('b1')} "
                    f"to {fault_betti.get('b1')}."
                ),
            }
        )

    if not advisories:
        advisories.append(
            {
                "code": "NOMINAL",
                "severity": "OK",
                "message": "No structural violation detected.",
            }
        )

    return advisories


def _dedupe_advisories(advisories: list[dict]) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    result: list[dict] = []

    for adv in advisories:
        key = (adv.get("code", ""), adv.get("message", ""))
        if key in seen:
            continue
        seen.add(key)
        result.append(adv)

    return result


def _format_raw_output(stages: list[dict], stage_advisories: list[list[dict]]) -> str:
    lines = ["=== Cluster Invariant Demo ==="]

    for idx, (stage, advisories) in enumerate(zip(stages, stage_advisories), start=1):
        lines.append(f"STAGE {idx} — {stage['region_id']}")
        lines.append(f"System: {stage['system']}")
        lines.append(f"Betti: {{0: {stage['b0']}, 1: {stage['b1']}}}")

        for adv in advisories:
            severity = adv.get("severity", "INFO")
            code = adv.get("code", "UNKNOWN")
            message = adv.get("message", "")
            lines.append(f"[{severity}] {code} {message}")

        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def run_invariants() -> dict:
    if not INVARIANT_DIR.exists():
        raise FileNotFoundError(f"Invariant directory not found: {INVARIANT_DIR}")

    try:
        from structura_sentinel.invariants.demos.chiplet_monitor_demo import (
            example_chiplet_ring_link_fault,
            example_chiplet_ring_nominal,
            example_chiplet_ring_partition,
            run_pipeline,
        )
    except Exception as exc:
        raise RuntimeError(
            "Failed to import multi-stage invariant demo from "
            "structura_sentinel.invariants.demos.chiplet_monitor_demo"
        ) from exc

    _, _, pay_nom = run_pipeline(example_chiplet_ring_nominal)
    nominal_betti = {
        "b0": int(pay_nom["homology"]["betti"].get("0", 0)),
        "b1": int(pay_nom["homology"]["betti"].get("1", 0)),
    }

    _, _, pay_link_fault = run_pipeline(example_chiplet_ring_link_fault)
    phase1_betti = {
        "b0": int(pay_link_fault["homology"]["betti"].get("0", 0)),
        "b1": int(pay_link_fault["homology"]["betti"].get("1", 0)),
    }

    _, _, pay_partition = run_pipeline(example_chiplet_ring_partition)
    phase2_betti = {
        "b0": int(pay_partition["homology"]["betti"].get("0", 0)),
        "b1": int(pay_partition["homology"]["betti"].get("1", 0)),
    }

    stages = [
        {
            "region_id": "warmup",
            "system": "cluster_nominal",
            "b0": nominal_betti["b0"],
            "b1": nominal_betti["b1"],
        },
        {
            "region_id": "phase1",
            "system": "cluster_link_fault",
            "b0": phase1_betti["b0"],
            "b1": phase1_betti["b1"],
        },
        {
            "region_id": "phase2",
            "system": "cluster_partition",
            "b0": phase2_betti["b0"],
            "b1": phase2_betti["b1"],
        },
    ]

    advisories_stage1 = generate_advisories(nominal_betti, phase1_betti)
    advisories_stage2 = generate_advisories(phase1_betti, phase2_betti)
    advisories = _dedupe_advisories(advisories_stage1 + advisories_stage2)

    fault_betti = phase2_betti
    structural_inputs = {
        "nominal_b0": nominal_betti["b0"],
        "nominal_b1": nominal_betti["b1"],
        "fault_b0": fault_betti["b0"],
        "fault_b1": fault_betti["b1"],
    }

    structural_judgement = classify_structural_judgement(nominal_betti, fault_betti)
    raw_output = _format_raw_output(
        stages,
        [
            [],
            advisories_stage1,
            advisories_stage2,
        ],
    )

    return {
        "engine": "boundary-invariants",
        "mode": "real",
        "stages": stages,
        "nominal_betti": nominal_betti,
        "fault_betti": fault_betti,
        "structural_inputs": structural_inputs,
        "structural_judgement": structural_judgement,
        "structural_judgement_source": "ocaml",
        "structural_semantics_version": "v1",
        "advisories": advisories,
        "raw_output": raw_output,
    }


if __name__ == "__main__":
    print(json.dumps(run_invariants(), indent=2))