"""
escalation_engine.py — Evaluates escalation rules against a region result.

Rules are loaded from escalation.json via the profile loader.  Each rule
maps (label, mode, criticality_class) → (risk, action, notify).

Mode and criticality_class wildcards:
  "__any__"   matches any value
  "__other__" matches any value NOT explicitly covered by a higher-priority rule

Rules are evaluated in list order; the first match for each label wins.

Public API
----------
evaluate_escalation(labels, mode, criticality_class, escalation_rules)
    -> List[Dict]  — one entry per matched label
"""

from typing import Any, Dict, List, Optional


_WILDCARD_ANY = "__any__"
_WILDCARD_OTHER = "__other__"


def _mode_matches(rule_mode: str, actual_mode: str, label: str, matched_modes: set) -> bool:
    if rule_mode == _WILDCARD_ANY:
        return True
    if rule_mode == _WILDCARD_OTHER:
        return actual_mode not in matched_modes
    return rule_mode == actual_mode


def _class_matches(rule_class: str, actual_class: str) -> bool:
    if rule_class == _WILDCARD_ANY:
        return True
    return rule_class == actual_class


def evaluate_escalation(
    labels: List[str],
    mode: str,
    criticality_class: str,
    escalation_rules: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Evaluate escalation rules for the given set of structural judgement labels.

    Parameters
    ----------
    labels : list of str
        Active SJ_* labels for the region.
    mode : str
        Current operating mode (e.g. "steady_state").
    criticality_class : str
        Criticality class of the region (e.g. "A+", "A", "B", "C").
    escalation_rules : list of dict
        Rules list from escalation.json.

    Returns
    -------
    List of matched rule dicts, each augmented with the triggering label.
    One entry per (label, first-matched-rule) pair.
    """
    results: List[Dict[str, Any]] = []

    for label in labels:
        # Find all rules that apply to this label, in order
        label_rules = [r for r in escalation_rules if r.get("label") == label]
        if not label_rules:
            continue

        # Track which modes have explicit rules for __other__ matching
        explicit_modes = {
            r["mode"] for r in label_rules
            if r["mode"] not in (_WILDCARD_ANY, _WILDCARD_OTHER)
        }

        for rule in label_rules:
            mode_ok = False
            rule_mode = rule.get("mode", _WILDCARD_ANY)
            if rule_mode == _WILDCARD_ANY:
                mode_ok = True
            elif rule_mode == _WILDCARD_OTHER:
                mode_ok = mode not in explicit_modes
            else:
                mode_ok = rule_mode == mode

            class_ok = _class_matches(
                rule.get("criticality_class", _WILDCARD_ANY),
                criticality_class,
            )

            if mode_ok and class_ok:
                result = dict(rule)
                result["triggered_label"] = label
                result["matched_mode"] = mode
                result["matched_criticality_class"] = criticality_class
                results.append(result)
                break  # first match wins for this label

    return results


def highest_risk(escalation_results: List[Dict[str, Any]]) -> Optional[str]:
    """
    Return the highest risk level string from a list of escalation results.
    Returns None if the list is empty.
    """
    _order = {"CRITICAL": 4, "HIGH": 3, "MODERATE": 2, "LOW": 1}
    best = None
    best_score = 0
    for r in escalation_results:
        risk = r.get("risk", "LOW")
        score = _order.get(risk, 0)
        if score > best_score:
            best_score = score
            best = risk
    return best
