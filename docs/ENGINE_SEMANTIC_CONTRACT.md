# Engine Semantic Contract

**Structura Sentinel v0.5**
**Document status: authoritative — any engine behaviour that contradicts this contract is a bug, not a feature.**

---

## 1. Local concrescence: `C(R, t, μ)`

### Definition

The local concrescence of region `R` at time `t` in operating mode `μ` is:

```
C(R, t, μ) = T̃^wT · P̃^wP · H^wH · M^wM
```

where:

| Symbol | Meaning | Source |
|--------|---------|--------|
| `T̃` | Fractional-memory smoothed topological coherence | `topo_coherence.py` |
| `P̃` | Fractional-memory smoothed physical coherence | `physical_coherence.py` |
| `H` | Raw historical coherence | `historical_coherence.py` |
| `M` | Raw mode coherence | `compute_mode_coherence()` |
| `wT, wP, wH, wM` | Normalised channel weights | `calibration.json` |

### Invariants

- `C ∈ [0, 1]`
- If any channel score approaches 0, `C` approaches 0 regardless of other channels
- `C` is monotonically non-increasing if any single channel score decreases and all others are held fixed
- `C` does not change if inputs are held fixed across windows (no implicit time decay in the operator itself)

### What C does NOT mean

- `C` is not a probability
- `C` is not a safety certification
- `C` does not capture the severity of consequences, only structural coherence

---

## 2. Strain: `S(R, t, μ)`

```
S(R, t, μ) = 1 - C(R, t, μ) + boost(R)
```

where `boost(R)` is the criticality adjustment from `calibration.json`:
- A+ regions: +0.10
- A regions: +0.05
- B, C regions: 0.0

### Invariants

- `S ∈ [0, 1]` (clamped)
- Higher `S` means more structural stress

---

## 3. Fractional memory: `T̃`, `P̃`

The fractional-memory smoothed score for channel `X` is:

```
X̃(t) = Σ_i K(n-i) · X_i / Σ_i K(n-i)
```

where `K(Δt) = (Δt + ε)^(-γ)`, `γ = 0.7` (default), `ε = 1e-6`.

Positions are indexed `i = 0` (oldest) to `i = n-1` (most recent).
`Δt` for position `i` is `n - i` (most recent = Δt = 1).

### Invariants

- Output is in `[min(series), max(series)]` for any non-empty series
- More recent values receive strictly higher weight than older values (for γ > 0)
- Empty series → returns `default` parameter (typically 1.0)
- Singleton series → returns that single value
- `γ = 0` would make all weights equal (uniform average); `γ → ∞` would collapse to most recent value only

### What fractional memory does NOT do

- It does not introduce information from windows not in `history_store`
- It does not normalise the scale of values — output remains in the input domain
- `H` and `M` are NOT smoothed; only `T` and `P` receive fractional smoothing

---

## 4. Rupture tendency: `σ(R, t)`

```
σ(R, t) = sigmoid(6 · (a·S + b·max(ΔS, 0) + c·crit_boost - 0.5))
```

where:
- `a = 0.6` (strain magnitude)
- `b = 0.3` (positive strain velocity only — falling strain does not increase rupture)
- `c = 0.1` (criticality bias)
- `ΔS = S(t) - S(t-1)` (0.0 if no prior window)

### Invariants

- `σ ∈ (0, 1)` (strictly, due to sigmoid)
- `σ` is not monotone in raw time — it responds to velocity and criticality
- Falling strain (ΔS < 0) does not reduce rupture tendency from velocity term

---

## 5. Global concrescence: `G(t, μ)`

### Network concrescence

```
G_net(t) = Σ_R crit(R) · C(R,t) / Σ_R crit(R)
```

The criticality-weighted mean of all region concrescences.

### Min-link concrescence

```
G_min(t) = min_R C(R, t)
```

The weakest region score.

### Topological invariant

```
G_path(t) = Π_{R ∈ critical_path} C(R, t)
```

where `critical_path` is the directed path through the region graph with highest total edge weight, starting from the highest-criticality region.

### Invariants

- All three are in `[0, 1]`
- `G_min ≤ G_net` always
- `G_path ≤ G_net` unless the critical path contains only one region
- If any region on the critical path has `C = 0`, then `G_path = 0`

### What global concrescence does NOT mean

- It does not summarise safety state — only structural coherence aggregate
- A high `G_net` does not guarantee absence of local criticality

---

## 6. Propagation risk: `PropRisk(R, t)`

```
PropRisk(R, t) = max_{(R_u, R) ∈ edges} { (1 - C(R_u, t)) · weight(R_u, R) }
```

The maximum upstream strain-weighted coupling arriving at `R` from a single upstream region.

### Invariants

- `PropRisk ∈ [0, 1]`
- Regions with no upstream edges always have `PropRisk = 0`
- High `PropRisk` does not by itself trigger escalation; it is diagnostic context
- `PropRisk` is a first-order signal — it does not model multi-hop diffusion

---

## 7. Coupled collapse pair

A pair of regions `(R1, R2)` is a **coupled collapse pair** if and only if:

1. `S(R1, t) > strain_threshold` (default: 0.35)
2. `S(R2, t) > strain_threshold`
3. `coupling_weight(R1, R2) > coupling_threshold` (default: 0.50)

