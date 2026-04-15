# Real TEP Data Ingestion — First Pass
**Date:** 2026-04-08
**Status:** Honest null result on IDV2. Pipeline validated. Limitation identified.

---

## What was run

Three runs against real Braatz TEP benchmark data (Rieth 2017, YKatser/CPDE mirror):

| Run ID | File | Rows | Fault | Onset |
|---|---|---|---|---|
| real_idv0_test | d00_te.dat | 960 | IDV0 nominal | none |
| real_idv2_train | d02.dat | 480 | IDV2 training | none |
| real_idv2_test | d02_te.dat | 960 | IDV2 inert buildup | t=160 |

Pipeline: same adapter, same homology engine, same auto-calibrated epsilon as synthetic batch.
No changes to any code for real data ingestion.

---

## Results

| Run | ε (auto) | β₁ baseline | β₁ post | Ratio | First shift | Lead | Final SJ |
|---|---|---|---|---|---|---|---|
| real_idv0_test | 2.136 | 114 | — | — | t=139 (pre-fault noise) | — | **SJ_SAFE** |
| real_idv2_train | 1.710 | 151 | — | — | t=59 (noise) | — | **SJ_SAFE** |
| real_idv2_test | 1.582 | 111 | 109 | **0.982** | t=109 (pre-onset) | — | **SJ_SHIFT** |

---

## Honest reading

### IDV0 nominal — correct

β₁ is stationary across all 185 windows (median 114, std 38.3, min 26, max 217).
Run-level `SJ_SAFE` is correct. Per-window `SJ_SHIFT` appears in 43/185 windows
from natural oscillation — these are noise fluctuations, not structural events.
The run-level classifier correctly absorbs them.

### IDV2 real — null topological result

This is the honest finding.

The real IDV2 test file produces:
- β₁ pre-onset median: **111**
- β₁ post-onset median: **109**
- Ratio: **0.982** — effectively indistinguishable

The `SJ_SHIFT` run-level classification is technically triggered (post < baseline),
but the effect size is negligible. The first `SJ_SHIFT` window (`start=60, end=99`)
occurs **before** the fault onset at t=160 — it is a pre-fault noise fluctuation,
not a structural warning.

**The pipeline is not detecting the real IDV2 fault.**

---

## Why the synthetic result doesn't transfer to real data

This is expected, and the explanation matters.

### 1. Closed-loop control masks the drift

The real TEP operates under closed-loop control. IDV2 (step change in B inert
composition) is partially compensated by the recycle purge and compressor controls.
The synthetic data modelled open-loop drift (reactor pressure rising monotonically,
recycle flow falling monotonically). The real process controller pushes back against
exactly this drift, suppressing the directional signature the topology was detecting.

### 2. Real process variability dwarfs the fault effect

- IDV0 nominal std: 38.3
- IDV2 test std: 42.8

The natural β₁ variability in the real process is large enough that a subtle
inert-buildup effect is indistinguishable from normal oscillation at this window
size and epsilon. The synthetic faults were designed with drift rates that dominated
the noise; the real IDV2 fault at this stage of the process is much weaker relative
to background variation.

### 3. The 1-skeleton approximation at a single epsilon is too coarse

The graph-based β₁ at a single ε captures a cross-section of the point cloud's
connectivity. For a subtle, slow-manifold distortion like real IDV2, the topological
signature may only be visible across an epsilon filtration — i.e., in how the
persistence diagram shifts, not in a single-ε count.

---

## What this tells us

The current pipeline is operating honestly:

- It does not generate false rupture alarms on the nominal run
- It correctly identifies the fault in the synthetic case where the fault is strong
  relative to noise
- It produces a near-null result on real IDV2 because the real fault, under
  closed-loop control, does not produce a clear directional topological shift
  in this subspace at this resolution

This is not a failure of the pipeline. It is a calibration boundary condition.

---

## What is needed to detect real IDV2

Three improvements, in increasing implementation cost:

### 1. Epsilon filtration (next layer)

Replace single-ε topology with persistence across an epsilon sweep per window.
Track how β₁ birth/death shifts rather than its value at one ε.
Real IDV2 will likely show a change in the persistence lifetime of the recycle
loop feature even when its single-ε count is stable.

### 2. PELT-informed adaptive windows

The sliding-window approach averages over pre- and post-change data near the onset.
With only 25 pre-onset windows in the real IDV2 test file, the baseline is thin.
PELT change-point detection can identify where the distributional shift actually
begins and anchor the window boundary there, rather than relying on the known t=160
label.

### 3. Signal set extension

IDV2 causes inert buildup primarily visible in the B component composition.
The current 7-signal loop subspace uses pressure, temperature, level, flow,
and power — none of which are directly the composition measurements (xmeas_23–38).
Adding composition signals to the loop subspace, or defining a secondary
`composition_stability_group`, may be necessary for real IDV2 detection.

---

## Pipeline validation confirmed

Despite the null detection result, the ingestion path is fully validated:

