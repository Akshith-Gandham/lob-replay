import argparse, json, time
import numpy as np
from lobsim.engine import _book as cy
from lobsim.engine import reference as py
from lobreplay.adapter import EngineBook
from lobreplay.refbook import RefBook, BUY, SELL
from lobreplay.manifest import manifest

ap = argparse.ArgumentParser()
ap.add_argument("--days", default="07302019,12302019")
ap.add_argument("--symbols", default="AAPL,MSFT,INTC,AMZN,GOOGL")
ap.add_argument("--out", default="results/latency.json")
ap.add_argument("--events", default="data/events")
a = ap.parse_args()
t0 = time.time()
OPEN, CLOSE = 34_200 * 10**9, 57_600 * 10**9
BLOCK = 10_000
EDGES = np.unique(np.round(np.geomspace(50, 5e7, 1600))).astype(np.int64)
clock = time.perf_counter_ns


def timer_overhead():
    f = lambda: None
    xs = np.empty(200_000, dtype=np.int64)
    for i in range(len(xs)):
        s = clock()
        f()
        xs[i] = clock() - s
    return xs


ov = timer_overhead()
blocks = {"cy": [], "py": []}
kinds_total = {}
for day in a.days.split(","):
    meta = json.load(open(f"{a.events}/{day}.json"))
    ev_all = np.load(f"{a.events}/{day}.npy")
    for sym in a.symbols.split(","):
        ev = ev_all[ev_all["loc"] == meta["locates"][sym]]
        ts_l, k_l, r_l, r2_l, sh_l, px_l, sd_l = (ev[c].tolist() for c in ("ts", "kind", "ref", "ref2", "shares", "price", "side"))
        ref = RefBook()
        books = {"cy": EngineBook(cy, "cy"), "py": EngineBook(py, "py")}
        seeded = False
        buf = {"cy": [], "py": []}
        for i in range(len(ts_l)):
            ts, k, r = ts_l[i], k_l[i], r_l[i]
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
            else:
                continue
            if ts < OPEN:
                continue
            if not seeded:
                for b in books.values():
                    b.reseed(ref)
                seeded = True
                continue
            for name, b in books.items():
                s = clock()
                if k in (65, 70):
                    b.add(r, BUY if sd_l[i] == 66 else SELL, px_l[i], sh_l[i], ts)
                elif k in (69, 67):
                    b.execute(r, sh_l[i], ts)
                elif k == 88:
                    b.reduce(r, sh_l[i])
                elif k == 68:
                    b.delete(r)
                else:
                    b.replace(r, r2_l[i], sh_l[i], px_l[i], ts)
                buf[name].append(clock() - s)
            kinds_total[chr(k)] = kinds_total.get(chr(k), 0) + 1
            for name in buf:
                if len(buf[name]) == BLOCK:
                    h, _ = np.histogram(buf[name], bins=EDGES)
                    blocks[name].append(h)
                    buf[name] = []
        print(day, sym, len(ts_l), round(time.time() - t0), flush=True)


def pct(h, q):
    c = np.cumsum(h)
    return float(EDGES[1:][np.searchsorted(c, q / 100 * c[-1])])


rng = np.random.default_rng(0)
res = {}
for name in ("cy", "py"):
    H = np.array(blocks[name])
    tot = H.sum(0)
    res[name] = {}
    for q in (50, 95, 99, 99.9):
        reps = []
        for _ in range(1000):
            idx = rng.integers(0, len(H), len(H))
            reps.append(pct(H[idx].sum(0), q))
        res[name][str(q)] = [pct(tot, q), float(np.quantile(reps, .025)), float(np.quantile(reps, .975))]
    res[name]["messages"] = int(tot.sum())
    res[name]["blocks"] = len(H)
ratio = {}
H = {n: np.array(blocks[n]) for n in blocks}
nb = min(len(H["cy"]), len(H["py"]))
for q in (50, 99.9):
    reps = []
    for _ in range(1000):
        idx = rng.integers(0, nb, nb)
        reps.append(pct(H["py"][idx].sum(0), q) / pct(H["cy"][idx].sum(0), q))
    ratio[f"py_over_cy_p{q}"] = [pct(H["py"].sum(0), q) / pct(H["cy"].sum(0), q), float(np.quantile(reps, .025)), float(np.quantile(reps, .975))]
for n in ("cy", "py"):
    ratio[f"{n}_p999_over_p50"] = res[n]["99.9"][0] / res[n]["50"][0]
out = dict(percentiles_ns=res, ratios=ratio, timer_overhead_ns={"p50": float(np.percentile(ov, 50)), "p99": float(np.percentile(ov, 99)), "min": float(ov.min())},
           kinds=kinds_total, days=a.days, symbols=a.symbols, histogram_edges="geometric 50 ns to 5e7 ns, 1600 bins; percentile = bin upper edge")
json.dump(dict(metrics=out, manifest=manifest("latency", vars(a), {}, [0], time.time() - t0)), open(a.out, "w"), indent=1)
print(json.dumps(out, indent=1))
