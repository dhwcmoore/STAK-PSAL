"""
tests/test_fractional_memory.py

Tests for temporal/fractional_memory.py.
Validates kernel weights, output bounds, recency ordering, gamma sensitivity,
and edge cases as specified in the semantic contract.
"""

import sys
import pytest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src" / "python" / "structura_sentinel")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from temporal.fractional_memory import (
    fractional_memory,
    fractional_memory_with_current,
    _kernel_weight,
)

GAMMA = 0.7
EPS = 1e-6


# ---------------------------------------------------------------------------
# A. Kernel weights decrease with time lag
# ---------------------------------------------------------------------------

def test_kernel_weights_decrease_with_lag():
    """Recency is respected: K(1) > K(2) > K(3)."""
    w0 = _kernel_weight(1, GAMMA)
    w1 = _kernel_weight(2, GAMMA)
    w2 = _kernel_weight(3, GAMMA)
    assert w0 > w1 > w2


def test_kernel_weight_positive():
    for delta in range(1, 20):
        assert _kernel_weight(delta, GAMMA) > 0


@pytest.mark.parametrize("gamma", [0.3, 0.5, 0.7, 1.0, 1.2])
def test_kernel_monotone_for_various_gamma(gamma):
    weights = [_kernel_weight(dt, gamma) for dt in range(1, 10)]
    for i in range(len(weights) - 1):
        assert weights[i] > weights[i + 1], (
            f"gamma={gamma}: weight not monotone at index {i}"
        )


# ---------------------------------------------------------------------------
# B. Output remains bounded
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("series", [
    [0.1, 0.2, 0.9, 0.4],
    [0.0, 0.0, 0.0],
    [1.0, 1.0, 1.0],
    [0.5],
    [],
])
def test_output_bounded_zero_to_one(series):
    result = fractional_memory(series, gamma=GAMMA)
    assert 0.0 <= result <= 1.0, f"series={series}: result={result} out of [0,1]"


def test_output_is_finite():
    for length in [1, 5, 50, 200]:
        series = [0.5] * length
        r = fractional_memory(series, gamma=GAMMA)
        assert r == r           # not NaN
        assert r != float('inf')


# ---------------------------------------------------------------------------
# C. Recent spikes matter more than older spikes
# ---------------------------------------------------------------------------

def test_recent_spike_dominates_old_spike():
    """
    Series A: spike at beginning (oldest), low thereafter
    Series B: low until end, spike at end (most recent)
    B should produce higher output than A.
    """
    n = 8
    # A: [0.9, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1]
    series_a = [0.9] + [0.1] * (n - 1)
    # B: [0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.9]
    series_b = [0.1] * (n - 1) + [0.9]

    mem_a = fractional_memory(series_a, gamma=GAMMA)
    mem_b = fractional_memory(series_b, gamma=GAMMA)

    assert mem_b > mem_a, (
        f"Recent spike (mem_b={mem_b:.4f}) should dominate old spike (mem_a={mem_a:.4f})"
    )


def test_uniform_series_returns_uniform_value():
    """All equal → output equals that value."""
    for v in [0.0, 0.3, 0.7, 1.0]:
        r = fractional_memory([v] * 10, gamma=GAMMA)
        assert abs(r - v) < 1e-9, f"Uniform {v}: got {r}"


# ---------------------------------------------------------------------------
# D. Empty and singleton history
# ---------------------------------------------------------------------------

def test_empty_history_returns_default():
    assert fractional_memory([], gamma=GAMMA, default=1.0) == 1.0
    assert fractional_memory([], gamma=GAMMA, default=0.5) == 0.5


def test_singleton_returns_that_value():
    for v in [0.0, 0.25, 0.75, 1.0]:
        r = fractional_memory([v], gamma=GAMMA)
        assert abs(r - v) < 1e-9, f"Singleton {v}: got {r}"


# ---------------------------------------------------------------------------
# E. Gamma sensitivity
# ---------------------------------------------------------------------------

def test_higher_gamma_gives_more_weight_to_recent():
    """
    Higher gamma → more weight on recent values.
    If the most recent value is high and older values are low,
    a higher gamma should produce a higher output.
    """
    series = [0.1, 0.1, 0.1, 0.9]   # spike at end (most recent)
    mem_low  = fractional_memory(series, gamma=0.3)
    mem_mid  = fractional_memory(series, gamma=0.7)
    mem_high = fractional_memory(series, gamma=1.2)

    assert mem_low < mem_mid < mem_high, (
        f"Expected ascending with gamma: {mem_low:.4f} < {mem_mid:.4f} < {mem_high:.4f}"
    )


def test_lower_gamma_gives_more_weight_to_history():
    """
    Lower gamma → more uniform memory.
    A sustained low series should have more pull under low gamma.
    """
    series = [0.1, 0.1, 0.1, 0.9]
    mem_low  = fractional_memory(series, gamma=0.1)
    mem_high = fractional_memory(series, gamma=1.5)
    # With low gamma, older low values pull down more
    assert mem_low < mem_high


# ---------------------------------------------------------------------------
# F. fractional_memory_with_current
# ---------------------------------------------------------------------------

def test_with_current_appends_correctly():
    """Appending current to history and calling fm should match manual concat."""
    history = [0.3, 0.5, 0.6]
    current = 0.9
    result = fractional_memory_with_current(history, current, gamma=GAMMA)
    expected = fractional_memory(history + [current], gamma=GAMMA)
    assert abs(result - expected) < 1e-12


def test_with_current_does_not_mutate_history():
    history = [0.3, 0.5, 0.6]
    original = list(history)
    fractional_memory_with_current(history, 0.9, gamma=GAMMA)
    assert history == original, "fractional_memory_with_current must not mutate history"


def test_with_current_empty_history():
    r = fractional_memory_with_current([], 0.7, gamma=GAMMA)
    assert abs(r - 0.7) < 1e-9, "With empty history, result should equal current"


# ---------------------------------------------------------------------------
# G. Output within convex hull of inputs
# ---------------------------------------------------------------------------

def test_output_within_input_range():
    """Output must be between min and max of the input series."""
    import random
    random.seed(42)
    for _ in range(50):
        n = random.randint(2, 20)
        series = [random.random() for _ in range(n)]
        r = fractional_memory(series, gamma=GAMMA)
        assert min(series) <= r <= max(series), (
            f"Output {r:.4f} outside input range [{min(series):.4f}, {max(series):.4f}]"
        )
