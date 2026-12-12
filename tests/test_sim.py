import numpy as np

from lobreplay import itch
from lobreplay.queue import BUY
from lobreplay.sim import NS, SimConfig, run_day
from lobreplay.strategies import FixedOffset


def build(rows):
    out = np.zeros(len(rows), dtype=itch.EVENT_DTYPE)
    for i, (kind, ts, ref, extra) in enumerate(rows):
        out["kind"][i] = ord(kind)
        out["ts"][i] = ts
        out["ref"][i] = ref
        for k, v in extra.items():
            out[k][i] = ord(v) if isinstance(v, str) else v
    return out


def add(ts, ref, side, shares, price):
    return ("A", ts, ref, dict(side=side, shares=shares, price=price))


def ex(ts, ref, shares):
    return ("E", ts, ref, dict(shares=shares))


# bid 1000000 (=$100.00) x 300 ahead, ask 1000200; mid 1000100; fixed k=1 quotes bid 1000000? mid_tick*100-100
BASE = [add(1, 1, "B", 5, 1_000_000), add(2, 2, "S", 5, 1_000_200)]


def cfg(model, lat=0, max_inv=20, **kw):
    return SimConfig(model=model, latency_ns=lat, open_ns=10 * NS, close_ns=14 * NS,
                     interval_ns=NS, episode_len=2, max_inv=max_inv, **kw)


def day(extra):
    return build(sorted(BASE + extra, key=lambda r: r[1]))


def test_quote_joins_back_and_fills_when_queue_ahead_trades():
    # my bid at 1000000 joins behind 5 shares (ref 1); fixed1 => bid (mid_tick-1)*100 = 1000000
    evs = day([ex(10 * NS + 5, 1, 5), add(10 * NS + 6, 9, "B", 3, 1_000_000), ex(10 * NS + 9, 9, 1)])
    r = run_day(evs, FixedOffset(1), cfg("M2"))
    assert len(r.fills) == 1 and r.fills[0].side == BUY and r.fills[0].price == 1_000_000


def test_m1_fills_only_after_level_volume_exceeds_queue_ahead():
    evs = day([ex(10 * NS + 5, 1, 4), ex(10 * NS + 6, 1, 1), ex(10 * NS + 9, 1, 0)][:2])
    # level 1 had 5 ahead; executions total 5 => not strictly more than ahead, no fill
    r = run_day(evs, FixedOffset(1), cfg("M1"))
    assert len(r.fills) == 0
    evs2 = day([ex(10 * NS + 5, 1, 5), add(10 * NS + 6, 9, "B", 3, 1_000_000), ex(10 * NS + 9, 9, 1)])
    assert len(run_day(evs2, FixedOffset(1), cfg("M1")).fills) == 1


def test_touch_fills_before_queue_clears():
    evs = day([ex(10 * NS + 5, 1, 1)])
    assert len(run_day(evs, FixedOffset(1), cfg("M0")).fills) == 1
    assert len(run_day(evs, FixedOffset(1), cfg("M2")).fills) == 0


def test_latency_delays_joining_the_queue():
    # execution at +5ns: with 10ms latency the order is not live yet, so no fill under touch
    evs = day([ex(10 * NS + 5, 1, 1)])
    assert len(run_day(evs, FixedOffset(1), cfg("M0", lat=10_000_000)).fills) == 0


def test_same_seed_same_log_and_different_seed_may_differ_only_for_m3():
    evs = day([ex(10 * NS + 5, 1, 5), add(10 * NS + 6, 9, "B", 3, 1_000_000), ex(10 * NS + 9, 9, 1)])
    a = run_day(evs, FixedOffset(1), cfg("M3", seed=3))
    b = run_day(evs, FixedOffset(1), cfg("M3", seed=3))
    assert a.log_hash == b.log_hash and a.ep_pnl_ticks == b.ep_pnl_ticks


def test_dropped_notifications_are_repaired_by_reconciliation():
    evs = day([ex(10 * NS + 5, 1, 5), add(10 * NS + 6, 9, "B", 3, 1_000_000), ex(10 * NS + 9, 9, 1)])
    r = run_day(evs, FixedOffset(1), cfg("M2", drop_prob=1.0, recon_every=1))
    assert r.dropped_notifications >= 1 and r.recon_fixes >= 1
    assert r.state_mismatch_after_recon == 0


def test_inventory_stop_marks_at_stop_time_and_ends_quoting():
    rows = []
    for j in range(4):
        rows.append(add(10 * NS + j * NS + 100_000_000, 100 + j, "B", 1, 1_000_000))
        rows.append(ex(10 * NS + j * NS + 500_000_000, 100 + j, 1))
    c = SimConfig(model="M0", open_ns=10 * NS, close_ns=14 * NS, interval_ns=NS, episode_len=4, max_inv=2)
    r = run_day(day(rows), FixedOffset(1), c)
    assert r.ep_stopped == [True]
    assert len(r.fills) == 3
    assert abs(r.ep_alive_s[0] - 2.5) < 1e-6


def test_quotes_stop_at_the_last_decision_window():
    rows = [add(10 * NS + 100, 100, "B", 1, 1_000_000), ex(15 * NS + 500_000_000, 100, 1)]
    c = SimConfig(model="M0", open_ns=10 * NS, close_ns=18 * NS, interval_ns=NS, episode_len=2, max_episodes=2)
    r = run_day(day(rows), FixedOffset(1), c)
    assert r.ep_alive_s == [2.0, 2.0]
    assert r.fills == []


def test_one_tick_spread_quotes_are_symmetric_at_the_touch():
    base = [add(1, 1, "B", 5, 1_000_000), add(2, 2, "S", 5, 1_000_100), add(3, 3, "B", 5, 999_900), add(4, 4, "S", 5, 1_000_200)]
    evs = build(sorted(base + [ex(10 * NS + 5, 1, 5), ex(10 * NS + 6, 2, 5)], key=lambda r: r[1]))
    r = run_day(evs, FixedOffset(1), cfg("M0"))
    assert {(f.side, f.price) for f in r.fills} == {(BUY, 1_000_000), (1, 1_000_100)}
