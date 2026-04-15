"""
validation/tep/adapters/tep_adapter.py

Converts a real TEP benchmark CSV (Rieth 2017 format) to the adapted.json
payload expected by the coupled runner and the old single-pass pipeline.

Usage:
    adapter = TEPAdapter("validation/tep/configs/ontological_bridge.json")
    adapter.adapt_csv_to_json(csv_path, output_path)

The bridge JSON supplies the unit/loop/structural-group ontology.  The adapter
resolves each variable's aliases against the CSV column list and builds:
  - resolved_signals: list of {unit, role, canonical_name, source_column}
  - signals: dict of {canonical_name: [float, ...]}  (one value per row)
  - metadata: {dataset, source_file, row_count, fault_id, fault_onset_index,
               operating_mode}
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


class TEPAdapterError(RuntimeError):
    """Raised when adaptation fails (missing required columns, bad CSV, etc.)."""


class TEPAdapter:
    """Adapt a TEP benchmark CSV to the coupled-runner adapted.json format."""

    def __init__(self, bridge_path: str | Path) -> None:
        bridge_path = Path(bridge_path)
        if not bridge_path.exists():
            raise TEPAdapterError(f"Bridge not found: {bridge_path}")
        with bridge_path.open() as f:
            self._bridge = json.load(f)

    # ── public ────────────────────────────────────────────────────────────────

    def adapt_csv_to_json(
        self,
        csv_path: str | Path,
        output_path: str | Path,
    ) -> dict[str, Any]:
        """
        Read *csv_path*, build the adapted payload, write to *output_path*,
        and return the payload dict.
        """
        csv_path    = Path(csv_path)
        output_path = Path(output_path)

        rows, columns = self._read_csv(csv_path)
        col_set = set(columns)

        # ── metadata ──────────────────────────────────────────────────────────
        first = rows[0]
        fault_id         = int(first.get("fault_id",     first.get("Fault_Id",    0)))
        fault_onset_raw  = first.get("fault_onset",      first.get("Fault_Onset", None))
        fault_onset      = int(fault_onset_raw) if fault_onset_raw not in (None, "", "None") else None
        operating_mode   = int(first.get("mode",         first.get("Mode",        1)))
        row_count        = len(rows)

        metadata: dict[str, Any] = {
            "dataset":            self._bridge.get("dataset", "tep"),
            "source_file":        str(csv_path),
            "row_count":          row_count,
            "fault_id":           fault_id,
            "fault_onset_index":  fault_onset,
            "operating_mode":     operating_mode,
        }

        # ── resolve signals ───────────────────────────────────────────────────
        resolved_signals: list[dict[str, str]] = []
        signal_arrays:   dict[str, list[float]] = {}

        units = self._bridge.get("units", {})
        for unit_name, unit_def in units.items():
            for role, var_def in unit_def.get("variables", {}).items():
                canonical = var_def["canonical_name"]
                aliases   = var_def.get("aliases", [])
                source_col = self._find_column(aliases, col_set)
                if source_col is None:
                    continue
                resolved_signals.append({
                    "unit":           unit_name,
                    "role":           role,
                    "canonical_name": canonical,
                    "source_column":  source_col,
                })
                signal_arrays[canonical] = [
                    float(r[source_col]) for r in rows
                ]

        if not resolved_signals:
            raise TEPAdapterError(
                f"No signals resolved from {csv_path} using bridge {self._bridge.get('bridge_version')}"
            )

        # ── check required loop roles are present ─────────────────────────────
        resolved_keys = {f"{s['unit']}.{s['role']}" for s in resolved_signals}
        for loop in self._bridge.get("loops", []):
            for role_key in loop.get("roles_used", []):
                if role_key not in resolved_keys:
                    raise TEPAdapterError(
                        f"Required loop signal '{role_key}' not found in CSV {csv_path}. "
                        f"Available resolved: {sorted(resolved_keys)}"
                    )

        # ── time axis ─────────────────────────────────────────────────────────
        time_col = next((c for c in ("sample", "Sample", "t", "time", "Time") if c in col_set), None)
        if time_col:
            time_vals = [int(float(r[time_col])) for r in rows]
        else:
            time_vals = list(range(row_count))

        # ── assemble payload ──────────────────────────────────────────────────
        payload: dict[str, Any] = {
            "dataset":           self._bridge.get("dataset", "tep"),
            "bridge_version":    self._bridge.get("bridge_version", "v2"),
            "metadata":          metadata,
            "units":             self._bridge["units"],
            "loops":             self._bridge.get("loops", []),
            "structural_groups": self._bridge.get("structural_groups", {}),
            "resolved_signals":  resolved_signals,
            "signals":           {"time": time_vals, **signal_arrays},
        }

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        return payload

    # ── internal ──────────────────────────────────────────────────────────────

    @staticmethod
    def _read_csv(path: Path) -> tuple[list[dict[str, str]], list[str]]:
        with path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows   = list(reader)
            cols   = reader.fieldnames or []
        if not rows:
            raise TEPAdapterError(f"CSV is empty: {path}")
        return rows, list(cols)

    @staticmethod
    def _find_column(aliases: list[str], col_set: set[str]) -> str | None:
        """Return the first alias that appears in the CSV column set."""
        for alias in aliases:
            if alias in col_set:
                return alias
        return None
