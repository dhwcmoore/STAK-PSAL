from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, getcontext
import math

import numpy as np

from structura_sentinel.fusion.structural_instability_index import (
    SIIWeights,
    SIIThresholds,
    compute_sii,
)

# High precision for the "near-real" reference computation
getcontext().prec = 80

# IEEE-754 binary64 smallest positive normal number
MIN_NORMAL_FLOAT64 = float.fromhex("0x1.0p-1022")

# Unit roundoff used in the Rocq layer
UNIT_ROUNDOFF = 2.0 ** -53


def D(x: float | str | Decimal) -> Decimal:
    """Stable Decimal conversion."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, str):
        return Decimal(x)
    return Decimal(repr(float(x)))


def decimal_gradient_edge_order_1(values: list[Decimal]) -> list[Decimal]:
    """
    Matches NumPy gradient(..., edge_order=1) on a uniform grid.
    """
    n = len(values)
    if n < 2:
        raise ValueError("Need at least two points for gradient")
    if n == 2:
        return [values[1] - values[0], values[1] - values[0]]

    out: list[Decimal] = [Decimal("0")] * n
    out[0] = values[1] - values[0]
    for i in range(1, n - 1):
        out[i] = (values[i + 1] - values[i - 1]) / Decimal("2")
    out[n - 1] = values[n - 1] - values[n - 2]
    return out


def decimal_cummax(values: list[Decimal]) -> list[Decimal]:
    out: list[Decimal] = []
    current = values[0]
    for v in values:
        if v > current:
            current = v
        out.append(current)
    return out


def decimal_persistence_tendency(strain: list[Decimal]) -> list[Decimal]:
    cummax = decimal_cummax(strain)
    return [cm / D(i + 1) for i, cm in enumerate(cummax)]


def pointwise_float_kernel(weights: SIIWeights, components: dict[str, float]) -> float:
    """
    Mirrors the left-associated order in the OCaml basic float engine and Rocq file.
    """
    return (
        weights.strain * components["strain"]
        + weights.strain_velocity * components["strain_velocity"]
        + weights.rupture_tendency * components["rupture_tendency"]
        + weights.topology_loss * components["topology_loss"]
        + weights.propagation_risk * components["propagation_risk"]
        + weights.memory_burden * components["memory_burden"]
        + weights.persistence_tendency * components["persistence_tendency"]
    )


def pointwise_decimal_kernel(weights: SIIWeights, components: dict[str, Decimal]) -> Decimal:
    """
    High-precision reference for the same left-associated weighted sum.
    """
    ws = D(weights.strain)
    wsv = D(weights.strain_velocity)
    wr = D(weights.rupture_tendency)
    wt = D(weights.topology_loss)
    wp = D(weights.propagation_risk)
    wm = D(weights.memory_burden)
    wpt = D(weights.persistence_tendency)

    s = components["strain"]
    sv = components["strain_velocity"]
    r = components["rupture_tendency"]
    t = components["topology_loss"]
    p = components["propagation_risk"]
    m = components["memory_burden"]
    pt = components["persistence_tendency"]

    x1 = ws * s
    x2 = wsv * sv
    x3 = wr * r
    x4 = wt * t
    x5 = wp * p
    x6 = wm * m
    x7 = wpt * pt

    # Explicit left fold to mirror the engine and proof
    return (((((x1 + x2) + x3) + x4) + x5) + x6) + x7


def _rocq_rounded_partial_sum_bound(Wmax: float) -> float:
    """
    Mirrors the exact left-fold error accumulation proved in SIIKernelFloatFlocq.v.
    """
    u = UNIT_ROUNDOFF
    t = Wmax + u * Wmax
    
    b12_pre = 2.0 * t
    b12 = b12_pre + u * b12_pre
    
    b123_pre = b12 + t
    b123 = b123_pre + u * b123_pre
    
    b1234_pre = b123 + t
    b1234 = b1234_pre + u * b1234_pre
    
    b12345_pre = b1234 + t
    b12345 = b12345_pre + u * b12345_pre
    
    b123456_pre = b12345 + t
    b123456 = b123456_pre + u * b123456_pre
    
    b1234567_pre = b123456 + t
    
    return b1234567_pre


def certified_bound(weights: SIIWeights) -> float:
    """
    Certified absolute error envelope for one scalar SII evaluation.

    This implements the exact theorem proved in Rocq:
      sii_float_error Tmax Smax := 7 * u * Tmax + 6 * u * Smax
    """
    Wmax = max(asdict(weights).values())
    u = UNIT_ROUNDOFF
    Smax = _rocq_rounded_partial_sum_bound(Wmax)
    return 7.0 * u * Wmax + 6.0 * u * Smax


def all_components_within_normal_regime(components: dict[str, float]) -> bool:
    """
    Conservative admissibility check for the certificate demonstration.
    """
    for value in components.values():
        if not math.isfinite(value):
            return False
        if value < 0.0 or value > 1.0:
            return False
        if value != 0.0 and abs(value) < MIN_NORMAL_FLOAT64:
            return False
    return True


def build_decimal_reference_components(
    strain: np.ndarray,
    rupture_tendency: np.ndarray,
    topology_loss: np.ndarray,
    propagation_risk: np.ndarray,
    memory_burden: np.ndarray,
) -> list[dict[str, Decimal]]:
    """
    Build the 7 per-timestep Decimal component dictionaries that correspond to compute_sii().
    """
    strain_d = [D(x) for x in strain.tolist()]
    rupture_d = [D(x) for x in rupture_tendency.tolist()]
    topology_d = [D(x) for x in topology_loss.tolist()]
    propagation_d = [D(x) for x in propagation_risk.tolist()]
    memory_d = [D(x) for x in memory_burden.tolist()]

    strain_velocity_d = decimal_gradient_edge_order_1(strain_d)
    persistence_d = decimal_persistence_tendency(strain_d)

    out: list[dict[str, Decimal]] = []
    for i in range(len(strain_d)):
        out.append(
            {
                "strain": strain_d[i],
                "strain_velocity": strain_velocity_d[i],
                "rupture_tendency": rupture_d[i],
                "topology_loss": topology_d[i],
                "propagation_risk": propagation_d[i],
                "memory_burden": memory_d[i],
                "persistence_tendency": persistence_d[i],
            }
        )
    return out


def build_float_runtime_components(result, idx: int) -> dict[str, float]:
    return {
        "strain": float(result.strain[idx]),
        "strain_velocity": float(result.strain_velocity[idx]),
        "rupture_tendency": float(result.rupture_tendency[idx]),
        "topology_loss": float(result.topology_loss[idx]),
        "propagation_risk": float(result.propagation_risk[idx]),
        "memory_burden": float(result.memory_burden[idx]),
        "persistence_tendency": float(result.persistence_tendency[idx]),
    }


def run_certificate_case(
    *,
    case_name: str,
    strain: np.ndarray,
    rupture_tendency: np.ndarray,
    topology_loss: np.ndarray,
    propagation_risk: np.ndarray,
    memory_burden: np.ndarray,
    weights: SIIWeights,
    thresholds: SIIThresholds | None = None,
    allow_subnormal: bool = False,
) -> list[dict]:
    """
    Runs one full SII case and returns per-timestep certificate records for admissible points.
    """
    if thresholds is None:
        thresholds = SIIThresholds()

    result = compute_sii(
        strain=strain,
        rupture_tendency=rupture_tendency,
        topology_loss=topology_loss,
        propagation_risk=propagation_risk,
        memory_burden=memory_burden,
        weights=weights,
        thresholds=thresholds,
    )

    decimal_components = build_decimal_reference_components(
        strain=strain,
        rupture_tendency=rupture_tendency,
        topology_loss=topology_loss,
        propagation_risk=propagation_risk,
        memory_burden=memory_burden,
    )

    bound = certified_bound(weights)
    rows: list[dict] = []

    for idx in range(len(strain)):
        float_components = build_float_runtime_components(result, idx)

        if not allow_subnormal and not all_components_within_normal_regime(float_components):
            continue

        float_score = pointwise_float_kernel(weights, float_components)
        decimal_score = pointwise_decimal_kernel(weights, decimal_components[idx])

        abs_error = abs(float_score - float(decimal_score))
        within_bound = abs_error <= bound

        rows.append(
            {
                "case": case_name,
                "index": idx,
                "float_score": float_score,
                "decimal_score": float(decimal_score),
                "abs_error": abs_error,
                "proved_bound": bound,
                "within_bound": within_bound,
                "margin_ratio": abs_error / bound if bound > 0.0 else 0.0,
                "components": float_components,
            }
        )

    if not rows:
        raise AssertionError(
            f"{case_name}: no admissible timesteps remained after the normal-regime filter"
        )

    return rows


def monotone_strain(values: list[float]) -> np.ndarray:
    """
    Helper for demo cases.
    """
    arr = np.array(values, dtype=float)
    if np.any(arr < 0.0) or np.any(arr > 1.0):
        raise ValueError("strain values must lie in [0,1]")
    if np.any(np.diff(arr) < 0.0):
        raise ValueError("strain values must be nondecreasing for this helper")
    return arr


def deterministic_cases() -> list[dict]:
    weights = SIIWeights(
        strain=1.00,
        strain_velocity=0.75,
        rupture_tendency=1.25,
        topology_loss=1.25,
        propagation_risk=1.00,
        memory_burden=1.10,
        persistence_tendency=0.80,
    )

    return [
        {
            "case_name": "clean_nominal_ramp",
            "weights": weights,
            "strain": monotone_strain([0.20, 0.24, 0.29, 0.35, 0.42]),
            "rupture_tendency": np.array([0.10, 0.12, 0.14, 0.18, 0.20], dtype=float),
            "topology_loss": np.array([0.08, 0.10, 0.12, 0.14, 0.15], dtype=float),
            "propagation_risk": np.array([0.05, 0.08, 0.10, 0.12, 0.14], dtype=float),
            "memory_burden": np.array([0.18, 0.20, 0.22, 0.26, 0.30], dtype=float),
        },
        {
            "case_name": "boundary_max_case",
            "weights": weights,
            "strain": monotone_strain([0.85, 0.90, 0.94, 0.97, 0.99]),
            "rupture_tendency": np.array([0.90, 0.94, 0.96, 0.98, 0.99], dtype=float),
            "topology_loss": np.array([0.88, 0.91, 0.95, 0.97, 0.99], dtype=float),
            "propagation_risk": np.array([0.84, 0.89, 0.93, 0.96, 0.98], dtype=float),
            "memory_burden": np.array([0.86, 0.90, 0.94, 0.97, 0.99], dtype=float),
        },
        {
            "case_name": "mixed_scale_case",
            "weights": SIIWeights(
                strain=1.25,
                strain_velocity=0.40,
                rupture_tendency=1.10,
                topology_loss=0.95,
                propagation_risk=0.70,
                memory_burden=1.25,
                persistence_tendency=0.35,
            ),
            "strain": monotone_strain([0.05, 0.08, 0.16, 0.20, 0.32]),
            "rupture_tendency": np.array([0.01, 0.10, 0.12, 0.50, 0.85], dtype=float),
            "topology_loss": np.array([0.03, 0.04, 0.10, 0.18, 0.30], dtype=float),
            "propagation_risk": np.array([0.02, 0.03, 0.08, 0.20, 0.40], dtype=float),
            "memory_burden": np.array([0.10, 0.18, 0.22, 0.55, 0.90], dtype=float),
        },
    ]
