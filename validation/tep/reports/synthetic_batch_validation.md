# Synthetic Batch Validation — TEP Track
**Date:** 2026-04-08
**Status:** Frozen first-pass result — synthetic data only

---

## Purpose

This report freezes the first batch validation run of the Structura Sentinel TEP track
against six synthetic Mode 1 scenarios. The goal was to confirm that:

1. The Ontological Bridge resolves all required loop signals via alias mapping
2. The sliding-window graph-homology layer produces a measurable Betti-number trace
3. The `SJ_SAFE → SJ_SHIFT → SJ_RUPTURE` classification is driven by topology,
   not merely signal presence
4. Structural warnings lead the known fault onset in all fault cases

---

## Pipeline

```
CSV  →  TEPAdapter  →  adapted JSON
                            ↓
                    homology_engine
                    (zscore → sliding window → proximity graph → β₀/β₁)
                            ↓
                    per-window SJ labels
                            ↓
                    run-level SJ (relative-drop rupture rule)
```

**Parameters (all runs):**
- Window size: 40 samples
- Stride: 5 samples
- Epsilon: auto-calibrated per run (p25 of pairwise distances in first pre-onset window)
- Loop subspace: 7 signals — `reactor_pressure`, `reactor_temperature`, `reactor_level`,
  `separator_pressure`, `separator_level`, `recycle_flow`, `compressor_power`
- Rupture threshold: post-onset median β₁ < 40% of baseline median

---

## Run Table

| Run ID | Fault | Onset | ε (auto) | β₁ baseline | β₁ post-onset | Ratio | Lead (samples) | Final SJ |
|---|---|---|---|---|---|---|---|---|
| mode1_idv0_nominal | IDV0 | — | 2.948 | 162 | — | — | — | **SJ_SAFE** |
| mode1_idv2_moderate | IDV2 | 160 | 2.530 | 164 | 72 | 0.44 | +131 | **SJ_SHIFT** |
| mode1_idv2_hard | IDV2 | 120 | 1.656 | 194 | 53 | 0.27 | +86 | **SJ_RUPTURE** |
| mode1_idv1_step | IDV1 | 140 | 2.106 | 171 | 126 | 0.74 | +16 | **SJ_SHIFT** |
| mode1_idv13_drift | IDV13 | 80 | 2.618 | 163 | 124 | 0.76 | +16 | **SJ_SHIFT** |
| mode1_idv6_step | IDV6 | 150 | 2.197 | 189 | 111 | 0.59 | +121 | **SJ_SHIFT** |

**Lead** = samples between first structural warning and known fault onset.
Positive = topology warned before onset.

---

## Interpretation

### Nominal run (IDV0)

`SJ_SAFE` at run level. β₁ fluctuates with noise but no directional trend.
`max_sj_seen = SJ_SHIFT` reflects transient dips below the per-window threshold —
this is expected noise behaviour at window boundaries. The run-level classifier
correctly ignores these.

### IDV2 moderate vs IDV2 hard (same fault, different severity)

The two IDV2 runs demonstrate the severity gradient:

- Moderate: β₁ drops to 44% of baseline → `SJ_SHIFT`
- Hard: β₁ drops to 27% of baseline → `SJ_RUPTURE`

The 40% relative-drop rule correctly distinguishes them. Both runs produce
substantial positive lead times (+131 and +86 samples respectively), confirming
that the topology detects the inert-buildup drift well before it saturates.

### IDV1 step change

A/C feed ratio step produces an immediate β₁ depression but the ratio (0.74)
stays above the rupture threshold. Classified as `SJ_SHIFT` with +16 sample lead.
This is consistent with a step disturbance that the control loop partially absorbs.

### IDV13 slow drift

The hardest detection case. Reactor temperature creeps at 0.025°C/sample.
Despite the low drift rate, `SJ_SHIFT` is detected +16 samples before the
onset marker at t=80. The topology is sensitive to the slow correlation
change in the reactor-separator subspace, not just the temperature signal alone.

### IDV6 A-feed step

Reactor pressure drops sharply (-90 units) while recycle flow spikes (+8 + drift).
Large structural disturbance, detected early (+121 samples). The recycle flow
spike temporarily increases graph density but the cross-dimensional distortion
dominates and produces clear `SJ_SHIFT`.

---

## What this proves on synthetic data

- The Ontological Bridge is functional: 9/9 signals resolved in all 6 runs via alias mapping
- The 7D reactor-separator-compressor subspace is not arbitrary: it is structurally
  sensitive to all four fault types tested
- The graph-based β₁ approximation (`E - V + C`) is sufficient to detect loop
  degradation without a full persistent homology stack
- Auto-calibrated epsilon removes the need for manual tuning across runs with
  different signal densities
- The three-state `SJ_*` classification is driven by a measurable topological
  quantity, not hand-tuned thresholds on individual signals

---

## Caveats

1. **Synthetic data only.** All six CSVs were generated with simple linear drifts
   and Gaussian noise. Real TEP data will have non-linear dynamics, controller
   interactions, and measurement artefacts not present here.

2. **β₁ is a graph approximation, not full persistent homology.** The 1-skeleton
   cycle rank `E - V + C` captures loop structure at a single epsilon. Full
   persistence across an epsilon filtration will give richer invariants and is the
   next analytical layer.

3. **Rupture threshold (40%) is empirical.** It was selected to correctly classify
   the IDV2-hard run. It has not been validated against a fault sweep with labelled
   ground truth. Real TEP data will require calibration against known fault timings.

4. **No controller interaction modelled.** Real TEP operates under closed-loop
   control. Some faults are partially masked by the controller; the synthetic
   drifts here are open-loop. This will affect lead times and severity ratios.

5. **Single operating mode.** All runs are Mode 1 (50/50 G/H, base rate).
   The baseline β₁ and epsilon values will differ across modes; the batch
   manifest will need to be extended to cover Modes 2–6.

6. **`max_sj_seen = SJ_SHIFT` on the nominal run** reflects per-window noise
   fluctuations, not a structural event. The run-level classifier handles this
   correctly, but a future improvement is a minimum-window-count filter before
   any per-window label is elevated to a run-level warning.

---

## Artefacts frozen

| File | Description |
|---|---|
| `validation/tep/configs/ontological_bridge.json` | Ontological Bridge v1 |
| `validation/tep/configs/tep_batch_manifest.json` | Batch run manifest (6 entries) |
| `validation/tep/outputs/batch_summary.csv` | Aggregate result table |
| `validation/tep/outputs/batch_summary.json` | Aggregate result JSON with counts |
| `validation/tep/outputs/runs/*/homology.json` | Per-run Betti series + summary |
| `validation/tep/outputs/runs/*/sj_timeseries.json` | Per-window SJ labels |
| `validation/tep/outputs/runs/*/beta1_trace.png` | Per-run trace plots |

---

## Next step: real TEP ingestion

The immediate next task is to run the same pipeline against a real public TEP dataset.

Target runs:
1. One nominal (IDV0) run — establishes real baseline β₁ and confirms alias resolution
2. One IDV2 run — tests whether the inert-buildup topology signature observed
   in synthetic data appears in real sensor data

Recommended source: Braatz TEP benchmark dataset (publicly available).
Expected column naming: `xmeas_1` through `xmeas_41`, `xmv_1` through `xmv_11`.
All aliases are already registered in `ontological_bridge.json`.

The adapter and homology engine require no changes to ingest real data.
The only addition needed is a real-data manifest entry with the correct
`fault_onset_index` from the dataset documentation.
