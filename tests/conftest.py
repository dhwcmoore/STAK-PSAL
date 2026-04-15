"""
STAK-PSAL/tests/conftest.py — Resilience-aware sys.path setup.
Bridges the 'structura_sentinel' namespace to the flattened DatDrive core.
"""

import os
import sys
import types
from pathlib import Path

# 1. Dynamic Root Discovery
# This resolves correctly whether the path is /data/ or /DatDrive/
_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC_PYTHON = _REPO_ROOT / "src" / "python"

if not _SRC_PYTHON.exists():
    raise RuntimeError(f"STAK-PSAL source directory not found at: {_SRC_PYTHON}")

# 2. Add Core Roots to Path
# This allows 'import stak_psal' or 'import fusion' style imports
for _p in (_REPO_ROOT, _SRC_PYTHON):
    _path_str = str(_p)
    if _path_str not in sys.path:
        sys.path.insert(0, _path_str)

# 3. Namespace Setup
if "structura_sentinel" not in sys.modules:
    sentinel_shim = types.ModuleType("structura_sentinel")
    sentinel_shim.__path__ = [str(_SRC_PYTHON / "structura_sentinel")]
    sys.modules["structura_sentinel"] = sentinel_shim

# 4. Support "Flat Imports" (e.g., from fusion.classifier import ...)
# We recursively scan _SRC_PYTHON to ensure every logic boundary is visible.
_paths_to_add = []
try:
    with os.scandir(_SRC_PYTHON) as entries:
        for entry in entries:
            # Skip hidden files, __pycache__, and non-directories
            if entry.is_dir() and not entry.name.startswith((".", "_")):
                _paths_to_add.append(entry.path)
                
                # Scan one level deeper for profile configurations (e.g., profiles/scotford)
                try:
                    with os.scandir(entry.path) as sub_entries:
                        for sub in sub_entries:
                            if sub.is_dir() and not sub.name.startswith((".", "_")):
                                _paths_to_add.append(sub.path)
                except OSError:
                    continue
except FileNotFoundError:
    pass

# Ensure every structural boundary (fusion, domain, temporal) is top-level visible
for p in _paths_to_add:
    if p not in sys.path:
        sys.path.insert(0, p)

# Ignore existing collection errors if needed
collect_ignore = []