Edge directionality is not required — either `R1→R2` or `R2→R1` qualifies.

### Invariants

- Pairs are reported without duplication: only `(A, B)` where `A < B` lexicographically
- The pair is a current-window observation, not a forecast
- The presence of a coupled pair does not automatically trigger `SJ_CoupledEscalationRisk` in the current classifier; it is surfaced via global diagnostics and must be escalated through `escalation.json` rules

---

## 8. Dominant failure channel

The channel with the lowest mean score across all regions in the current window:

```
dom = argmin_{ch ∈ {T, P, H, M}} mean_R(components_ch(R))
```

where `components_ch(R)` is the fractional-smoothed score for channel `ch` in region `R`.

### Invariants

- Always returns exactly one channel name
- Uses smoothed values (same values that enter the concrescence product)
- In the case of ties, implementation returns the first minimum in dict-iteration order — this is documented, not arbitrary

---

## 9. SJ_* label vocabulary

### Labels assigned by `classifier.py`

| Label | Condition | Source field |
|-------|-----------|--------------|
| `SJ_TopologicalIncoherence` | `topological_score < 0.70` | `region_state.topological_score` |
| `SJ_TopologicalIncoherence_Critical` | `topological_score < 0.50` | `region_state.topological_score` |
| `SJ_PhysicalIncoherence` | `physical_score < 0.70` | `region_state.physical_score` |
| `SJ_TemporalPhaseBreak` | `historical_score < 0.65` | `region_state.historical_score` |
| `SJ_ModeViolation` | `mode_score < 0.60` | `region_state.mode_score` |
| `SJ_AccumulatingStrain_Sustained` | `memory_weighted_strain > 0.45` | `region_state.memory_weighted_strain` |
| `SJ_ConcrescenceFailure` | `process_coherence < 0.65` | `region_state.process_coherence` |
| `SJ_AccumulatingStrain` | `strain > 0.35` (and `≤ 0.60`) | `region_state.strain` |
| `SJ_RuptureTendency` | `strain > 0.60` | `region_state.strain` |

### Precedence rule

All labels that satisfy their condition simultaneously are added. There is no suppression between labels except as encoded in `modes.json` (`permitted_judgements` / `forbidden_judgements`).

`SJ_RuptureTendency` and `SJ_AccumulatingStrain` are mutually exclusive by threshold: `SJ_RuptureTendency` fires when `strain > 0.60`, `SJ_AccumulatingStrain` when `0.35 < strain ≤ 0.60`.

### Labels used by structural analysis (Track A, NOT assigned by classifier.py)

The following labels are produced by `StructuralAnalyser` and appear in Track A output only. They are not generated by the Track B classifier.

- `SJ_Normal`
- `SJ_CycleLoss`
- `SJ_RedundancyLoss`
- `SJ_IsolationEmerging`
- `SJ_PathMismatch`
- `SJ_FullPartition`
- `SJ_PartialPartition`
- `SJ_ContainmentRisk`
- `SJ_CoupledEscalationRisk`
- `SJ_NonClosableState`

---

## 10. Explanation output: what it is and is not allowed to infer

### Allowed

- Report exact scores from the engine (rounded to 4 d.p.)
- Report which channel has the lowest smoothed score
- Report history length and gamma from diagnostics
- Report propagation risk from `GlobalConcrescenceResult`
- Report trend direction from `ΔS` computed from the actual history store
- Report escalation actions from `escalation.json` evaluation output

### Not allowed

- Infer a cause not in the engine computation
- Invent a "most likely root cause" not grounded in actual scores
- Predict future state (explanation describes current window only)
- Contradict the classifier: if `SJ_ConcrescenceFailure` is set, the explanation must acknowledge a coherence problem; it must not describe the region as healthy

### Determinism guarantee

For identical `(region_state, conc_result, global_result, history_store)`, `explain_region()` must return bit-identical structured output.

---

## 11. Operating modes and escalation rule resolution

### Mode resolution

The operating mode string is set once per window from `bundle.operating_mode.value`.
All four coherence layers use the same mode string within a single window.
Mode is not inferred — it is declared by the caller.

### Escalation rule resolution

Rules in `escalation.json` are evaluated in list order. First matching rule for a given label wins. Matching requires:

1. `rule.label == triggered_label`
2. `rule.mode` matches `actual_mode` per wildcard semantics:
   - `__any__`: always matches
   - `__other__`: matches if `actual_mode` is not explicitly named by any non-wildcard rule for this label
   - exact string: literal match only
3. `rule.criticality_class` matches per same wildcard semantics

### Contract violation

If an escalation rule returns an action not in the `actions` dict in `escalation.json`, that is a data integrity error, not an engine error.

---

## 12. History store format

Post v0.5, the canonical history store format is:

```python
{
    region_id: {
        "topological": [float, ...],
        "physical":    [float, ...],
        "historical":  [float, ...],
        "mode":        [float, ...],
        "concrescence":[float, ...],
        "strain":      [float, ...],
    }
}
```

Maximum length per key: 200 (configurable in `calibration.json`).

The old flat format `{region_id: [strain_values]}` is no longer used by the concrescence operator. It remains in `update_memory_weighted_strain()` for backward compatibility only.

---

*Last updated: 2026-04-06 | Engine version: structura-sentinel-scotford-0.5.0*
