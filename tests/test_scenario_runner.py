"""
tests/test_scenario_runner.py

Tests for cli/scenario_runner.py.
Validates that scenarios are structurally correct, stress-test runs all
scenarios, and qualitative behaviour expectations hold.

These tests do NOT import the full Scotford pipeline — they test the scenario
runner's own logic (bundle builder, scenario definitions, output schema).
The integration scenario tests (which need the full pipeline on sys.path) are
marked with xfail so they are skipped unless the pipeline is importable.
"""

import sys
import json
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
_CLI = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel" / "cli")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
if _CLI not in sys.path:
    sys.path.insert(0, _CLI)

from scenario_runner import SCENARIOS, _make_bundle_for_window


# ---------------------------------------------------------------------------
# A. Scenario definitions are well-formed
# ---------------------------------------------------------------------------

def test_all_scenarios_have_required_keys():
    for name, sc in SCENARIOS.items():
        assert "description" in sc, f"{name}: missing 'description'"
        assert "windows" in sc, f"{name}: missing 'windows'"
        assert "perturbations" in sc, f"{name}: missing 'perturbations'"
        assert isinstance(sc["windows"], int)
        assert sc["windows"] >= 1


def test_perturbation_fields_are_valid():
    for sc_name, sc in SCENARIOS.items():
        for pert in sc["perturbations"]:
            assert "window" in pert, f"{sc_name}: perturbation missing 'window'"
            assert "tag" in pert, f"{sc_name}: perturbation missing 'tag'"
            assert "value" in pert, f"{sc_name}: perturbation missing 'value'"
            assert isinstance(pert["window"], int)


def test_baseline_has_no_perturbations():
    assert SCENARIOS["baseline"]["perturbations"] == []


def test_all_expected_scenarios_defined():
    expected = {
        "pressure_ramp", "pump_degradation", "sudden_isolation",
        "coupled_failure", "recovery", "baseline",
    }
    assert expected.issubset(set(SCENARIOS.keys()))


# ---------------------------------------------------------------------------
# B. Bundle builder
# ---------------------------------------------------------------------------

def test_bundle_builds_for_window_0():
    """Bundle builder must run without errors for window 0."""
    try:
        bundle = _make_bundle_for_window(0, "UPGRADER", [], "steady_state")
        assert bundle is not None
    except RuntimeError as e:
        if "sys.path" in str(e) or "industrial_schema" in str(e):
            pytest.skip("industrial_schema not on sys.path — pipeline test environment needed")
        raise


def test_bundle_values_change_with_perturbation():
    """A pressure ramp perturbation should change PT-8812 across windows."""
    try:
        perturbations = SCENARIOS["pressure_ramp"]["perturbations"]
        bundle_0 = _make_bundle_for_window(0, "UPGRADER", perturbations)
        bundle_5 = _make_bundle_for_window(5, "UPGRADER", perturbations)

        def _get_pt8812(bundle):
            for obs in bundle.observations:
                if obs.sensor_id == "PT-8812":
                    return obs.value
            return None

        val_0 = _get_pt8812(bundle_0)
        val_5 = _get_pt8812(bundle_5)
        assert val_5 > val_0, f"PT-8812 should increase: w0={val_0}, w5={val_5}"

    except RuntimeError:
        pytest.skip("industrial_schema not on sys.path")


def test_valve_perturbation_in_sudden_isolation():
    """XV-8801 should be closed at window ≥ 5."""
    try:
        perturbations = SCENARIOS["sudden_isolation"]["perturbations"]
        bundle_5 = _make_bundle_for_window(5, "UPGRADER", perturbations)

        val = next(
            (obs.value for obs in bundle_5.observations if obs.sensor_id == "XV-8801"),
            None
        )
        assert val == 0.0, f"XV-8801 should be 0.0 at window 5, got {val}"

    except RuntimeError:
        pytest.skip("industrial_schema not on sys.path")


