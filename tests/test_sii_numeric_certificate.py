from __future__ import annotations

import random

import numpy as np
import pytest

from structura_sentinel.fusion.structural_instability_index import (
    SIIWeights,
)

from structura_sentinel.validation.sii_numeric_certificate import (
    deterministic_cases,
    run_certificate_case,
)


@pytest.mark.parametrize("payload", deterministic_cases(), ids=lambda x: x["case_name"])
def test_sii_float_error_within_certified_bound_deterministic(payload: dict) -> None:
    rows = run_certificate_case(**payload)

    failures = [row for row in rows if not row["within_bound"]]
    if failures:
        lines = []
        for row in failures:
            lines.append(
                f"case={row['case']} idx={row['index']} "
                f"float={row['float_score']:.18e} "
                f"decimal={row['decimal_score']:.18e} "
                f"abs_error={row['abs_error']:.18e} "
                f"bound={row['proved_bound']:.18e} "
                f"ratio={row['margin_ratio']:.6f}"
            )
        pytest.fail("Certified bound violation(s):\n" + "\n".join(lines))

    # Optional visibility in pytest -q -s runs
    for row in rows:
        print(
            f"{row['case']} idx={row['index']} "
            f"float={row['float_score']:.18e} "
            f"decimal={row['decimal_score']:.18e} "
            f"abs_error={row['abs_error']:.18e} "
            f"bound={row['proved_bound']:.18e} "
            f"ratio={row['margin_ratio']:.6f}"
        )


def random_monotone_array(rng: random.Random, n: int, low: float, high: float) -> np.ndarray:
    """
    Generates a nondecreasing array in [low, high].
    """
    values = sorted(rng.uniform(low, high) for _ in range(n))
    return np.array(values, dtype=float)


def random_unit_array(rng: random.Random, n: int, low: float = 0.0, high: float = 1.0) -> np.ndarray:
    return np.array([rng.uniform(low, high) for _ in range(n)], dtype=float)


def test_sii_float_error_within_certified_bound_randomised() -> None:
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

    total_checked = 0
    worst_ratio = -1.0
    worst_row = None

    for trial in range(1000):
        n = rng.randint(5, 12)

        # Keep everything in a moderate normal regime.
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
            total_checked += 1
            if row["margin_ratio"] > worst_ratio:
                worst_ratio = row["margin_ratio"]
                worst_row = row
            assert row["within_bound"], (
                f"Certified bound violation in {row['case']} idx={row['index']}: "
                f"float={row['float_score']:.18e}, "
                f"decimal={row['decimal_score']:.18e}, "
                f"abs_error={row['abs_error']:.18e}, "
                f"bound={row['proved_bound']:.18e}, "
                f"ratio={row['margin_ratio']:.6f}"
            )

    assert total_checked > 0, "No admissible randomised points were checked"

    print(
        f"Checked {total_checked} admissible points. "
        f"Worst margin ratio={worst_ratio:.6f} at "
        f"{worst_row['case']} idx={worst_row['index']}"
    )


def test_sii_float_error_subnormal_regime() -> None:
    """
    Deliberately test inputs in the subnormal regime (e.g. < 2^-1022).
    The relative error bound u*|x| mathematically breaks down here, which 
    is why it is admitted at the boundary of our Flocq formalisation.
    """
    weights = SIIWeights(
        strain=1.0, strain_velocity=1.0, rupture_tendency=1.0,
        topology_loss=1.0, propagation_risk=1.0, memory_burden=1.0, persistence_tendency=1.0
    )
    
    # Subnormal values around 1e-320
    strain = np.array([1e-320, 2e-320])
    rupture_tendency = np.array([1e-320, 2e-320])
    topology_loss = np.array([1e-320, 2e-320])
    propagation_risk = np.array([1e-320, 2e-320])
    memory_burden = np.array([1e-320, 2e-320])

    rows = run_certificate_case(
        case_name="subnormal_regime",
        strain=strain,
        rupture_tendency=rupture_tendency,
        topology_loss=topology_loss,
        propagation_risk=propagation_risk,
        memory_burden=memory_burden,
        weights=weights,
        allow_subnormal=True,
    )

    for row in rows:
        print(
            f"SUBNORMAL {row['case']} idx={row['index']} "
            f"float={row['float_score']:.18e} "
            f"decimal={row['decimal_score']:.18e} "
            f"abs_error={row['abs_error']:.18e} "
            f"proved_bound={row['proved_bound']:.18e}"
        )
