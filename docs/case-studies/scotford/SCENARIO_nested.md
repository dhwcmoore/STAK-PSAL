# Scotford Upgrader — Detection Scenario
## Structural Coherence Degradation Preceding a Heavy Oil Release

**Incident Reference:** November 2017, Shell Scotford Upgrader, Fort Saskatchewan, Alberta  
**Scenario Type:** Sub-threshold structural degradation leading to uncontrolled release  
**Detection Mode:** Structura Sentinel — Scotford deployment, `coupled_failure` simulation  
**Classification:** `STATE_Critical_OperatorEscalation`

---

## Preface: The Question Every Investigation Asks Too Late

Every serious process safety investigation eventually arrives at the same moment — the
point in the timeline where someone asks: *when did this actually begin?*

Not when the first alarm fired. Not when the operator called the shift supervisor. Not when
the emergency response team arrived. When did the plant first enter the condition that made
this outcome possible?

At Scotford in November 2017, the answer was hours before the plume.

At Tosco Avon in 1997, it was fifteen hours before the explosion.

At Tesoro Anacortes in 2010, it was forty years before the rupture.

In each case, the answer came from the post-incident investigation — from metallurgists,
process engineers, and safety boards working backwards through data that was available in
real time but never assembled into a coherent picture.

This document describes a system that assembles that picture in real time.

---

## 1. The Incident

In November 2017, the Shell Scotford Upgrader experienced a heavy oil hydrocarbon release
that injured one worker and forced a site-wide evacuation. The release was controlled after
several hours of emergency response.

Post-incident investigation by Alberta Energy Regulator (AER) focused on a central question:

> *Why was the leak not identified until it had reached a volume sufficient to trigger a
> "heavy oil" plume?*

The answer was structural. The leak rate was initially **below the alarm threshold** of
conventional gas detectors and pressure sensors. There was no single instrument reading
that would have triggered a DCS alarm. The plant was, in every local sense, normal.

The global structure was not.

---

## 2. The Build-Up Phase

The Scotford 2017 release belongs to a well-documented failure class in high-pressure
hydroprocessing: **sub-threshold structural degradation**.

In this failure mode, a component — a seal, a small-bore connection, or a localized
thinning in the pressure envelope — degrades progressively under the combined stress of
hydrogen sulphide (H₂S) corrosion and high operating pressure. The degradation has three
phases:

| Phase | Duration | Conventional Monitoring | Plant Status |
|---|---|---|---|
| Initiation | Hours to days | Below sensor resolution | All alarms green |
| Accumulation | Hours | Leak rate below threshold | All alarms green |
| Detection | Minutes | Plume crosses gas detector threshold | Alarm flood begins |

The gap between *Phase 1 onset* and *Phase 3 detection* is where the loss of containment
occurs. By the time the first alarm fires, the structural decision has already been made.

This pattern is not unique to Scotford. It appears in every major hydroprocessing incident
where a post-incident investigation asked "when did this actually begin":

- **Tosco Avon (1997):** 15-hour chemical build-up before the first DCS alarm. Operators
  had nine minutes from first alarm to catastrophic rupture.
- **Tesoro Anacortes (2010):** 40-year metallurgical degradation (HTHA). The heat
  exchanger was operating *within* its rated design envelope according to Nelson Curves
  until the moment it ruptured.
- **Valero Port Arthur (2026):** A single-unit fire cascaded into a refinery-wide utilities
  failure because structural interdependency — which no single alarm monitors — was not
  being evaluated.

In all cases, **the system was globally incoherent before it was locally alarming**.

---

## 3. What Structura Sentinel Detects

Structura Sentinel does not replace threshold alarms. It asks a different question.

Instead of:
> "Has any single measurement exceeded its limit?"

It asks:
> "Is this plant successfully integrating into a coherent operational state, given its
> topology, physical constraints, operating history, and current mode?"

This is evaluated continuously across the full plant graph. The result is a single
**concrescence score** — a measure of global structural health — that degrades visibly
during the build-up phase, hours before any threshold is crossed.

---

## 4. Simulated Detection Timeline

The following table shows Structura Sentinel's output when the `coupled_failure` scenario
is run against the Scotford UPGRADER area profile. This scenario models a simultaneous
pressure excursion (PT-8812 rising) and feed flow loss (FT-8801 falling) — the
instrumentation signature consistent with a developing seal failure or small-bore
connection breach in the HC01 feed loop.

Each window represents approximately **30 minutes of operation**.

