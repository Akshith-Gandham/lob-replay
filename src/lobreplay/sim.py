"""Single-threaded, seeded replay of one ticker-day with a quoting strategy and a queue model."""

from __future__ import annotations

import hashlib
import random
from collections import deque
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from lobreplay.itch import Events
from lobreplay.queue import BUY, SELL, Tracker
from lobreplay.refbook import RefBook
from lobreplay.strategies import Strategy

NS = 1_000_000_000
OPEN_NS = 34_200 * NS
CLOSE_NS = 57_600 * NS
TICK = 100
K_A, K_F, K_E, K_C, K_X, K_D, K_U = (ord(c) for c in "AFECXDU")


@dataclass
class SimConfig:
    """Replay settings. Latency applies to order entry, cancels and fill notifications alike."""

    model: str
    latency_ns: int = 0
    seed: int = 0
    interval_ns: int = NS
    episode_len: int = 1000
    max_inv: int = 20
    open_ns: int = OPEN_NS
    close_ns: int = CLOSE_NS
    drop_prob: float = 0.0
    recon_every: int = 0
    max_episodes: int = 0


@dataclass
class Fill:
    """One virtual fill: time, side, price, mid just before the fill, and its episode."""

    ts: int
    side: int
    price: int
    mid: float
    episode: int


@dataclass
class DayResult:
    """Per-episode outcomes, every fill, counters and a hash of the event log."""

    cfg: SimConfig
    ep_pnl_ticks: list[float] = field(default_factory=list)
    ep_inv_end: list[int] = field(default_factory=list)
    ep_fills: list[int] = field(default_factory=list)
    ep_stopped: list[bool] = field(default_factory=list)
    ep_alive_s: list[float] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    rejected_quotes: int = 0
    quotes_sent: int = 0
    cancels: int = 0
    dropped_notifications: int = 0
    recon_fixes: int = 0
    recon_checks: int = 0
    state_mismatch_after_recon: int = 0
    log_hash: str = ""


@dataclass
class _Timer:
    at: int
    kind: str
    side: int
    price: int


def _mid(ref: RefBook) -> float | None:
    b, a = ref.best()
    if b is None or a is None:
        return None
    return (b + a) / 2.0


