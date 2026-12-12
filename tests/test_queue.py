import random

import numpy as np
from scipy import stats

from lobreplay.queue import BUY, SELL, Tracker


def mk(model, ahead_sizes=(1, 1, 1), behind=5, seed=0, side=BUY, price=100):
    refs = {i + 1: s for i, s in enumerate(ahead_sizes)}
    return Tracker(model, side, price, dict(refs), behind, random.Random(seed))


def feed_execs(t, n, vol=1, ref_start=100, level_empty_at=None):
    for i in range(n):
        if t.on_exec(ref_start + i, t.side, t.price, vol, level_empty_at == i):
            return i + 1
    return None


def test_unit_execs_fill_on_the_a_plus_one_th():
    for model in ("M1", "M3"):
        t = mk(model)
        assert feed_execs(t, 10) == 4
    t = mk("M2")
    # first three executions hit the refs ahead, the fourth hits a ref behind me
    got = None
    for i, ref in enumerate([1, 2, 3, 50]):
        if t.on_exec(ref, BUY, 100, 1, False):
            got = i + 1
    assert got == 4


def test_m2_ignores_non_head_execution_while_ahead_remains():
    t = mk("M2")
    assert t.on_exec(50, BUY, 100, 1, False) is False
    assert t.ahead == 3


def test_m2_cancel_ahead_advances_cancel_behind_does_not():
    t = mk("M2")
    t.on_remove(2, BUY, 100, 1)
    assert t.ahead == 2
    t.on_remove(77, BUY, 100, 4)
    assert t.ahead == 2
    t.on_exec(1, BUY, 100, 1, False)
    t.on_exec(3, BUY, 100, 1, False)
    assert t.on_exec(99, BUY, 100, 1, False) is True


def test_m1_ignores_cancels():
    t = mk("M1")
    t.on_remove(1, BUY, 100, 1)
    assert feed_execs(t, 10) == 4


def test_m3_all_ahead_cancels_advance_deterministically():
    t = mk("M3", behind=0)
    t.on_remove(0, BUY, 100, 2)
    assert t.ahead == 1


def test_m0_touch_bid_fills_on_any_execution_at_or_below_price():
    t = mk("M0", price=100)
    assert t.on_exec(5, BUY, 101, 1, False) is False
    assert t.on_exec(5, BUY, 100, 1, False) is True
    assert mk("M0", price=100).on_exec(5, BUY, 99, 1, False) is True
    assert mk("M0", price=100).on_exec(5, SELL, 90, 1, False) is False


def test_m0_touch_ask_fills_at_or_above():
    t = mk("M0", side=SELL, price=100)
    assert t.on_exec(5, SELL, 99, 1, False) is False
    assert t.on_exec(5, SELL, 101, 1, False) is True


def test_m4_fills_only_on_trade_through():
    t = mk("M4")
    assert t.on_exec(1, BUY, 100, 3, True) is False
    assert t.on_exec(60, BUY, 100, 1, True) is False
    assert t.on_exec(61, BUY, 99, 1, False) is True


def test_through_trade_fills_every_model_but_other_side_does_not():
    for model in ("M0", "M1", "M2", "M3", "M4"):
        assert mk(model).on_exec(70, BUY, 99, 1, False) is True
        assert mk(model).on_exec(70, SELL, 120, 1, False) is False
    for model in ("M1", "M2", "M3", "M4"):
        assert mk(model, side=SELL, price=100).on_exec(70, SELL, 101, 1, False) is True


def test_poisson_fill_time_is_gamma_for_m1_m2_m3():
    lam, a = 2.0, 4
    for model in ("M1", "M2", "M3"):
        rng = random.Random(7)
        times = []
        for _ in range(600):
            t = mk(model, ahead_sizes=[1] * a, behind=10, seed=1)
            clock = 0.0
            for i in range(50):
                clock += rng.expovariate(lam)
                ref = i + 1 if (model == "M2" and i < a) else 1000 + i
                if t.on_exec(ref, BUY, 100, 1, False):
                    times.append(clock)
                    break
        p = stats.kstest(np.array(times), "gamma", args=(a + 1, 0, 1 / lam)).pvalue
        assert p > 0.01, (model, p)
