"""
certificate/certificate_emitter.py — Structura Sentinel

Builds an SII calibration certificate (sii_calibration_certificate.v1) from
an SIIResult and associated run metadata.

The certificate is honest about what is known now and what is pending:
  - numeric_engine.comparison_status is "pending" until the Flocq SII kernel
    (SIIErrorBounds.v) exists.
  - ledger.sii_float_rounding_bound is None until that kernel provides epsilon.
  - ledger.total_declared_uncertainty is None until the above is resolved.

Usage
-----
    from structura_sentinel.fusion.structural_instability_index import (
        SIIResult, SIIWeights, SIIThresholds, compute_sii
    )
    from structura_sentinel.certificate import emit_sii_certificate
    import json

    result = compute_sii(...)
    cert = emit_sii_certificate(
        sii_result=result,
        run_id="real_idv1_test",
        fault_id="IDV1",
        case_label="A/C feed ratio step",
        nominal_or_fault="fault",
        known_fault_onset_index=160,
        window_size=40,
        window_stride=1,
    )
    print(json.dumps(cert, indent=2))
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np

from structura_sentinel.core.canonical_json import canonicalise_json_bytes
from structura_sentinel.fusion.structural_instability_index import (
    SIIResult,
    SIIWeights,
    SIIThresholds,
    classify_sii,
)


# ── helpers ───────────────────────────────────────────────────────────────────

def _sha256_path(path: Optional[str | Path]) -> Optional[str]:
    """SHA-256 of a file, or None if path is not provided or does not exist."""
    if path is None:
        return None
    p = Path(path)
    if not p.exists():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _round4(x: float) -> float:
    """Round to 4 decimal places for certificate readability."""
    return round(float(x), 4)


def _component_contributions_at(sii_result: SIIResult, idx: int) -> dict:
    """Weighted contributions of each component at a specific time index."""
    w = sii_result.weights
    return {
        "strain":               _round4(w.strain               * float(sii_result.strain[idx])),
        "strain_velocity":      _round4(w.strain_velocity      * float(sii_result.strain_velocity[idx])),
        "rupture_tendency":     _round4(w.rupture_tendency      * float(sii_result.rupture_tendency[idx])),
        "topology_loss":        _round4(w.topology_loss         * float(sii_result.topology_loss[idx])),
        "propagation_risk":     _round4(w.propagation_risk      * float(sii_result.propagation_risk[idx])),
        "memory_burden":        _round4(w.memory_burden         * float(sii_result.memory_burden[idx])),
        "persistence_tendency": _round4(w.persistence_tendency  * float(sii_result.persistence_tendency[idx])),
    }


def _peak_components(sii_result: SIIResult) -> dict:
    """Per-component peak values over the full trace."""
    return {
        "strain":               _round4(float(sii_result.strain.max())),
        "strain_velocity":      _round4(float(sii_result.strain_velocity.max())),
        "rupture_tendency":     _round4(float(sii_result.rupture_tendency.max())),
        "topology_loss":        _round4(float(sii_result.topology_loss.max())),
        "propagation_risk":     _round4(float(sii_result.propagation_risk.max())),
        "memory_burden":        _round4(float(sii_result.memory_burden.max())),
        "persistence_tendency": _round4(float(sii_result.persistence_tendency.max())),
    }


def _threshold_margin(score: float, tau: float) -> float:
    """Absolute distance from score to threshold."""
    return _round4(abs(score - tau))


# ── main emitter ──────────────────────────────────────────────────────────────

def emit_sii_certificate(
    sii_result: SIIResult,
    *,
    run_id: str,
    fault_id: str,
    case_label: str,
    nominal_or_fault: str,
    known_fault_onset_index: Optional[int],
    window_size: int,
    window_stride: int,
    source_file: Optional[str | Path] = None,
    channel_set: Optional[list[str]] = None,
    preprocessing_notes: Optional[list[str]] = None,
    sii_formula_version: str = "sii.v1",
    memory_profile: str = "TEP_MEMORY_PROFILE_V1",
    threshold_profile: str = "TEP_THRESHOLDS_V1",
    threshold_selection_method: str = "calibrated against nominal and benchmark fault cases",
    certificate_id: Optional[str] = None,
) -> dict:
    """
    Build a certificate dict for one SII run.

    Parameters
    ----------
    sii_result              SIIResult from compute_sii().
    run_id                  Stable identifier for this run (e.g. "real_idv1_test").
    fault_id                Fault label (e.g. "IDV1").
    case_label              Human-readable description.
    nominal_or_fault        "nominal" or "fault".
    known_fault_onset_index Timestep index of known fault onset, or None.
    window_size             Sliding window size used upstream.
    window_stride           Sliding window stride used upstream.
    source_file             Path to source CSV (for hashing), or None.
    channel_set             List of channel names used.
    preprocessing_notes     List of preprocessing step descriptions.
    sii_formula_version     Version tag for the SII formula.
    memory_profile          Memory profile identifier.
    threshold_profile       Threshold profile identifier.
    threshold_selection_method  How thresholds were chosen.
    certificate_id          Override the auto-generated UUID.

    Returns
    -------
    dict  — JSON-serialisable certificate.
            Seal and write with json.dumps(cert, indent=2).
    """
    w   = sii_result.weights
    t   = sii_result.thresholds
    N   = len(sii_result.score)

    # Lead times relative to onset
    def _lead(idx: Optional[int]) -> Optional[int]:
        if idx is None or known_fault_onset_index is None:
            return None
        return known_fault_onset_index - idx

    lead_watch    = _lead(sii_result.first_watch_index)
    lead_high     = _lead(sii_result.first_high_index)
    lead_critical = _lead(sii_result.first_critical_index)

    # Mean SII in the pre-onset window
    if known_fault_onset_index and known_fault_onset_index > 0:
        pre_onset_slice = sii_result.score[:known_fault_onset_index]
        mean_pre = _round4(float(pre_onset_slice.mean())) if len(pre_onset_slice) > 0 else None
    else:
        mean_pre = _round4(float(sii_result.score.mean()))

    # Final warning level
    final_level = sii_result.levels[-1] if N > 0 else "Nominal"

    # Component contributions at first_high (if it exists)
    contribs_at_high = (
        _component_contributions_at(sii_result, sii_result.first_high_index)
        if sii_result.first_high_index is not None
        else None
    )

    # Threshold margin at first_high
    if sii_result.first_high_index is not None:
        score_at_high = float(sii_result.score[sii_result.first_high_index])
        margin_at_high = _threshold_margin(score_at_high, t.high)
        stability_status = (
            "stable" if margin_at_high > 0.01 else "borderline"
        )
    else:
        margin_at_high = None
        stability_status = "unknown_pending_flocq"

    # Source file hash
    source_sha = _sha256_path(source_file)

    cert_id = certificate_id or f"{run_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

    # Build the body (everything except integrity hash)
    body: dict = {
        "certificate_version": "sii_calibration_certificate.v1",
        "certificate_id": cert_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "project": {
            "name": "Structura Sentinel",
            "module": "SII Calibration",
            "profile": threshold_profile,
        },
        "case_metadata": {
            "run_id": run_id,
            "dataset": "TEP",
            "case_id": fault_id,
            "case_label": case_label,
            "nominal_or_fault": nominal_or_fault,
            "known_fault_onset_index": known_fault_onset_index,
            "window_size": window_size,
            "window_stride": window_stride,
            "trace_length": N,
        },
        "data_provenance": {
            "source_file": str(source_file) if source_file else None,
            "source_sha256": source_sha,
            "preprocessing": preprocessing_notes or [
                "normalisation against nominal baseline",
                "windowed topology extraction",
                "rupture feature extraction",
            ],
            "channel_set": channel_set,
        },
        "model_configuration": {
            "sii_formula_version": sii_formula_version,
            "memory_profile": memory_profile,
            "weights": {
                "w_strain":               w.strain,
                "w_strain_velocity":      w.strain_velocity,
                "w_rupture_tendency":     w.rupture_tendency,
                "w_topology_loss":        w.topology_loss,
                "w_propagation_risk":     w.propagation_risk,
                "w_memory_burden":        w.memory_burden,
                "w_persistence_tendency": w.persistence_tendency,
            },
            "component_bounds_assumed": {
                "all_components": [0.0, 1.0],
            },
        },
        "numeric_engine": {
            "engine_name": "BasicFloatEngine",
            "engine_mode": "baseline",
            "engine_semantics_version": "numeric.v1",
            "comparison_engine": "FlocqEngine",
            "comparison_status": "pending",
            "declared_precision_guarantee": "IEEE 754 double precision. No formal error bound.",
            "classification_stability_band": None,
        },
        "thresholds": {
            "threshold_profile": threshold_profile,
            "tau_watch":    t.watch,
            "tau_high":     t.high,
            "tau_critical": t.critical,
            "ordering_verified": t.watch <= t.high <= t.critical,
            "selection_method": threshold_selection_method,
        },
        "results": {
            "max_sii":                _round4(sii_result.max_score),
            "mean_pre_onset_sii":     mean_pre,
            "first_watch_index":      sii_result.first_watch_index,
            "first_high_index":       sii_result.first_high_index,
            "first_critical_index":   sii_result.first_critical_index,
            "lead_time_watch":        lead_watch,
            "lead_time_high":         lead_high,
            "lead_time_critical":     lead_critical,
            "final_warning_level":    final_level,
        },
        "component_trace_summary": {
            "peak_components": _peak_components(sii_result),
            "component_contributions_at_first_high": contribs_at_high,
        },
        "ledger": {
            "windowing_uncertainty":            0.0,
            "normalisation_uncertainty":        0.0,
            "topology_numeric_uncertainty":     0.0,
            "rupture_numeric_uncertainty":      0.0,
            "sii_float_rounding_bound":         None,
            "threshold_margin_at_first_high":   margin_at_high,
            "threshold_stability_status_at_first_high": stability_status,
            "tail_or_residual_uncertainty":     0.0,
            "total_declared_uncertainty":       None,
        },
        "assumptions": {
            "component_normalisation_valid": True,
            "weights_nonnegative":           all(
                v >= 0 for v in [
                    w.strain, w.strain_velocity, w.rupture_tendency,
                    w.topology_loss, w.propagation_risk, w.memory_burden,
                    w.persistence_tendency,
                ]
            ),
            "thresholds_ordered":            t.watch <= t.high <= t.critical,
            "input_trace_integrity_assumed": True,
            "topology_module_trusted":       True,
            "rupture_module_trusted":        True,
        },
        "checker": {
            "checker_name": "structura_sii_checker",
            "checker_version": "0.1.0",
            "checker_replays": [
                "threshold ordering",
                "weighted sum from recorded component contributions",
                "warning level from thresholds",
                "integrity hash",
            ],
            "checker_does_not_recompute": [
                "topology extraction",
                "rupture detection",
                "memory-profile generation",
            ],
        },
    }

    # Integrity seal over body
    body_bytes = canonicalise_json_bytes(body)
    body_hash  = hashlib.sha256(body_bytes).hexdigest()

    body["integrity"] = {
        "canonicalisation":       "json_c14n_v1",
        "body_sha256":            body_hash,
        "source_data_sha256":     source_sha,
        "signature_optional":     None,
    }

    return body
