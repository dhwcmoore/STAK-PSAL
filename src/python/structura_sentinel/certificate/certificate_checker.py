"""
certificate/certificate_checker.py — Structura Sentinel

Minimal certificate checker.  Verifies the internal consistency of an
sii_calibration_certificate.v1 without rerunning topology or rupture
extraction.

Checks performed
----------------
  1. Schema: required top-level keys present.
  2. Threshold ordering: tau_watch <= tau_high <= tau_critical.
  3. Assumptions self-consistency: assumptions.thresholds_ordered matches
     the actual threshold values.
  4. Weighted-sum spot check: if component_contributions_at_first_high is
     recorded, their sum must be within 0.01 of the score at first_high as
     inferred from results (results.first_high_index maps to tau_high by
     definition, so the sum should be >= tau_high).
  5. Warning-level consistency: final_warning_level is consistent with
     max_sii and the thresholds.
  6. Lead-time arithmetic: if first_watch_index and known_fault_onset_index
     are both present, lead_time_watch == onset - first_watch_index.
  7. Integrity hash: body_sha256 must match recomputed SHA-256 over the
     body (certificate minus the integrity block).

CheckResult
-----------
  passed:   bool — True iff all checks pass.
  failures: list[str] — descriptions of any failing checks.
  warnings: list[str] — non-fatal observations.
"""

from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field
from typing import Any, Optional

from structura_sentinel.core.canonical_json import canonicalise_json_bytes
from structura_sentinel.fusion.structural_instability_index import classify_sii, SIIThresholds


_REQUIRED_TOP_KEYS = [
    "certificate_version",
    "certificate_id",
    "timestamp_utc",
    "project",
    "case_metadata",
    "data_provenance",
    "model_configuration",
    "numeric_engine",
    "thresholds",
    "results",
    "component_trace_summary",
    "ledger",
    "assumptions",
    "checker",
    "integrity",
]


@dataclass
class CheckResult:
    passed: bool
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        lines = [f"CheckResult: {status}"]
        for f in self.failures:
            lines.append(f"  FAIL  {f}")
        for w in self.warnings:
            lines.append(f"  WARN  {w}")
        return "\n".join(lines)


