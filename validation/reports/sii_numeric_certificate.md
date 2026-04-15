# SII Numeric Certificate Evidence

This report provides empirical evidence validating the formally proven absolute error bound for the Structural Instability Index (SII) floating-point calculation.

Generated from automated validation script: `scripts/generate_sii_numeric_certificate_witness.py`

---

## Theorem Context

**Generic Bound (proved in Rocq/Flocq):**  
sii_float_error Tmax Smax := 7 * u * Tmax + 6 * u * Smax

**Instantiated Bound (used in this validation):**  
abs_error ≤ C * u * Wmax

where:
- Tmax = Wmax  
- Smax is bounded via the partial-sum proof  
- C is the derived constant obtained from the Flocq-instantiated evaluation chain  

**Unit Roundoff (u):**  
`1.1102230246251565e-16`

**Regime Note:**  
Inputs outside the normal floating-point regime (e.g. subnormals) are not covered by the standard relative error model and are excluded from this verification.

---

## Summary Statistics

- Total Points Checked: 8617  
- Deterministic Points Checked: 15  
- Randomised Points Checked: 8602  
- Violations Found: 0  
- Global Worst Margin Ratio: 0.130612  

---

## Worst-Case Information

The highest margin ratio observed across all tests was:

```json
{
  "case": "randomised_trial_5",
  "index": 1,
  "float_score": 3.2417540993712772,
  "decimal_score": 3.2417540993712763,
  "abs_error": 8.881784197001252e-16,
  "proved_bound": 6.800116025829087e-15,
  "within_bound": true,
  "margin_ratio": 0.1306122448979591,
  "components": {
    "strain": 0.16046693551187433,
    "strain_velocity": 0.05711532510789838,
    "rupture_tendency": 0.6689517671311769,
    "topology_loss": 0.6922665606709745,
    "propagation_risk": 0.5544974783088635,
    "memory_burden": 0.6529486434201598,
    "persistence_tendency": 0.08023346775593716
  }
}
```

---

## Interpretation

- The observed worst-case error is approximately **13.06% of the certified bound**.
- This indicates that the bound is:
  - conservative (not tight to equality),
  - but informative (not vacuous or excessively loose).

---

## Conclusion

PASS

The runtime SII evaluation remains within the formally derived error bound across all deterministic cases and randomised sweeps in the admissible (normal) floating-point regime.

No violations were observed.