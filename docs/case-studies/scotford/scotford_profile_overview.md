# Scotford Upgrader — Structura Sentinel Profile Overview

**Site:** Scotford Upgrader, Alberta, Canada  
**Profile version:** `scotford_profile_0.3`  
**Ruleset version:** `industrial_rules_0.5`  
**Topology model version:** `scotford_topo_0.3`  
**Deployment profile:** `structura-sentinel-scotford`

---

## Site areas

| Area ID | Display name | Safety criticality | Process type |
|---|---|---|---|
| UPGRADER | Upgrader Process | SAFETY_CRITICAL | upgrader |
| HYDROTREATER | Hydrotreater | HIGH | upgrader |
| FEED_PREP | Feed Preparation | HIGH | upgrader |
| UTILITY | Utilities | MODERATE | utility |
| OFFSITES | Offsites and Storage | LOW | offsites |

The Upgrader Process area is the highest-consequence zone. It contains the primary hydrocrackers and fractionator. All anomalies detected here carry the highest criticality multiplier (1.7×) and auto-escalate above a composite score of 5.0.

---

## Critical units and required sensors

### Hydrocracker-01
`PT-8801`, `PT-8802`, `PT-8812`, `FT-8801`, `FT-8802`, `TT-8801`, `TT-8802`, `LT-8801`, `XV-8801`, `XV-8802`

### Hydrocracker-02
`PT-8901`, `PT-8902`, `FT-8901`, `FT-8902`, `TT-8901`, `LT-8901`, `XV-8901`

### Fractionator-01
`PT-9001`, `PT-9002`, `FT-9001`, `TT-9001`, `TT-9002`, `LT-9001`, `LT-9002`

### Hydrotreater-01
`PT-7001`, `PT-7002`, `FT-7001`, `TT-7001`, `XV-7001`

### Hydrotreater-02
`PT-7101`, `PT-7102`, `FT-7101`, `TT-7101`, `XV-7101`

### FeedPrep-01
`PT-6001`, `FT-6001`, `FT-6002`, `LT-6001`, `XV-6001`

Missing required sensors degrade the observability status of the affected unit and are flagged in the audit output.

---

## Essential redundancy pairs

These component pairs form critical redundancy loops. Loss of either half triggers a redundancy-lost flag:

| Pair | Description |
|---|---|
| P-204A / P-204B | Hydrocracker feed pumps |
| P-205A / P-205B | Hydrocracker charge pumps |
| K-301A / K-301B | Recycle gas compressors |
| E-401A / E-401B | Feed/effluent heat exchangers |
| XV-8801 / XV-8802 | Hydrocracker block valves |

---

## Nominal loop structures

| Loop ID | Unit | Type |
|---|---|---|
| HC01-FeedLoop | Hydrocracker-01 | feed |
| HC01-RecycleLoop | Hydrocracker-01 | recycle |
| HC01-ReliefPath | Hydrocracker-01 | relief |

---

## Escalation policy summary

| Area | Criticality multiplier | Dual confirmation required | Auto-escalate threshold | Suppression modes |
|---|---|---|---|---|
| UPGRADER | 1.7× | No | 5.0 | MAINTENANCE_BYPASS, SHUTDOWN |
| HYDROTREATER | 1.3× | No | 6.0 | SHUTDOWN |
| FEED_PREP | 1.3× | Yes | 6.5 | MAINTENANCE_BYPASS, SHUTDOWN |
| UTILITY | 1.0× | Yes | 7.5 | MAINTENANCE_BYPASS |
| OFFSITES | 0.8× | Yes | 8.0 | MAINTENANCE_BYPASS, SHUTDOWN |

---

## Topology regions

The Scotford profile pre-declares the following plant regions for use by the topology and structural analysis layers:

| Region ID | Type | Safety criticality |
|---|---|---|
| HC01-FeedLoop | unit | SAFETY_CRITICAL |
| HC01-RecycleLoop | unit | HIGH |
| HC01-Containment | containment | SAFETY_CRITICAL |
| HC01-HighPressure | high_pressure | SAFETY_CRITICAL |
| HT01-FeedLoop | unit | HIGH |

---

## Source files

- Profile: [`src/python/structura_sentinel/profiles/scotford_profile.py`](../../../src/python/structura_sentinel/profiles/scotford_profile.py)
- Industrial schema: [`src/python/structura_sentinel/profiles/industrial_schema.py`](../../../src/python/structura_sentinel/profiles/industrial_schema.py)
- Pipeline: [`src/python/structura_sentinel/cli/scotford_pipeline.py`](../../../src/python/structura_sentinel/cli/scotford_pipeline.py)
- Sample output: [`examples/scotford/output_sample/`](../../../examples/scotford/output_sample/)
