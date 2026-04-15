#!/usr/bin/env bash
# run.sh — Duston's Failure Theorem: minimal executable artefact.
#
# Two configurations share the same observation M(G) = (R_count, B_count).
# The formal gate admits one and rejects the other, with a violation witness.
# Observation does not decide. Proof decides.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GATE="$SCRIPT_DIR/_build/default/src/ocaml/witness_gate.exe"
EXAMPLES="$SCRIPT_DIR/artefact/examples"
OUTPUTS="$SCRIPT_DIR/artefact/outputs"

# Build
cd "$SCRIPT_DIR"
dune build src/ocaml/witness_gate.exe

# Adjudicate G1 (path graph — admissible tree)
"$GATE" < "$EXAMPLES/witness_admissible.json" > "$OUTPUTS/verdict_g1.json"

# Adjudicate G2 (triangle + isolated vertex — same observation, inadmissible)
"$GATE" < "$EXAMPLES/witness_triangle_isolated.json" > "$OUTPUTS/verdict_g2.json"

V1=$(python3 -c "import json,sys; print(json.load(open('$OUTPUTS/verdict_g1.json'))['verdict'])")
V2=$(python3 -c "import json,sys; print(json.load(open('$OUTPUTS/verdict_g2.json'))['verdict'])")

echo ""
echo "============================================================"
echo "  Duston's Failure Theorem — canonical artefact"
echo "============================================================"
echo ""
echo "  Observation function: M(G) = (R_count, B_count)"
echo ""
echo "  G1  path graph (4 vertices, 3 edges, acyclic, connected)"
echo "  G2  triangle (V0-V1-V2-V0) + isolated vertex V3"
echo ""
echo "  M(G1) = (4, 3)"
echo "  M(G2) = (4, 3)   <-- same observation"
echo ""
echo "  Euler identity:"
echo "    G1: beta1 + R = B + beta0  =>  0+4 = 3+1 = 4  HOLDS"
echo "    G2: beta1 + R = B + beta0  =>  1+4 = 3+2 = 5  HOLDS"
echo ""
echo "  Admissibility predicate:  Phi(G) := (beta0 = 1) AND (beta1 = 0)"
echo ""
echo "  verdict(G1) = $V1"
echo "  verdict(G2) = $V2"
echo ""
echo "  Violation witness for G2:"
echo "    beta0 = 2   (expected 1 — ViolatesConnectedness)"
echo ""
echo "  CONCLUSION:"
echo "    M(G1) = M(G2) but G1 |= Phi and G2 |/= Phi."
echo "    Observation does not determine admissibility."
echo "    Proof decides."
echo "============================================================"
echo ""

# Hard assertions
[ "$V1" = "ADMISSIBLE" ]            || { echo "ASSERTION FAILED: expected G1=ADMISSIBLE, got $V1";  exit 1; }
[ "$V2" = "VIOLATES_CONNECTEDNESS" ] || { echo "ASSERTION FAILED: expected G2=VIOLATES_CONNECTEDNESS, got $V2"; exit 1; }

echo "  All assertions verified."
echo ""
