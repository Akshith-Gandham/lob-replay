import argparse, json, os, sys, time
import numpy as np
from lobreplay.refbook import RefBook, BUY, SELL
from lobreplay.sim import SimConfig, run_day
from lobreplay.strategies import AvellanedaStoikov, FixedOffset, InventorySkew, PPOPolicy
from lobreplay.manifest import manifest, data_sha256

ap = argparse.ArgumentParser()
ap.add_argument("--day", required=True)
ap.add_argument("--symbol", required=True)
ap.add_argument("--jobs", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--events", default="data/events")
ap.add_argument("--ppo", default="../rl-market-maker/models/ppo_mm_final")
ap.add_argument("--max_episodes", type=int, default=0)
a = ap.parse_args()
t_start = time.time()
OPEN, CLOSE, NS = 34_200 * 10**9, 57_600 * 10**9, 10**9
GRID = NS // 10

meta = json.load(open(f"{a.events}/{a.day}.json"))
ev = np.load(f"{a.events}/{a.day}.npy")
ev = ev[ev["loc"] == meta["locates"][a.symbol]]


def mid_grid(ev):
    ref = RefBook()
    n = (CLOSE - OPEN) // GRID
    out = np.full(n + 1, np.nan)
    nxt, j = OPEN, 0
    ts_l, k_l, r_l, r2_l, sh_l, px_l, sd_l = (ev[c].tolist() for c in ("ts", "kind", "ref", "ref2", "shares", "price", "side"))
    for i in range(len(ts_l)):
        ts, k, r = ts_l[i], k_l[i], r_l[i]
        while ts >= nxt and j <= n:
            b, s = ref.best()
            if b is not None and s is not None:
                out[j] = (b + s) / 2.0
            nxt += GRID
            j += 1
        if ts >= CLOSE:
            break
        if k in (65, 70):
            ref.add(r, BUY if sd_l[i] == 66 else SELL, px_l[i], sh_l[i])
        elif k in (69, 67, 88):
            ref.reduce(r, sh_l[i])
        elif k == 68:
            ref.delete(r)
        elif k == 85:
            ref.replace(r, r2_l[i], sh_l[i], px_l[i])
    last = np.nan
    for j in range(len(out)):
        if np.isnan(out[j]):
            out[j] = last
        else:
            last = out[j]
    return out


grid = mid_grid(ev)
_ppo = {}


def make(spec):
    p = spec.split(":")
    if p[0] == "ppo":
        if "ppo" not in _ppo:
            import torch
            torch.set_num_threads(1)
            _ppo["ppo"] = PPOPolicy(a.ppo)
        return _ppo["ppo"]
    if p[0] == "as":
        return AvellanedaStoikov(float(p[1]), float(p[2]), float(p[3]), name=spec)
    if p[0] == "skew":
        return InventorySkew(int(p[1]), float(p[2]))
    if p[0] == "fixed":
        return FixedOffset(int(p[1]))
    raise ValueError(spec)


def mid_at(ts):
    j = min(max(int((ts - OPEN) // GRID), 0), len(grid) - 1)
    return grid[j]


def summarize(res):
    fills = res.fills
    n = len(fills)
    sc, a1, a10, a60 = [], [], [], []
    for f in fills:
        sgn = 1.0 if f.side == BUY else -1.0
        sc.append(sgn * (f.mid - f.price) / 100.0)
        for h, lst in ((1, a1), (10, a10), (60, a60)):
            m2 = mid_at(min(f.ts + h * NS, CLOSE - 1))
            lst.append(sgn * (m2 - f.mid) / 100.0)
    def mean(x):
        return float(np.nanmean(x)) if len(x) else float("nan")
    ep = np.array(res.ep_pnl_ticks)
    return dict(n_fills=n, n_buy=sum(1 for f in fills if f.side == BUY), episodes=len(ep), ep_pnl=ep.tolist(),
                ep_fills=res.ep_fills, ep_inv_end=res.ep_inv_end, ep_stopped=res.ep_stopped, ep_alive=res.ep_alive_s,
                spread_capture=mean(sc), as1=mean(a1), as10=mean(a10), as60=mean(a60),
                rejected=res.rejected_quotes, quotes=res.quotes_sent, cancels=res.cancels,
                log_hash=res.log_hash, ep_ratio=(float(ep.mean() / ep.std(ddof=1)) if len(ep) > 1 and ep.std(ddof=1) > 0 else float("nan")))


jobs = [l.split() for l in open(a.jobs) if l.strip()]
results = []
for j, (spec, model, lat, seed) in enumerate(jobs):
    t0 = time.time()
    cfg = SimConfig(model=model, latency_ns=int(lat), seed=int(seed), max_episodes=a.max_episodes)
    r = summarize(run_day(ev, make(spec), cfg))
    r.update(strategy=spec, model=model, latency_ns=int(lat), seed=int(seed), wall_s=round(time.time() - t0, 1))
    results.append(r)
    print(a.day, a.symbol, spec, model, lat, seed, r["n_fills"], round(float(np.mean(r["ep_pnl"])), 2), r["wall_s"], flush=True)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump({"metrics": {"day": a.day, "symbol": a.symbol, "runs": results},
               "manifest": manifest(f"stage2_{a.day}_{a.symbol}", vars(a), {a.day: data_sha256(a.day)}, sorted({int(x[3]) for x in jobs}), time.time() - t_start)},
              open(a.out, "w"))
