"""
tests/test_adversarial_euler.py
================================
Tier-2 Adversarial Euler Audit — Isomorphism stress-test.

Strategy
--------
Generate adversarial graphs using the Python topology module and push
them through the OCaml witness_gate kernel.  Each adversarial case is
designed to:

  1. Satisfy the Euler identity  β₁ + |V| = |E| + β₀  (so the checksum
     passes), BUT violate structural admissibility (β₀ ≠ 1 or β₁ ≠ 0).

  2. OR violate the Euler identity outright (forgery attempt), which the
     gate must reject at the decode stage.

The canonical attack: inject a graph where |V| and |E| suggest a spanning
tree (β₁ = 0), but a hidden disconnected component (β₀ > 1) breaks the
admissibility predicate.

Test structure
--------------
Section A — Python-only assertions:
  Verify that compute_homology produces the correct β values.

Section B — End-to-end OCaml gate assertions:
  Serialize the computed β values as a JSON witness and verify that
  witness_gate.exe returns the expected admission verdict.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

import pytest

# ---------------------------------------------------------------------------
# sys.path — add the invariant engine directory (3 levels deep, not covered
# by the root conftest.py which only scans 2 levels).
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[1]
_ENGINE = (
    _REPO_ROOT
    / "src" / "python" / "structura_sentinel" / "invariants" / "engine"
)
if str(_ENGINE) not in sys.path:
    sys.path.insert(0, str(_ENGINE))

from regions import RegionalSystem              # noqa: E402
from chain_complex import build_chain_complex   # noqa: E402
from homology import compute_homology           # noqa: E402

# ---------------------------------------------------------------------------
# OCaml gate binary
# ---------------------------------------------------------------------------

_OCAML_DIR   = _REPO_ROOT / "src" / "ocaml"
_GATE_BINARY = _OCAML_DIR / "_build" / "default" / "witness_gate.exe"

_CANONICAL_PROV = {
    "projection_version": 1,
    "threshold":     "3/5",
    "padding_delta": "1/20",
    "min_confidence": "7/10",
    "max_time_delta": 12,
    "ledger_width":  "5/2",
}


def _build_gate() -> None:
    """Build witness_gate.exe if not already present."""
    if _GATE_BINARY.exists():
        return
    result = subprocess.run(
        ["dune", "build", "--root", str(_OCAML_DIR), "witness_gate.exe"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip(
            f"Could not build witness_gate.exe:\n{result.stderr}"
        )


def _gate_verdict(r_count: int, b_count: int, beta0: int, beta1: int) -> str:
    """Send a witness JSON to the OCaml gate and return the verdict string."""
    _build_gate()
    witness = {
        "R_count": r_count,
        "B_count": b_count,
        "beta0":   beta0,
        "beta1":   beta1,
        "prov":    _CANONICAL_PROV,
    }
    proc = subprocess.run(
        [str(_GATE_BINARY)],
        input=json.dumps(witness),
        capture_output=True,
        text=True,
    )
    payload = json.loads(proc.stdout.strip())
    return payload["verdict"]


# ---------------------------------------------------------------------------
# Graph constructors
# ---------------------------------------------------------------------------

def _path_graph(n: int) -> RegionalSystem:
    """Path graph: V0 — V1 — ... — V(n-1).  Tree, β₀=1, β₁=0."""
    s = RegionalSystem(f"path_{n}")
    for i in range(n):
        s.add_region(f"v{i}", 0)
    for i in range(n - 1):
        ename = f"e{i}_{i+1}"
        s.add_region(ename, 1)
        s.add_boundary_contact(ename, f"v{i+1}", +1)
        s.add_boundary_contact(ename, f"v{i}",   -1)
    return s


def _ring_graph(n: int) -> RegionalSystem:
    """Ring graph: V0 — V1 — ... — V(n-1) — V0.  β₀=1, β₁=1."""
    s = RegionalSystem(f"ring_{n}")
    for i in range(n):
        s.add_region(f"v{i}", 0)
    for i in range(n):
        j = (i + 1) % n
        ename = f"e{i}_{j}"
        s.add_region(ename, 1)
        s.add_boundary_contact(ename, f"v{j}", +1)
        s.add_boundary_contact(ename, f"v{i}", -1)
    return s


def _hidden_partition() -> RegionalSystem:
    """
    Two disconnected paths: (V0—V1) and (V2—V3).

    Topological signature:
      |V|=4, |E|=2, β₀=2, β₁=0
      Euler: 0+4 = 2+2 ✓  (PASSES the checksum gate)
      Admissible: ✗  (β₀ ≠ 1 → ViolatesConnectedness)

    This is the 'Invisible Loop' attack: locally each subtree is valid
    (no cycles), but a hidden disconnection makes the global structure
    inadmissible.  The Euler identity cannot distinguish this from a
    genuine tree.
    """
    s = RegionalSystem("hidden_partition")
    for name in ("v0", "v1", "v2", "v3"):
        s.add_region(name, 0)
    # Component 1: V0 — V1
    s.add_region("e0_1", 1)
    s.add_boundary_contact("e0_1", "v1", +1)
    s.add_boundary_contact("e0_1", "v0", -1)
    # Component 2: V2 — V3  (no edge connecting to component 1)
    s.add_region("e2_3", 1)
    s.add_boundary_contact("e2_3", "v3", +1)
    s.add_boundary_contact("e2_3", "v2", -1)
    return s


def _triangle_plus_isolated() -> RegionalSystem:
    """
    Triangle V0—V1—V2—V0 with an isolated vertex V3.

    Topological signature:
      |V|=4, |E|=3, β₀=2, β₁=1
      Euler: 1+4 = 3+2 ✓  (Euler holds)
      Admissible: ✗  (β₀ ≠ 1 → ViolatesConnectedness, checked first)
    """
    s = RegionalSystem("triangle_plus_isolated")
    for name in ("v0", "v1", "v2", "v3"):
        s.add_region(name, 0)
    for (ename, vfrom, vto) in [
        ("e0_1", "v0", "v1"),
        ("e1_2", "v1", "v2"),
        ("e2_0", "v2", "v0"),
    ]:
        s.add_region(ename, 1)
        s.add_boundary_contact(ename, vto,   +1)
        s.add_boundary_contact(ename, vfrom, -1)
    # V3 is isolated — no edges connect to it
    return s


def _isolated_forest(n: int) -> RegionalSystem:
    """n isolated vertices — maximally disconnected.  β₀=n, β₁=0."""
    s = RegionalSystem(f"isolated_{n}")
    for i in range(n):
        s.add_region(f"v{i}", 0)
    return s


# ---------------------------------------------------------------------------
# Shared helper
# ---------------------------------------------------------------------------

def _betti(system: RegionalSystem) -> tuple[int, int]:
    """Return (β₀, β₁) computed by the Python homology engine."""
    cc  = build_chain_complex(system)
    hom = compute_homology(cc)
    b0  = hom.get(0).betti if 0 in hom else 0
    b1  = hom.get(1).betti if 1 in hom else 0
    return b0, b1


def _counts(system: RegionalSystem) -> tuple[int, int]:
    """Return (R_count, B_count) = (|V|, |E|) from the chain complex."""
    cc = build_chain_complex(system)
    return cc.rank(0), cc.rank(1)


# ===========================================================================
# Section A — Python-only homology assertions
# ===========================================================================

class TestPythonHomology:
    """Verify that compute_homology produces correct β values for each graph."""

    def test_path_graph_is_tree(self):
        """Path of 4 vertices: β₀=1, β₁=0 (connected acyclic tree)."""
        b0, b1 = _betti(_path_graph(4))
        assert b0 == 1, f"expected β₀=1 (connected), got {b0}"
        assert b1 == 0, f"expected β₁=0 (no cycles), got {b1}"

    def test_ring_has_one_cycle(self):
        """4-ring: β₀=1, β₁=1 (connected, one independent cycle)."""
        b0, b1 = _betti(_ring_graph(4))
        assert b0 == 1, f"expected β₀=1, got {b0}"
        assert b1 == 1, f"expected β₁=1, got {b1}"

    def test_hidden_partition_detects_two_components(self):
        """
        Hidden partition (two disconnected pairs): β₀=2.
        The Python layer MUST report the disconnection; it must not be
        fooled by the locally-valid subtrees.
        """
        b0, b1 = _betti(_hidden_partition())
        assert b0 == 2, (
            f"expected β₀=2 (two disconnected components), got {b0}. "
            "If this fails the Python homology engine has a false-negative."
        )
        assert b1 == 0, f"expected β₁=0 (no cycles), got {b1}"

    def test_triangle_plus_isolated(self):
        """Triangle + isolated vertex: β₀=2, β₁=1."""
        b0, b1 = _betti(_triangle_plus_isolated())
        assert b0 == 2, f"expected β₀=2, got {b0}"
        assert b1 == 1, f"expected β₁=1, got {b1}"

    def test_three_isolated_vertices(self):
        """3 isolated vertices: β₀=3, β₁=0."""
        b0, b1 = _betti(_isolated_forest(3))
        assert b0 == 3, f"expected β₀=3, got {b0}"
        assert b1 == 0, f"expected β₁=0, got {b1}"

    def test_euler_identity_holds_for_all_cases(self):
        """
        Euler-Poincaré: β₁ + |V| = |E| + β₀ must hold for every graph.
        This is the identity the OCaml gate enforces; verifying it on
        the Python side confirms the bridge payload will pass the
        decode stage before reaching the admissibility check.
        """
        cases = [
            ("path_4",            _path_graph(4)),
            ("ring_4",            _ring_graph(4)),
            ("hidden_partition",  _hidden_partition()),
            ("triangle+isolated", _triangle_plus_isolated()),
            ("isolated_forest_3", _isolated_forest(3)),
        ]
        for name, system in cases:
            b0, b1    = _betti(system)
            r, b      = _counts(system)
            lhs = b1 + r
            rhs = b  + b0
            assert lhs == rhs, (
                f"{name}: Euler identity violated. "
                f"β₁+|V|={b1}+{r}={lhs}  ≠  |E|+β₀={b}+{b0}={rhs}"
            )


# ===========================================================================
# Section B — End-to-end OCaml gate assertions
# ===========================================================================

class TestOCamlGate:
    """
    Verify that witness_gate.exe produces the correct verdict for each
    adversarial graph.  Requires dune + opam env to build the gate.
    """

    def test_nominal_tree_is_admissible(self):
        """Path graph is the canonical admissible witness."""
        r, b = _counts(_path_graph(4))
        b0, b1 = _betti(_path_graph(4))
        verdict = _gate_verdict(r, b, b0, b1)
        assert verdict == "ADMISSIBLE", f"expected ADMISSIBLE, got {verdict!r}"

    def test_hidden_partition_violates_connectedness(self):
        """
        Hidden partition passes Euler but must be rejected as
        ViolatesConnectedness.  This confirms that the structural
        negation logic is active and distinguishes β₀>1 from β₀=1.
        """
        r, b = _counts(_hidden_partition())
        b0, b1 = _betti(_hidden_partition())
        verdict = _gate_verdict(r, b, b0, b1)
        assert verdict == "VIOLATES_CONNECTEDNESS", (
            f"expected VIOLATES_CONNECTEDNESS, got {verdict!r}. "
            "The OCaml gate accepted a disconnected graph — "
            "Structural Negation logic may be inactive."
        )

    def test_ring_violates_acyclicity(self):
        """4-ring passes Euler but must be rejected as ViolatesAcyclicity."""
        r, b = _counts(_ring_graph(4))
        b0, b1 = _betti(_ring_graph(4))
        verdict = _gate_verdict(r, b, b0, b1)
        assert verdict == "VIOLATES_ACYCLICITY", (
            f"expected VIOLATES_ACYCLICITY, got {verdict!r}"
        )

    def test_triangle_plus_isolated_violates_connectedness(self):
        """
        Triangle + isolated node has β₀=2 AND β₁=1.
        Gate must report ViolatesConnectedness (checked before acyclicity).
        """
        r, b = _counts(_triangle_plus_isolated())
        b0, b1 = _betti(_triangle_plus_isolated())
        verdict = _gate_verdict(r, b, b0, b1)
        assert verdict == "VIOLATES_CONNECTEDNESS", (
            f"expected VIOLATES_CONNECTEDNESS (priority over acyclicity), "
            f"got {verdict!r}"
        )

    def test_euler_forgery_is_rejected(self):
        """
        Direct injection: R_count=5, B_count=3, β₀=1, β₁=0.
        Euler: 0+5 ≠ 3+1 — the gate must reject at the decode stage.
        """
        verdict = _gate_verdict(r_count=5, b_count=3, beta0=1, beta1=0)
        assert verdict == "DECODE_ERROR", (
            f"expected DECODE_ERROR (Euler forgery), got {verdict!r}"
        )

    def test_isolated_forest_violates_connectedness(self):
        """3 isolated vertices (no edges): β₀=3 → ViolatesConnectedness."""
        r, b = _counts(_isolated_forest(3))
        b0, b1 = _betti(_isolated_forest(3))
        verdict = _gate_verdict(r, b, b0, b1)
        assert verdict == "VIOLATES_CONNECTEDNESS", (
            f"expected VIOLATES_CONNECTEDNESS, got {verdict!r}"
        )

    def test_large_admissible_tree(self):
        """Path of 20 vertices is a large valid tree — gate must admit it."""
        r, b = _counts(_path_graph(20))
        b0, b1 = _betti(_path_graph(20))
        verdict = _gate_verdict(r, b, b0, b1)
        assert verdict == "ADMISSIBLE", (
            f"large tree rejected: {verdict!r}"
        )

    def test_negative_counts_rejected(self):
        """Negative counts bypass the Euler check and must fail non-negativity."""
        verdict = _gate_verdict(r_count=-1, b_count=0, beta0=0, beta1=-1)
        assert verdict == "DECODE_ERROR", (
            f"expected DECODE_ERROR (negative counts), got {verdict!r}"
        )
