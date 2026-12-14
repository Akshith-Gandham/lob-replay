import argparse, json, os, sys, time
import numpy as np
import types
pkg = types.ModuleType("executiontca")
pkg.__path__ = [os.path.abspath("../execution-tca/src/executiontca")]
sys.modules["executiontca"] = pkg
from executiontca.execution import ac_optimal_trajectory
from executiontca.impact import ACParams
from lobreplay.refbook import RefBook, BUY, SELL
from lobreplay.manifest import manifest, data_sha256

ap = argparse.ArgumentParser()
ap.add_argument("--day", required=True)
ap.add_argument("--symbol", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--events", default="data/events")
ap.add_argument("--notional", type=float, default=200_000.0)
a = ap.parse_args()
t0 = time.time()
NS = 10**9
T, N, DT = 1800, 30, 60
KAPPAS = [0, 1, 2, 4]
STARTS = [(36_000 + 1800 * i) * NS for i in range(11)]
meta = json.load(open(f"{a.events}/{a.day}.json"))
ev = np.load(f"{a.events}/{a.day}.npy")
ev = ev[ev["loc"] == meta["locates"][a.symbol]]
ts_l, k_l, r_l, r2_l, sh_l, px_l, sd_l = (ev[c].tolist() for c in ("ts", "kind", "ref", "ref2", "shares", "price", "side"))

params = ACParams(gamma=0.0, eta=1.0, sigma=1.0, T=float(T), N=N)


def schedule(X, kt):
    if kt == 0:
        v = np.full(N, X / N)
    else:
        v = ac_optimal_trajectory(X, params, (kt / T) ** 2)
    cum = np.round(np.cumsum(v)).astype(int)
    cum[-1] = X
    return np.diff(np.concatenate([[0], cum]))


events = []
for si, s in enumerate(STARTS):
    for j in range(N):
        events.append((s + j * DT * NS, si, j))
events.sort()
state = {}
ref = RefBook()
runs = {}
ei = 0
n_ev = len(ts_l)
for (tt, si, j) in events:
    while ei < n_ev and ts_l[ei] < tt:
        k, r = k_l[ei], r_l[ei]
        if k in (65, 70):
            ref.add(r, BUY if sd_l[ei] == 66 else SELL, px_l[ei], sh_l[ei])
        elif k in (69, 67, 88):
            ref.reduce(r, sh_l[ei])
        elif k == 68:
            ref.delete(r)
        elif k == 85:
            ref.replace(r, r2_l[ei], sh_l[ei], px_l[ei])
        ei += 1
    bids, asks = ref.top(10)
    if not bids or not asks:
        mid = None
    else:
        mid = (bids[0][0] + asks[0][0]) / 2.0
    if j == 0:
        if mid is None:
            state[si] = None
            continue
        X = int(round(a.notional / (mid / 1e4)))
        state[si] = dict(mid0=mid, X=X, sched={kt: schedule(X, kt) for kt in KAPPAS}, carry={kt: 0 for kt in KAPPAS},
                         filled={kt: 0 for kt in KAPPAS}, cost={kt: 0.0 for kt in KAPPAS}, slices={kt: [] for kt in KAPPAS})
    st = state.get(si)
    if st is None or mid is None:
        continue
    for kt in KAPPAS:
        want = int(st["sched"][kt][j]) + st["carry"][kt]
        got, cost = 0, 0.0
        for p, tot, cnt in asks:
            if got >= want:
                break
            q = min(want - got, tot)
            got += q
            cost += q * p
        st["carry"][kt] = want - got
        st["filled"][kt] += got
        st["cost"][kt] += cost
        if got:
            st["slices"][kt].append((int(st["sched"][kt][j]), got, cost / got - mid))
out_runs = []
for si, st in state.items():
    if st is None:
        continue
    rec = dict(start_s=STARTS[si] // NS, mid0=st["mid0"], X=st["X"], by_kappa={})
    for kt in KAPPAS:
        f = st["filled"][kt]
        rec["by_kappa"][str(kt)] = dict(
            filled=f, completion=f / st["X"],
            shortfall_bps=((st["cost"][kt] / f - st["mid0"]) / st["mid0"] * 1e4) if f else None,
            cost_usd=(st["cost"][kt] - f * st["mid0"]) / 1e4,
            sum_v2=float(np.sum(st["sched"][kt].astype(float) ** 2)),
            slices=[(int(v), int(g), float(s_)) for v, g, s_ in st["slices"][kt]])
    out_runs.append(rec)
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
man = manifest(f"ac_{a.day}_{a.symbol}", vars(a), {a.day: data_sha256(a.day)}, [], time.time() - t0)
json.dump({"metrics": dict(day=a.day, symbol=a.symbol, runs=out_runs), "manifest": man}, open(a.out, "w"))
print(a.day, a.symbol, len(out_runs), round(time.time() - t0, 1))
