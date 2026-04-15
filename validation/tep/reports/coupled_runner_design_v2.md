# Coupled Runner — Design Specification v2 (revised)

**Author:** Duston Moore
**Date:** 2026-04-08
**Revised:** 2026-04-08 — v4 predicate corrections and `mechanism_source` field added
**Status:** Frozen baseline — do not modify formulas without updating this document

---

## Purpose

This document freezes the semantic definitions of the v2 coupled runner
(`validation/tep/runners/coupled_runner.py`) before further implementation
work proceeds.

The rule: if code and document diverge, the document is wrong and must be
corrected before the code changes.

---

## Architecture summary

Six stages, each with a distinct semantic role.

```
signals
  │
  ├─► Stage 1: full-series homology ──► global_topology_stress  (prior)
  │
  ├─► Stage 2: CP detection ──► all candidates with raw scores
  │
  ├─── Stage 3: topology-modulated filtering ──► accepted candidates
  │             (effective_threshold = base_threshold × multiplier)
  │
  ├─► Stage 4: local structural confirmation ──► pre/post β₁ comparison
  │             per accepted CP
  │
  ├─► Stage 5: mechanism classification ──► one of five labels
  │
  └─► Stage 6: fused output ──► final { sj, mechanism }
```

Stages 1 and 4 are **structurally separate**: Stage 1 is a run-level prior;
Stage 4 is a boundary-sensitive local test.  These must not be merged into a
single topology score.

---

## Stage 1 — Global topology stress

### Formula

```
β₁_deviation  = clip( |post_β₁ − baseline_β₁| / max(baseline_β₁, 1), 0, 1 )

degeneracy_penalty = 1.0  if post_β₁ ≥ 0.90 × β₁_max
                   = 0.0  otherwise

persistence_penalty = clip( 1 − post_area / baseline_area, 0, 1 )
                     (0.0 if persistence data unavailable)

topology_stress = clip(
    0.60 × β₁_deviation
  + 0.30 × degeneracy_penalty
  + 0.10 × persistence_penalty,
  0, 1
)
```

where `β₁_max = (W × (W−1) / 2) − W + 1` for window size W
(= 741 for W = 40).

### Semantics

- **Bidirectional**: stress rises for both β₁ collapse (loop dissolves) and
  β₁ saturation (degenerate cluster).
- **Explicit degeneracy role**: the 0.30 weight ensures saturation collapse is
  not hidden in a β₁ ratio.
- **Persistence as supplement**: persistence data enriches the score but does
  not dominate it.

### Logged fields

```json
"global_topology": {
  "baseline_beta1": ...,
  "post_beta1": ...,
  "topology_stress": ...,
  "stress_components": {
    "beta1_deviation": ...,
    "degeneracy_penalty": ...,
    "persistence_penalty": ...
  }
}
```

### Known limitation

`degeneracy_penalty` uses high β₁ as a proxy for true near-zero variance
collapse.  High β₁ can arise for other reasons (graph geometry, window size).
A proper degeneracy criterion would use point-cloud dispersion directly —
e.g., covariance trace or median pairwise distance below a threshold.  That
is future work.

---

## Stage 2 — Change-point detection

### Energy formula

Two channels are computed at each interior position `t`:

```
mean_energy(t)  = || mean(arr[t−h : t], axis=0) − mean(arr[t : t+h], axis=0) ||²

var_energy(t)   = Σ_d  log( var_right_d / max(var_left_d, 1e−8) )²
```

where `h` is `cp_half_width` (default 30) and `d` indexes over signals.

Each channel is normalised to `[0, 1]` over the series before blending:

```
combined_energy(t) = 0.6 × norm(mean_energy)(t) + 0.4 × norm(var_energy)(t)
```

Local maxima are extracted with minimum separation `cp_min_sep` (default 50).

### Semantics

- `mean_energy` detects step-like and offset disturbances.
- `var_energy` detects oscillatory, collapse, and regime-volatility faults
  that preserve channel means.
- The blend is conservative: it does not discard mean-shift intuition but
  adds sensitivity to variance-type faults.

### Known limitation

Normalising per-series means CP scores are excellent for **within-run
candidate ranking** but not directly comparable **across runs**.  The score
is used only for within-run acceptance decisions; cross-run comparisons should
use mechanism labels or SJ levels, not raw scores.

### Base threshold

```
base_threshold = p80 of all non-zero interior combined_energy values
```

This is computed before threshold modulation and logged explicitly.

---

## Stage 3 — Topology-modulated threshold

### Formula

```
threshold_multiplier  = 1.0 − 0.4 × topology_stress
effective_threshold   = base_threshold × threshold_multiplier
```

Multiplier range: `[0.60, 1.00]`.

High structural stress lowers the acceptance bar (less signal-level evidence
needed to accept a CP).  Stable topology raises it.

### Logged fields

