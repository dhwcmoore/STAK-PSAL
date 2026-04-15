#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$SCRIPT_DIR/.."
SENTINEL_SRC="$ROOT/src/python"
SENTINEL_PKG="$SENTINEL_SRC/structura_sentinel"

# Build PYTHONPATH: src/python root + sentinel package root + all first- and second-level subdirs
# Mirrors the sys.path construction in tests/conftest.py
PYPATH="$SENTINEL_SRC:$SENTINEL_PKG"
for d in "$SENTINEL_PKG"/*/; do
    [ -d "$d" ] && PYPATH="$PYPATH:$d"
    for sub in "$d"*/; do
        [ -d "$sub" ] && PYPATH="$PYPATH:$sub"
    done
done

echo "==> Running demo pipeline..."
PYTHONPATH="$PYPATH" python3 "$SENTINEL_PKG/cli/demo_pipeline.py"

echo ""
echo "Output: $ROOT/output/beep_output.json"