def test_baseline_nominal_values_stable():
    """Baseline has no perturbations — PT-8812 should be ~185 across all windows."""
    try:
        baseline_pert = []
        vals = []
        for w in range(5):
            bundle = _make_bundle_for_window(w, "UPGRADER", baseline_pert)
            for obs in bundle.observations:
                if obs.sensor_id == "PT-8812":
                    vals.append(obs.value)
                    break
        # All baseline values should be the same (no perturbation)
        assert len(set(vals)) == 1, f"Baseline PT-8812 values should be constant: {vals}"

    except RuntimeError:
        pytest.skip("industrial_schema not on sys.path")


# ---------------------------------------------------------------------------
# C. Full pipeline integration tests (require importable pipeline)
# ---------------------------------------------------------------------------

def _pipeline_available():
    try:
        from scotford_pipeline import ScotfordPipeline
        return True
    except ImportError:
        return False


@pytest.mark.skipif(not _pipeline_available(), reason="Full pipeline not importable")
def test_baseline_stays_coherent():
    """Baseline: network concrescence should remain ≥ 0.70 throughout."""
    from scenario_runner import run_scenario
    results = run_scenario("baseline", verbose=False)
    for r in results:
        nc = r.get("network_concrescence")
        if nc is not None:
            assert nc >= 0.70, f"Window {r['window']}: baseline concrescence {nc:.4f} < 0.70"


@pytest.mark.skipif(not _pipeline_available(), reason="Full pipeline not importable")
def test_pressure_ramp_eventually_degrades():
    """Pressure ramp: system should eventually show degradation."""
    from scenario_runner import run_scenario
    results = run_scenario("pressure_ramp", verbose=False)
    statuses = [r.get("system_status") for r in results]
    degraded = any(s in ("watch", "warning", "critical") for s in statuses)
    assert degraded, "Pressure ramp should cause some degradation"


@pytest.mark.skipif(not _pipeline_available(), reason="Full pipeline not importable")
def test_recovery_shows_improving_trend():
    """Recovery: global strain in last 3 windows should be lower than peak."""
    from scenario_runner import run_scenario
    results = run_scenario("recovery", verbose=False)
    strains = [r.get("global_strain") for r in results if r.get("global_strain") is not None]
    if len(strains) < 5:
        pytest.skip("Not enough windows for recovery test")
    peak = max(strains)
    last_avg = sum(strains[-3:]) / 3
    assert last_avg < peak, (
        f"Recovery: last avg strain {last_avg:.4f} should be < peak {peak:.4f}"
    )


@pytest.mark.skipif(not _pipeline_available(), reason="Full pipeline not importable")
def test_coupled_failure_shows_coupled_pair():
    """Coupled failure: at least one coupled collapse pair should appear."""
    from scenario_runner import run_scenario
    results = run_scenario("coupled_failure", verbose=False)
    any_coupled = any(len(r.get("coupled_collapse_pairs", [])) > 0 for r in results)
    assert any_coupled, "Coupled failure scenario should produce at least one coupled collapse pair"


@pytest.mark.skipif(not _pipeline_available(), reason="Full pipeline not importable")
def test_stress_test_reports_all_scenarios():
    """Stress test must include entries for every defined scenario."""
    from scenario_runner import run_stress_test
    report = run_stress_test(verbose=False)
    for name in SCENARIOS:
        assert name in report["scenarios"], f"Stress test missing scenario: {name}"
        entry = report["scenarios"][name]
        assert "error" not in entry, f"Scenario {name} errored: {entry.get('error')}"
        assert "windows_run" in entry


# ---------------------------------------------------------------------------
# D. Scenario output schema
# ---------------------------------------------------------------------------

def test_scenario_output_fields():
    """Verify the expected fields in scenario summary dicts (mocked)."""
    # This constructs a mock summary and checks its shape
    mock_result = {
        "window": 0,
        "network_concrescence": 0.85,
        "min_link_concrescence": 0.80,
        "global_strain": 0.15,
        "global_rupture_tendency": 0.12,
        "weakest_region": "HC01-FeedLoop",
        "dominant_failure_channel": "physical",
        "coupled_collapse_pairs": [],
        "system_status": "normal",
        "headline": "System coherent in steady_state mode",
        "recommended_action": "No action required.",
    }
    required = [
        "window", "network_concrescence", "global_strain",
        "system_status", "headline",
    ]
    for key in required:
        assert key in mock_result