```json
"change_point_detection": {
  "base_threshold": ...,
  "effective_threshold": ...,
  "threshold_multiplier": ...,
  "topology_stress_used": ...,
  "candidates": [
    { "cp": ..., "raw_score": ..., "accepted": ... }
  ]
}
```

Every candidate is logged with its raw score and acceptance decision, so the
effect of threshold modulation is always inspectable.

---

## Stage 4 — Local structural confirmation

For each accepted CP, build:

```
pre-window:  arr[ cp − half_width : cp ]
post-window: arr[ cp : cp + half_width ]
```

Run sliding-window homology on each (or a single-point-cloud fallback if the
segment is shorter than `window_size`) and compute:

- `pre_beta1_median`
- `post_beta1_median`
- `beta1_ratio = post / pre`  (None if pre ≤ 0)
- `pre_variance`, `post_variance`
- `saturation_flag`: `post_β₁ ≥ 0.95 × β₁_max`
- `degeneracy_flag`: `post_variance < 1e−4`

### Comparison mode

Every local check carries a `comparison_mode` field:

| Value | Meaning |
|---|---|
| `pre_post` | Both pre and post segments had full sliding-window homology runs |
| `local_single_window_fallback` | At least one segment was shorter than `window_size`; a single point-cloud was used |

**Fallback policy (current):** fallback checks are not excluded from mechanism
classification or final fusion.  They are logged as fallbacks.  Whether a
fallback case should be allowed to emit `SJ_RUPTURE` or should be treated as
provisional is an open question deferred to the next design revision.

---

## Stage 5 — Mechanism classification

### Priority order

```
1. DEGENERATE_SATURATION   if saturation_flag OR degeneracy_flag

2. PERSISTENT_WEAKENING    if β₁_ratio < 0.40 AND topology_stress > 0.20
                            OR β₁_ratio < 0.75 AND topology_stress > 0.35
   Note: severe collapse (ratio < 0.40) requires LESS global corroboration
   than moderate collapse (ratio 0.40–0.75).  This is intentional — a severe
   local collapse needs less external confirmation to be structural.

3. TRANSIENT_BREAK         if β₁_ratio < 0.40 AND 0.05 < topology_stress ≤ 0.20
                            OR β₁_ratio < 0.75 AND 0.05 < topology_stress ≤ 0.35
   Requires topology_stress > 0.05 (minimum stress floor).
   Below that floor, local β₁ drops reflect nominal process variance, not
   structural events, and return NOMINAL instead.

4. CONTROLLED_INVARIANCE   if ALL of:
                              raw_score ≥ effective_threshold
                              topology_stress < 0.15
                              0.85 ≤ β₁_ratio ≤ 1.15  (both bounds required)
                              NOT saturation_flag
                              NOT degeneracy_flag
   Upper bound β₁_ratio ≤ 1.15 is required: a substantial β₁ increase is
   also a structural change and must not be labelled invariance.

5. NOMINAL                 otherwise
```

### Mechanism → SJ mapping

| Mechanism | SJ |
|---|---|
| `TRANSIENT_BREAK` | `SJ_SHIFT` |
| `DEGENERATE_SATURATION` | `SJ_RUPTURE` |
| `PERSISTENT_WEAKENING` | `SJ_RUPTURE` |
| `CONTROLLED_INVARIANCE` | `SJ_SHIFT` |
| `NOMINAL` | `SJ_SAFE` |

### Mechanism definitions

**TRANSIENT_BREAK**
β₁ collapses post-CP but global stress is low, suggesting recovery.
Characteristic of IDV1-type transient disturbances where the controller
restores loop coherence.

**DEGENERATE_SATURATION**
β₁ reaches near-maximum (saturation) or post-window variance is near zero.
Two structurally distinct events: (a) point-cloud collapses to a dense
cluster, all pairwise distances < ε; (b) signal variance collapses to near
zero.  Both corrupt the loop topology inference even if β₁ stays large.
Characteristic of IDV6-type disturbances.

**PERSISTENT_WEAKENING**
Clear β₁ decline combined with high global stress.  Suggests sustained
structural deformation rather than a recoverable transient.
Characteristic of synthetic IDV2-type drift.

**CONTROLLED_INVARIANCE**
A real signal-level event was detected (score above threshold) but the
monitored loop structure remained convincingly intact.  This label is
strict: all five conditions must hold.  It means the fault exists but does
not express in the current loop subspace — most likely because control is
compensating or because the fault lives in a different topological subspace.
Characteristic of real IDV2-type closed-loop disturbances.

**NOMINAL**
No significant change point, or CP energy below effective threshold.

---

## Stage 6 — Fused judgement

```
fused_sj = full_series_sj

if topology_stress > 0.20:
    escalate fused_sj to at least SJ_SHIFT

for each local check:
    if mechanism_sj(check) > fused_sj:
        fused_sj = mechanism_sj(check)

primary_mechanism = mechanism of highest-severity local check (or NOMINAL)
    tie-broken by frequency (modal) when two mechanisms share the same SJ severity

if primary_mechanism == NOMINAL
        AND fused_sj != SJ_SAFE
        AND topology_stress < 0.15:
    primary_mechanism = CONTROLLED_INVARIANCE
    mechanism_source  = "global_fallback"
```