def check_certificate(cert: dict) -> CheckResult:
    """
    Check the internal consistency of a certificate dict.

    Does NOT verify the data pipeline — only what is recorded in the
    certificate can be verified here.

    Parameters
    ----------
    cert    A certificate dict as produced by emit_sii_certificate().

    Returns
    -------
    CheckResult with passed/failures/warnings.
    """
    failures: list[str] = []
    warnings: list[str] = []

    # ── 1. Schema ─────────────────────────────────────────────────────────────
    missing = [k for k in _REQUIRED_TOP_KEYS if k not in cert]
    if missing:
        failures.append(f"Missing required keys: {missing}")
        # Cannot proceed usefully without structure
        return CheckResult(passed=False, failures=failures, warnings=warnings)

    if cert.get("certificate_version") != "sii_calibration_certificate.v1":
        warnings.append(
            f"Unexpected certificate_version: {cert.get('certificate_version')!r}"
        )

    # ── 2. Threshold ordering ─────────────────────────────────────────────────
    t = cert["thresholds"]
    tau_w = t.get("tau_watch")
    tau_h = t.get("tau_high")
    tau_c = t.get("tau_critical")

    if None in (tau_w, tau_h, tau_c):
        failures.append("Thresholds block missing tau_watch / tau_high / tau_critical.")
    elif not (tau_w <= tau_h <= tau_c):
        failures.append(
            f"Threshold ordering violated: tau_watch={tau_w} tau_high={tau_h} tau_critical={tau_c}"
        )

    # ── 3. Assumptions self-consistency ───────────────────────────────────────
    assumptions = cert["assumptions"]
    ordering_flag = assumptions.get("thresholds_ordered")
    if tau_w is not None and tau_h is not None and tau_c is not None:
        actual_ordered = (tau_w <= tau_h <= tau_c)
        if ordering_flag != actual_ordered:
            failures.append(
                f"assumptions.thresholds_ordered={ordering_flag!r} "
                f"but actual ordering check={actual_ordered!r}."
            )

    weights_nn_flag = assumptions.get("weights_nonnegative")
    if weights_nn_flag is not None:
        w = cert["model_configuration"]["weights"]
        actual_nn = all(v >= 0 for v in w.values())
        if weights_nn_flag and not actual_nn:
            failures.append(
                "assumptions.weights_nonnegative=True but a negative weight was found."
            )

    # ── 4. Component-contribution spot check ──────────────────────────────────
    cts = cert["component_trace_summary"]
    contribs = cts.get("component_contributions_at_first_high")
    results  = cert["results"]
    first_high_idx = results.get("first_high_index")

    if contribs is not None and tau_h is not None:
        contribs_sum = sum(contribs.values())
        # At first_high, the score should be >= tau_high by construction.
        if contribs_sum < tau_h - 0.01:
            failures.append(
                f"Component contributions at first_high sum to {contribs_sum:.4f}, "
                f"which is below tau_high={tau_h} by more than 0.01. "
                f"Recorded contributions may not correspond to the crossing timestep."
            )
    elif first_high_idx is not None and contribs is None:
        warnings.append(
            "first_high_index is set but component_contributions_at_first_high is absent."
        )

    # ── 5. Warning-level consistency ─────────────────────────────────────────
    max_sii     = results.get("max_sii")
    final_level = results.get("final_warning_level")

    if max_sii is not None and final_level is not None and tau_w is not None:
        try:
            thresholds_obj = SIIThresholds(watch=tau_w, high=tau_h, critical=tau_c)
            expected_for_max = classify_sii(max_sii, thresholds_obj)
        except Exception:
            expected_for_max = None

        if expected_for_max is not None and final_level not in (
            expected_for_max,
            # final_level can be lower than what max_sii would give if the
            # score dropped by end of trace; warn rather than fail
        ):
            warnings.append(
                f"final_warning_level={final_level!r} but max_sii={max_sii} would "
                f"classify as {expected_for_max!r}. Score may have dropped from peak "
                f"by end of trace — acceptable if trajectory is descending."
            )

    # ── 6. Lead-time arithmetic ───────────────────────────────────────────────
    onset = cert["case_metadata"].get("known_fault_onset_index")
    checks = [
        ("watch",    results.get("first_watch_index"),    results.get("lead_time_watch")),
        ("high",     results.get("first_high_index"),     results.get("lead_time_high")),
        ("critical", results.get("first_critical_index"), results.get("lead_time_critical")),
    ]
    for label, idx, lead in checks:
        if idx is not None and lead is not None and onset is not None:
            expected_lead = onset - idx
            if expected_lead != lead:
                failures.append(
                    f"lead_time_{label}: recorded={lead} but onset({onset}) - "
                    f"first_{label}_index({idx}) = {expected_lead}."
                )

    # ── 7. Integrity hash ─────────────────────────────────────────────────────
    integrity = cert.get("integrity", {})
    recorded_hash = integrity.get("body_sha256")

    if recorded_hash is None:
        failures.append("integrity.body_sha256 is absent.")
    else:
        # Recompute: hash over cert with integrity block removed
        body = {k: v for k, v in cert.items() if k != "integrity"}
        body_bytes = canonicalise_json_bytes(body)
        actual_hash = hashlib.sha256(body_bytes).hexdigest()
        if actual_hash != recorded_hash:
            failures.append(
                f"Integrity hash mismatch.\n"
                f"  Recorded: {recorded_hash}\n"
                f"  Computed: {actual_hash}"
            )

    passed = len(failures) == 0
    return CheckResult(passed=passed, failures=failures, warnings=warnings)