def run_day(ev: Events, strat: Strategy, cfg: SimConfig) -> DayResult:
    """Replay `ev` (one ticker, file order) and quote with `strat` under `cfg`."""
    res = DayResult(cfg)
    rng = random.Random(cfg.seed)
    fault_rng = random.Random(cfg.seed + 1)
    h = hashlib.sha256()
    ref = RefBook()
    ts_l = ev["ts"].tolist()
    kind_l = ev["kind"].tolist()
    ref_l = ev["ref"].tolist()
    ref2_l = ev["ref2"].tolist()
    sh_l = ev["shares"].tolist()
    px_l = ev["price"].tolist()
    side_l = ev["side"].tolist()
    lat = cfg.latency_ns
    ep_len = cfg.episode_len
    n_dec = int((cfg.close_ns - cfg.open_ns) // cfg.interval_ns)
    n_ep = n_dec // ep_len
    if cfg.max_episodes:
        n_ep = min(n_ep, cfg.max_episodes)
    n_dec = n_ep * ep_len
    end_ns = cfg.open_ns + n_dec * cfg.interval_ns
    k = 0
    next_dec = cfg.open_ns
    timers: deque[_Timer] = deque()
    trackers: list[list[Tracker]] = [[], []]
    quote: list[int | None] = [None, None]
    pending: list[int | None] = [None, None]
    inv = 0
    believed = 0
    cash = 0.0
    ep = -1
    stopped = False
    stop_pnl = 0.0
    stop_at = 0
    ep_start = 0
    ep_fill_n = 0
    prev_mid: float | None = None
    last_sign = 0
    last_spread = 2 * 0.01

    def make_obs() -> npt.NDArray[np.float32]:
        m = _mid(ref)
        dm = 0.0 if (m is None or prev_mid is None) else (m - prev_mid) / (TICK * 100)
        return np.array(
            [dm, float(last_sign), believed / cfg.max_inv, 1.0 - (k % ep_len) / ep_len, last_spread],
            dtype=np.float32,
        )

    def close_episode(at: int) -> None:
        nonlocal inv, cash, believed
        m = _mid(ref)
        mark = m if m is not None else 0.0
        if stopped:
            res.ep_pnl_ticks.append(stop_pnl)
            res.ep_alive_s.append((stop_at - ep_start) / NS)
        else:
            res.ep_pnl_ticks.append((cash + inv * mark) / TICK)
            res.ep_alive_s.append((at - ep_start) / NS)
        res.ep_inv_end.append(inv)
        res.ep_fills.append(ep_fill_n)
        res.ep_stopped.append(stopped)
        for s in (BUY, SELL):
            trackers[s].clear()
            quote[s] = None
            pending[s] = None
        timers.clear()
        inv = 0
        believed = 0
        cash = 0.0
        h.update(f"E{ep}:{at}".encode())

    def go_live(t: _Timer) -> None:
        s, p = t.side, t.price
        pending[s] = None
        b, a = ref.best()
        if (s == BUY and a is not None and p >= a) or (s == SELL and b is not None and p <= b):
            res.rejected_quotes += 1
            quote[s] = None
            return
        members = ref.members[s].get(p)
        if cfg.model == "M2":
            ahead = dict(members) if members else {}
        else:
            ahead = {-1: ref.level_total(s, p)}
        trackers[s].append(Tracker(cfg.model, s, p, ahead, 0, rng))
        quote[s] = p
        h.update(f"L{t.at}:{s}:{p}".encode())

    def process_timer(t: _Timer) -> None:
        nonlocal believed
        if t.kind == "live":
            go_live(t)
        elif t.kind == "cancel":
            trackers[t.side][:] = [x for x in trackers[t.side] if x.price != t.price]
            res.cancels += 1
            h.update(f"C{t.at}:{t.side}:{t.price}".encode())
        elif t.kind == "notify":
            if fault_rng.random() < cfg.drop_prob:
                res.dropped_notifications += 1
            else:
                believed += 1 if t.side == BUY else -1

    def decide(at: int) -> None:
        nonlocal k, ep, stopped, ep_fill_n, prev_mid, last_sign, last_spread, believed, ep_start
        if k % ep_len == 0:
            if ep >= 0:
                close_episode(at)
            ep += 1
            ep_start = at
            stopped = False
            ep_fill_n = 0
            last_spread = 2 * 0.01
            last_sign = 0
            prev_mid = _mid(ref)
        if cfg.recon_every and k % cfg.recon_every == 0:
            res.recon_checks += 1
            if believed != inv:
                res.recon_fixes += 1
            believed = inv
            if believed != inv:
                res.state_mismatch_after_recon += 1
        m = _mid(ref)
        if not stopped and m is not None:
            bo, ao = strat.act(make_obs())
            last_spread = (bo + ao) * 0.01
            mid_ticks = m / TICK
            want = ((BUY, int(np.ceil(mid_ticks - bo - 1e-9)) * TICK), (SELL, int(np.floor(mid_ticks + ao + 1e-9)) * TICK))
            for s, p in want:
                if quote[s] == p or pending[s] == p:
                    continue
                if quote[s] is not None:
                    timers.append(_Timer(at + lat, "cancel", s, int(quote[s] or 0)))
                    quote[s] = None
                pending[s] = p
                res.quotes_sent += 1
                timers.append(_Timer(at + lat, "live", s, p))
        if m is not None:
            prev_mid = m
        last_sign = 0
        k += 1

    def handle_fill(side: int, price: int, ts: int, mid_before: float) -> None:
        nonlocal inv, cash, ep_fill_n, stopped, stop_pnl, stop_at
        inv += 1 if side == BUY else -1
        cash += -price if side == BUY else price
        ep_fill_n += 1
        res.fills.append(Fill(ts, side, price, mid_before, ep))
        quote[side] = None
        timers.append(_Timer(ts + lat, "notify", side, price))
        h.update(f"F{ts}:{side}:{price}".encode())
        if not stopped and abs(inv) > cfg.max_inv:
            stopped = True
            stop_at = ts
            stop_pnl = (cash + inv * mid_before) / TICK
            for s in (BUY, SELL):
                trackers[s].clear()
                quote[s] = None
                pending[s] = None
            timers.clear()
            h.update(f"S{ts}".encode())

    n = len(ts_l)
    i = 0
    done = False
    while i < n and not done:
        ts = ts_l[i]
        if ts >= end_ns:
            break
        while True:
            t_timer = timers[0].at if timers else None
            t_dec = next_dec if (ts >= cfg.open_ns and k < n_dec) else None
            if t_timer is not None and (t_dec is None or t_timer <= t_dec) and t_timer <= ts:
                process_timer(timers.popleft())
            elif t_dec is not None and t_dec <= ts:
                decide(t_dec)
                next_dec += cfg.interval_ns
            else:
                break
        kd = kind_l[i]
        r = ref_l[i]
        if kd == K_A or kd == K_F:
            s = BUY if side_l[i] == ord("B") else SELL
            ref.add(r, s, px_l[i], sh_l[i])
            for tr in trackers[s]:
                tr.on_add(s, px_l[i], sh_l[i])
        else:
            o = ref.orders.get(r)
            if o is not None:
                os_, op_ = o.side, o.price
                mid_before = _mid(ref)
                if kd == K_E or kd == K_C:
                    vol = sh_l[i]
                    ref.reduce(r, vol)
                    if mid_before is not None and ts >= cfg.open_ns:
                        last_sign = 1 if os_ == SELL else -1
                    empty = op_ not in ref.totals[os_]
                    for s in (BUY, SELL):
                        if not trackers[s]:
                            continue
                        hit = [tr for tr in trackers[s] if tr.on_exec(r, os_, op_, vol, empty)]
                        if hit and mid_before is not None:
                            tr = hit[0]
                            trackers[s].remove(tr)
                            handle_fill(s, tr.price, ts, mid_before)
                else:
                    amount = o.shares if kd in (K_D, K_U) else sh_l[i]
                    if kd == K_X:
                        ref.reduce(r, sh_l[i])
                    elif kd == K_D:
                        ref.delete(r)
                    else:
                        ref.replace(r, ref2_l[i], sh_l[i], px_l[i])
                    for s in (BUY, SELL):
                        for tr in trackers[s]:
                            tr.on_remove(r, os_, op_, min(amount, amount))
                            if kd == K_U:
                                tr.on_add(os_, px_l[i], sh_l[i])
            else:
                ref.unknown_ref += 1
        i += 1
    while True:
        t_timer = timers[0].at if timers else None
        t_dec = next_dec if k < n_dec else None
        if t_timer is not None and t_timer < end_ns and (t_dec is None or t_timer <= t_dec):
            process_timer(timers.popleft())
        elif t_dec is not None and t_dec < end_ns:
            decide(t_dec)
            next_dec += cfg.interval_ns
        else:
            break
    if ep >= 0 and len(res.ep_pnl_ticks) <= ep:
        close_episode(end_ns)
    res.log_hash = h.hexdigest()
    return res
