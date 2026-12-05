from __future__ import annotations

import random

from naniksa.config import Config
from naniksa.filters import OneEuroFilter

CFG = Config()


def _filter() -> OneEuroFilter:
    return OneEuroFilter(CFG.min_cutoff, CFG.beta, CFG.d_cutoff)


def test_one_euro_reduces_random_jitter():
    import statistics

    f = _filter()
    rng = random.Random(42)
    raw, out = [], []
    for i in range(300):  # 10 s at 30 FPS of a still hand with random +-5 px jitter
        noisy = 500 + rng.uniform(-5, 5)
        raw.append(noisy)
        out.append(f(noisy, i / 30))
    assert statistics.pstdev(out[60:]) < 0.4 * statistics.pstdev(raw[60:])


def test_one_euro_reduces_5px_jitter_below_4px_peak_to_peak():
    f = _filter()
    out = [f(500 + (5 if i % 2 else -5), i / 30) for i in range(300)]
    settled = out[60:]
    assert max(settled) - min(settled) < 4


def test_one_euro_follows_a_real_move():
    f = _filter()
    for i in range(30):
        f(100.0, i / 30)
    t = 1.0
    for _ in range(30):  # one second after a jump to 900
        t += 1 / 30
        y = f(900.0, t)
    assert y > 890


def test_one_euro_reset_forgets_history():
    f = _filter()
    f(100.0, 0.0)
    f(100.0, 0.1)
    f.reset()
    assert f(700.0, 0.2) == 700.0


def test_one_euro_ignores_non_increasing_time():
    f = _filter()
    f(100.0, 1.0)
    assert f(900.0, 1.0) == 100.0