- All 52 real TEP columns resolved correctly via `xmeas_` / `xmv_` alias mapping
- 960-row files processed without error
- Auto-calibrated epsilon working per-run (1.58 for IDV2 test vs 2.14 for IDV0)
- Batch manifest, per-run output folders, aggregate CSV/JSON all written correctly

The adapter requires no changes to accept real data. The null result is a
measurement of what the current analytical layer can and cannot resolve.

---

---

## Bridge v2 experiment — composition signals added (2026-04-08)

Added `xmeas_28` (feed F byproduct) and `xmeas_34` (purge G product) to the
loop subspace. These were the strongest IDV2 responders: -34% and -33% mean shift
post-onset. The loop signal list is now read from `loops[].roles_used` in the
bridge rather than a hardcoded constant in the homology engine.

**Result: marginal improvement on IDV2, false alarm on IDV0.**

| Run | v1 ratio | v2 ratio | v1 final SJ | v2 final SJ |
|---|---|---|---|---|
| real_idv0_test | (no onset) | 0.854 | SJ_SAFE | **SJ_SHIFT** ← false alarm |
| real_idv2_test | 0.982 | 0.960 | SJ_SHIFT | SJ_SHIFT |

**Why:** Real TEP nominal operation has slow natural drift in F and G composition
even without a fault. Adding these signals imports that drift into the baseline,
reducing the IDV0 post-onset β₁ ratio below the shift threshold. The composition
signals are not stationary enough to use as raw loop signals in a single-ε
proximity graph without detrending or change-point conditioning.

**Bridge reverted to v1 signal set for loop analysis.**
The `feed_composition` and `purge` units remain in the bridge for future use
(e.g., as a separate `composition_stability_group` loop, or with PELT-detrended
inputs), but `roles_used` in `reactor_recycle_loop` is restored to the original
7 pressure/temperature/level/flow/power signals.

---

## Epsilon filtration experiment (2026-04-08)

Built `persistence_engine.py` — sweeps ε across [p5, p95] of pre-onset pairwise
distances in 20 steps per window, computes β₁(ε) curve, extracts:
- `persistence_area`: area under β₁(ε) curve (trapz)
- `peak_beta1`, `peak_eps`: maximum β₁ and the ε at which it occurs
- `half_life_eps`: smallest ε where β₁ reaches ≥ 50% of peak

**Result: null. The filtration does not resolve the real IDV2 signature.**

| Run | Baseline area | Post-onset area | Ratio | Run SJ |
|---|---|---|---|---|
| real_idv0_test | 1764 | 1732 | 0.982 | SJ_SHIFT (marginal) |
| real_idv2_test | 1397 | 1419 | 1.016 | SJ_SAFE |

The β₁(ε) curve shape was inspected directly. Only at ε=0.878 (the sparsest
connectivity regime) is there a -13% post-onset drop. All other ε levels are
within noise (±2%). The `half_life_eps` shifts slightly in the wrong direction.

**Why the filtration doesn't help:**

The root cause is not resolution — it is SNR. The natural variability of β₁
in the real closed-loop process (std ~130–190 area units per window) exceeds
the fault effect size (~20 units shift). Integrating over more epsilon values
does not change this; it just computes the same near-zero signal at every scale.

**What this rules out:**

The failure mode is not:
- fixed epsilon (auto-calibrated, doesn't help)
- single-scale measurement (filtration, doesn't help)
- wrong signal units (both addressed, doesn't help)

**The correct diagnosis:**

Real IDV2 is a step change in the *feed composition* — it is a boundary condition
fault, not a state variable fault. The controller compensates it at the state
variable level (pressure, temperature, level, flow remain controlled). The
topological signature of IDV2 lives in the *composition space*, but composition
signals are non-stationary in nominal operation.

The path forward requires one of:
1. **PELT on the composition signals** — detect the step in xmeas_28 / xmeas_34
   independently, use that change-point to anchor the analysis window
2. **A separate composition loop** with its own nominal baseline from a composition-
   stable reference run — not the same 40-row pre-onset window from the test file
3. **A different fault class** — IDV2 is the hardest TEP fault for a state-space
   topology method under closed-loop control. IDV1 (feed ratio step), IDV5 (condenser
   valve), or IDV6 (A feed loss) may produce cleaner state-space signatures.

## Next steps

**Confirmed non-viable for real IDV2 (state-space topology alone):**
- Single-ε β₁ tracking: ratio 0.982 (null)
- Composition signals in loop subspace: false alarm on nominal (non-stationary)
- Epsilon filtration / persistence area: ratio 1.016 (null)

**Next productive moves — in order of expected yield:**

1. **Fetch real IDV1 and IDV6** — state-variable faults rather than composition
   boundary faults. IDV1 (A/C step) and IDV6 (A-feed loss) both produce
   direct pressure/flow perturbations that the closed-loop controller cannot
   fully suppress. These are better candidates for the current 7-signal subspace.

2. **PELT on composition signals** — detect the composition step independently,
   use it to anchor a separate composition-loop analysis with its own baseline.

3. **Modes 2–6 baseline characterisation** — extend the batch manifest once a
   working real fault detection result exists on Mode 1.
