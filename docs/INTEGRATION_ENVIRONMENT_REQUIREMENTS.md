# Structura Sentinel — Integration Environment Requirements

Engine Version: 0.5.0
Date: 2026-04-06
Author: Duston Moore

---

# 1. Purpose

This document defines the exact environment, inputs, commands, and expected outputs required to:

1. Execute the full VeriStrain Scotford pipeline end-to-end
2. Enable all integration tests (currently 9 skipped tests)
3. Ensure reproducible and deterministic system behaviour

This document is authoritative for:

* CLI execution
* Integration test activation
* End-to-end validation
* Demo reproducibility

---

# 2. Definition of "Full Pipeline"

A **full pipeline run** is defined as:

1. Load Scotford profile (rules, escalation, calibration)
2. Ingest scenario or real data
3. Build occasions
4. Update region memory histories
5. Compute local concrescence per region
6. Classify symbolic judgements (SJ_*)
7. Evaluate escalation rules
8. Construct region graph
9. Compute global concrescence
10. Generate explanation output (region + system)
11. Emit structured result

---

# 3. Required Environment

## 3.1 Python Version

* Python ≥ 3.10 (recommended 3.11)

Verify:

```bash
python --version
```

---

## 3.2 Required Python Packages

Minimum required:

```bash
pip install numpy
```

(Optional but recommended for future extensions):

```bash
pip install pandas
pip install networkx
pip install hypothesis
```

---

## 3.3 Project Structure

The following directories must exist:

```text
project_root/
  profiles/
    scotford/
      rules.json
      escalation.json
      calibration.json
      ... (remaining profile files)
  domain/
  temporal/
  fusion/
  ingestion/
  cli/
  tests/
  docs/
```

---

## 3.4 Environment Variables

None strictly required at this stage.

If introduced later, they must be documented here.

---

# 4. Required Input Data

## 4.1 Profile Data

Must be loadable via:

```python
load_scotford_profile_data()
```

Required contents:

* rules.json
* escalation.json
* calibration.json
* any additional referenced profile files

Validation:

* Must pass all tests in `test_profile_loader.py`

---

## 4.2 Scenario Inputs

Scenarios are defined internally in:

```text
cli/scenario_runner.py
```

Supported scenarios:

* baseline
* pressure_ramp
* pump_degradation
* sudden_isolation
* coupled_failure
* recovery

Each scenario must produce:

* valid region states
* valid timestamps / windows
* consistent region identifiers

---

## 4.3 Region Graph

Graph must be constructible via:

```python
build_scotford_region_graph()
```

Expected topology includes:

* Feed → HP
* HP → Containment (weight 1.0)
* HP ↔ Recycle
* Recycle → Feed
* HT01 → Feed

---

# 5. CLI Execution

## 5.1 Scenario Simulation

Run:

```bash
python -m cli.scenario_runner --simulate baseline
```

Expected behaviour:

* Prints or returns per-window concrescence values
* Produces region-level and system-level outputs

---

## 5.2 Stress Test

Run:

```bash
python -m cli.scenario_runner --stress-test
```

Expected output:

* For each scenario:

  * first warning window
  * first critical window
  * minimum concrescence
  * dominant failure channel

---

## 5.3 Full Pipeline Execution (Expected Standard Form)

Future unified command (recommended):

```bash
python -m cli.scotford_pipeline --scenario baseline
```

Expected output:

* Structured JSON including:

  * region results
  * global concrescence
  * propagation risks
  * coupled collapse pairs
  * escalation decisions
  * explanation output

---

# 6. Expected Output Structure

A valid full pipeline output must include:

```json
{
  "regions": [...],
  "global": {
    "network_concrescence": float,
    "min_link": float,
    "topological_invariant": float,
    "dominant_channel": "T|P|H|M",
    "coupled_pairs": [...]
  },
  "propagation": {
    "region_id": float
  },
  "escalation": [...],
  "explanation": {
    "system": {...},
    "regions": [...]
  }
}
```

---

# 7. Integration Test Activation

## 7.1 Current State

* 9 integration tests are marked with `skipif`
* Reason: full pipeline environment not guaranteed

---

## 7.2 Activation Requirements

To enable integration tests:

### Requirement 1

CLI commands must execute without error:

* scenario_runner
* (future) scotford_pipeline

### Requirement 2

Profile loader must succeed without fallback paths

### Requirement 3

Region graph must build deterministically

### Requirement 4

Explanation engine must return structured output

---

## 7.3 Activation Procedure

1. Ensure all required directories exist
2. Ensure profile JSON files are present
3. Run:

```bash
pytest tests/
```

4. Remove or conditionally disable `skipif` for integration tests
5. Re-run:

```bash
pytest tests/ -v
```

---

## 7.4 Success Condition

All tests must pass:

```text
209 passed, 0 skipped
```

---

# 8. Determinism Requirements

The system must satisfy:

* identical input → identical output
* no randomness without explicit seed
* no time-dependent variation

Validation:

* Covered in `test_explanation_engine.py`
* Must also hold for integration tests

---

# 9. Failure Conditions

Integration is considered failed if:

* CLI crashes
* profile loading fails
* graph construction fails
* explanation output is missing or inconsistent
* escalation rules fail to resolve
* output structure deviates from schema

---

# 10. Logging and Artefacts

Recommended output directory:

```text
artifacts/integration_runs/
```

Each run should store:

```text
baseline.json
pressure_ramp.json
coupled_failure.json
recovery.json
```

Each file must include:

* region outputs
* global outputs
* propagation risks
* escalation results
* explanation output

---

# 11. Known Gaps (Pre-Integration)

Before full integration:

* No real-world data ingestion
* No performance benchmarking
* No stochastic stress testing
* No external system interfaces

---

# 12. Post-Integration Goals

Once integration tests pass:

1. Add stochastic stress mode
2. Add performance profiling
3. Add visualisation layer
4. Validate against real datasets
5. Prepare client-facing demo package

---

# 13. Final Definition

A system is considered **integration-complete** when:

* All unit tests pass
* All integration tests pass
* CLI produces deterministic outputs
* Output schema is stable
* Explanation matches computation

---

## Final Statement

This document defines the minimum conditions required to run, validate, and demonstrate the VeriStrain Scotford Engine as a complete system.

Any deviation from these conditions must be documented before integration tests are considered valid.