### mechanism_source field

`CONTROLLED_INVARIANCE` has two distinct entry paths; they are logged separately.

| `mechanism_source` | Meaning |
|---|---|
| `local_predicate` | A specific accepted CP satisfied the local CI predicate (Path A) |
| `global_fallback` | No local mechanism found; CI assigned at fusion level because run-level disturbance exists but stress is low (Path B) |
| `global_stress` | SJ escalated by topology_stress > 0.20 but no local CP mechanism assigned |
| `none` | NOMINAL; no mechanism |

**Path A and Path B are not equivalent.**
Path A: a specific CP boundary was examined and found structurally near-invariant.
Path B: the run-level topology is globally resilient, but no specific CP-level evidence was found.
Both are valid CONTROLLED_INVARIANCE cases; the distinction matters for interpretation.

Final output:

```json
"final": {
  "sj": "SJ_RUPTURE | SJ_SHIFT | SJ_SAFE",
  "mechanism": "... one of five labels ...",
  "mechanism_source": "local_predicate | global_fallback | global_stress | none"
}
```

**The trace is the evidence.  The final block is only the summary.**
Reports built on this runner should surface the full trace, not just
`final.sj`.

---

## Open questions for next revision

1. **Fallback policy**: the minimum stress floor (_MIN_STRESS = 0.05) prevents
   fallback-mode checks from firing non-NOMINAL mechanisms when stress is near
   zero.  Whether fallback-mode checks with stress above the floor should be
   allowed to emit `SJ_RUPTURE` or should be marked provisional is still open.
   Current policy: fallback checks are classified normally but `comparison_mode`
   is logged.

2. **Degeneracy criterion**: replace or supplement β₁_max proxy with an
   explicit point-cloud dispersion test (covariance trace or median pairwise
   distance below threshold).  The current degeneracy_flag (post_variance < 1e-4)
   is computed on z-scored data, which may obscure true variance collapse.

3. **Stress weights**: `0.60 / 0.30 / 0.10` are heuristic.  Validate against
   more cases before adjusting.

4. **Cross-run comparability of CP scores**: per-series normalisation to [0,1]
   makes scores excellent for within-run ranking but not directly comparable
   across runs.  If cross-run score comparison is needed, define a separate
   normalisation scheme.

5. **`mechanism_source: global_stress`**: this source is defined but currently
   unreachable — global stress escalation sets `stress_escalated = True`, but
   if `primary_mechanism != NOMINAL`, the `local_predicate` path is taken.
   Revisit if a case arises where stress escalates SJ but no local mechanism
   fires and no global-fallback CI conditions are met.

---

## Structured evaluation results (v4, 2026-04-08)

Five-case evaluation completed against frozen v4 semantics.
All 5/5 correct on both SJ and mechanism.

| Case | stress | CPs | modes | full_SJ | obs_SJ | obs_mech | source | SJ | mech |
|---|---|---|---|---|---|---|---|---|---|
| IDV0 nominal (real) | 0.0000 | 6 | 6pp/0fb | SJ_SAFE | SJ_SAFE | NOMINAL | none | ✓ | ✓ |
| Synthetic IDV2 drift | 0.3366 | 1 | 1pp/0fb | SJ_SHIFT | SJ_RUPTURE | PERSISTENT_WEAKENING | local_predicate | ✓ | ✓ |
| Real IDV1 transient | 0.1311 | 3 | 3pp/0fb | SJ_SHIFT | SJ_SHIFT | TRANSIENT_BREAK | local_predicate | ✓ | ✓ |
| Real IDV6 collapse | 0.9000 | 10 | 10pp/0fb | SJ_RUPTURE | SJ_RUPTURE | DEGENERATE_SATURATION | local_predicate | ✓ | ✓ |
| Real IDV2 closed-loop | 0.0108 | 4 | 4pp/0fb | SJ_SHIFT | SJ_SHIFT | CONTROLLED_INVARIANCE | local_predicate | ✓ | ✓ |

**Columns:** stress = global topology stress; CPs = accepted change points;
modes = pre_post / fallback counts; full_SJ = single-pass run-level SJ;
source = mechanism_source.

**Notable:** IDV2 receives `CONTROLLED_INVARIANCE` via `local_predicate` (Path A),
not `global_fallback` (Path B).  CP@335 has β₁_ratio = 1.01 — near-unity with
proper full pre/post sliding window comparison.  This is a qualitatively better
result than the fallback path would give.

**Comparison mode:** all 24 local checks across the five cases used `pre_post`
(zero fallbacks).  The `cp_half_width=50 > window_size=40` guard is working
as intended.