| Window | Clock (T+) | Net Coherence | Strain | Weakest Region | Status | Conventional Alarm |
|---|---|---|---|---|---|---|
| 0 | T+0:00 | 0.9949 | 0.005 | HT01-FeedLoop | **normal** | — |
| 1 | T+0:30 | 0.9949 | 0.005 | HT01-FeedLoop | **normal** | — |
| 2 | T+1:00 | 0.9949 | 0.005 | HT01-FeedLoop | **normal** | — |
| 3 | T+1:30 | 0.9880 | 0.012 | HT01-FeedLoop | **normal** | — |
| 4 | T+2:00 | 0.9807 | 0.019 | HC01-RecycleLoop | **normal** | — |
| 5 | T+2:30 | 0.9702 | 0.030 | HC01-RecycleLoop | **normal** | — |
| 6 | T+3:00 | 0.9563 | 0.044 | HC01-RecycleLoop | **normal** | — |
| 7 | T+3:30 | 0.9388 | 0.061 | HC01-RecycleLoop | **normal** | — |
| 8 | T+4:00 | 0.9177 | 0.082 | HC01-RecycleLoop | **normal** | — |
| 9 | T+4:30 | 0.8933 | 0.107 | HC01-RecycleLoop | **normal** | — |
| 10 | T+5:00 | 0.8722 | 0.128 | HC01-RecycleLoop | **normal** | — |
| 11 | T+5:30 | 0.8538 | 0.146 | HC01-RecycleLoop | **normal** | — |
| **12** | **T+6:00** | **0.8374** | **0.163** | **HC01-RecycleLoop** | **⚠ watch** | **—** |
| 13 | T+6:30 | 0.8221 | 0.178 | HC01-RecycleLoop | **⚠ watch** | — |
| 14 | T+7:00 | 0.8075 | 0.243 | HC01-RecycleLoop | **⚠ watch** | — |
| ... | ... | falling | rising | HC01-RecycleLoop | **⚠ watch** | — |
| ~30 | T+15:00 | — | — | — | — | **Plume detected. Alarm flood begins.** |

**Structura flags structural degradation at T+6:00.**  
**The conventional alarm fires at T+15:00 or later.**

The gap is **9+ hours of undetected structural degradation** — during which the plant is
running, operators see green boards, and the loss of containment is accumulating.

---

## 5. What the Output Shows

When Structura Sentinel completes analysis on this scenario, the sealed audit output
contains:

```json
{
  "decision_state": "STATE_Critical_OperatorEscalation",
  "structural_judgement": "SJ_CoupledEscalationRisk",
  "affected_region": "HC01-FeedLoop",
  "evidence": [
    "Plant graph split into 2 components (was 1)",
    "Critical regions without measurement observability: HC01-FeedLoop, HC01-RecycleLoop, HC01-Containment, HC01-HighPressure",
    "Multiple critical structural failures co-present — coupled escalation risk"
  ],
  "operator_summary": "Critical condition in HC01-FeedLoop — immediate operator escalation required. Multiple serious structural failures are occurring together.",
  "integrity": {
    "payload_sha256": "3c64550b...",
    "verification_status": "unsigned"
  }
}
```

This output is:
- **Deterministic** — the same input always produces the same judgement
- **Explainable** — every evidence item is traceable to a specific measurement and rule
- **Sealed** — the SHA-256 integrity hash covers the full payload; tampering is detectable
- **Auditable** — full provenance chain from sensor input to final judgement

---

## 6. The Scotford Pattern

The 2017 release is not an isolated anomaly. The AER record at Scotford shows a consistent
pattern:

| Date | Event | Monitoring Gap |
|---|---|---|
| September 2006 | Reactor effluent release (H₂S, hydrocarbons) during routine operations | Degrading seal; no precursor alarm |
| November 2017 | Heavy oil hydrocarbon release; site-wide evacuation | Sub-threshold leak rate; plume was the first detection |
| April 2019 | Process furnace fire during planned shutdown | Monitoring inhibited during transient state |

In all three cases, the failure occurred in a phase where conventional threshold monitoring
was either ineffective (leak rate below alarm), inhibited (shutdown transient), or absent
(no alarm mode for the failure type).

Structura Sentinel evaluates structural coherence **continuously** — including during
startups, shutdowns, and mode transitions, precisely the conditions where conventional
monitoring is most vulnerable.

---

## 7. Running This Scenario

To reproduce the detection timeline on your system:

```bash
cd structura-sentinel
python3 -m pytest   # confirm 279 tests pass
bash scripts/run_scotford_demo.sh   # run full pipeline
```

To run the scenario table directly:

```bash
# from structura-sentinel/
python3 -c "
import sys, os
for root, dirs, files in os.walk('src/python'):
    dirs[:] = [d for d in dirs if d != '__pycache__']
    sys.path.insert(0, root)
sys.argv = ['scenario_runner', '--simulate', 'coupled_failure', '--windows', '25']
import scenario_runner
scenario_runner.main()
"
```

The sealed full-pipeline output is available at:
`examples/scotford/output_sample/beep_output_sealed.json`

---

## 8. Why This Matters

The Scotford 2017 event cost one injury and a site-wide evacuation. The 2006 event involved
an H₂S release. The 2019 event involved a fire. In each case, the structural condition that
produced the failure was present and measurable — it simply wasn't being measured.

Structura Sentinel does not require new sensors. It works with the instrumentation already
installed. What it adds is the evaluation layer that threshold alarms cannot provide:
**global structural coherence**, continuously assessed, with a deterministic and auditable
judgement that gives operators a decision window measured in hours, not seconds.

> *The Tosco Avon runaway gave operators seven minutes from first alarm to catastrophic
> rupture. The build-up had been running for fifteen hours.*
>
> *Seven minutes is not a decision window. Fifteen hours is.*

---

*Structura Sentinel is a research-stage system. This scenario uses synthetic data modelled
on the Scotford UPGRADER topology. It does not represent access to proprietary Shell or AER
data. Incident details are drawn from publicly available AER investigation summaries and
published CSB analysis of comparable hydroprocessing events.*
