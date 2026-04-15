"""
Fetch real Tennessee Eastman Process data from the Rieth et al. (2017)
benchmark dataset hosted on GitHub.

Source:
  https://github.com/camarajr/TEP
  Rieth, C.A., et al. (2017). Issues and Advances in Anomaly Detection Evaluation
  for Joint Human-Machine Systems. Advances in Human Factors in Robots and
  Unmanned Systems.

Column layout (52 columns per file):
  Columns 0–40  : xmeas_1 through xmeas_41   (measured variables)
  Columns 41–51 : xmv_1   through xmv_11     (manipulated variables)

File naming convention in that repo:
  d00.dat   IDV0 nominal training
  d00_te.dat IDV0 nominal test
  d01.dat   IDV1 training
  d01_te.dat IDV1 test
  ...
  d21.dat   IDV21 training

Fault onset (test files, _te suffix):
  All _te files introduce the fault at sample 160 (row index 160).
  Training files (no _te suffix) are nominal throughout.

Usage:
  python3 fetch_real_tep.py [--out-dir validation/tep/datasets/real]
"""
from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

# Base URL — YKatser/CPDE mirror of the Braatz TEP benchmark dataset
_BASE = "https://raw.githubusercontent.com/YKatser/CPDE/master/TEP_data/"

# Files to fetch: (remote_name, local_name, fault_id, is_test, fault_onset)
_TARGETS = [
    ("d00.dat",    "real_idv0_train.dat", 0,  False, None),
    ("d00_te.dat", "real_idv0_test.dat",  0,  True,  None),  # IDV0: nominal, no fault onset
    ("d02.dat",    "real_idv2_train.dat", 2,  False, None),
    ("d02_te.dat", "real_idv2_test.dat",  2,  True,  160),
]

_XMEAS_COLS = [f"xmeas_{i}" for i in range(1, 42)]   # xmeas_1..xmeas_41
_XMV_COLS   = [f"xmv_{i}"   for i in range(1, 12)]   # xmv_1..xmv_11
_ALL_COLS   = _XMEAS_COLS + _XMV_COLS                 # 52 columns


def fetch_dat(url: str, dest: Path) -> None:
    print(f"  fetching {url}")
    urllib.request.urlretrieve(url, dest)


def dat_to_csv(
    dat_path: Path,
    csv_path: Path,
    fault_id: int,
    fault_onset: int | None,
    mode: int = 1,
) -> int:
    """
    Convert a space-separated .dat file to a structured CSV with metadata columns.
    Returns row count.
    """
    rows = []
    with dat_path.open("r") as f:
        for line in f:
            vals = line.strip().split()
            if not vals:
                continue
            if len(vals) != 52:
                raise ValueError(
                    f"{dat_path.name}: expected 52 values per row, got {len(vals)}"
                )
            rows.append(vals)

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w") as out:
        header = ["sample", "fault_id", "fault_onset", "mode"] + _ALL_COLS
        out.write(",".join(header) + "\n")
        onset_val = fault_onset if fault_onset is not None else ""
        for i, vals in enumerate(rows):
            row = [str(i), str(fault_id), str(onset_val), str(mode)] + vals
            out.write(",".join(row) + "\n")

    return len(rows)


def main() -> None:
    PROJECT_ROOT = Path(__file__).resolve().parents[3]

    parser = argparse.ArgumentParser(description="Fetch real TEP .dat files and convert to CSV.")
    parser.add_argument(
        "--out-dir",
        default=str(PROJECT_ROOT / "validation" / "tep" / "datasets" / "real"),
        help="Directory to write fetched and converted files",
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Skip downloading if .dat files are already present",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dat_dir = out_dir / "dat"
    dat_dir.mkdir(parents=True, exist_ok=True)

    manifest_entries = []

    for remote_name, local_name, fault_id, is_test, fault_onset in _TARGETS:
        dat_path = dat_dir / local_name
        csv_name = local_name.replace(".dat", ".csv")
        csv_path = out_dir / csv_name

        # Fetch
        if not dat_path.exists() or not args.skip_fetch:
            try:
                fetch_dat(_BASE + remote_name, dat_path)
            except Exception as e:
                print(f"  [WARN] could not fetch {remote_name}: {e}")
                print(f"         Place {remote_name} manually at {dat_path} then re-run with --skip-fetch")
                continue
        else:
            print(f"  [skip] {dat_path.name} already present")

        # Convert
        try:
            n_rows = dat_to_csv(dat_path, csv_path, fault_id, fault_onset, mode=1)
            print(f"  [ok]   {csv_name}: {n_rows} rows")
        except Exception as e:
            print(f"  [FAIL] {dat_path.name}: {e}")
            continue

        tag = "test" if is_test else "train"
        run_id = f"real_idv{fault_id}_{tag}"
        manifest_entries.append({
            "run_id":            run_id,
            "csv_path":          str(csv_path),
            "fault_id":          f"IDV{fault_id}",
            "operating_mode":    "Mode1",
            "fault_onset_index": fault_onset,
            "notes":             f"Real TEP data. Rieth 2017 benchmark. {'Test file — fault onset t=160.' if is_test else 'Training file — nominal throughout.'}",
        })

    if manifest_entries:
        import json
        manifest_path = PROJECT_ROOT / "validation" / "tep" / "configs" / "tep_real_manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("w") as f:
            json.dump(manifest_entries, f, indent=2)
        print(f"\nManifest written: {manifest_path}  ({len(manifest_entries)} entries)")
        print("\nNext command:")
        print(
            f"  python3 -m validation.tep.runners.run_tep_batch \\\n"
            f"    --manifest {manifest_path.relative_to(PROJECT_ROOT)} \\\n"
            f"    --bridge   validation/tep/configs/ontological_bridge.json \\\n"
            f"    --output-root validation/tep/outputs/real_runs \\\n"
            f"    --batch-csv   validation/tep/outputs/real_batch_summary.csv \\\n"
            f"    --batch-json  validation/tep/outputs/real_batch_summary.json \\\n"
            f"    --plots"
        )
    else:
        print("\nNo files converted. Check network access or place .dat files manually.")


if __name__ == "__main__":
    main()
