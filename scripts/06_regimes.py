import argparse, json, os, time
import numpy as np
from lobreplay.refbook import RefBook, BUY, SELL
from lobreplay.manifest import manifest, data_sha256

ap = argparse.ArgumentParser()
ap.add_argument("--day", required=True)
ap.add_argument("--symbol", required=True)
ap.add_argument("--events", default="data/events")
ap.add_argument("--out", required=True)
a = ap.parse_args()
t0 = time.time()
meta = json.load(open(f"{a.events}/{a.day}.json"))
ev = np.load(f"{a.events}/{a.day}.npy")
ev = ev[ev["loc"] == meta["locates"][a.symbol]]
OPEN, CLOSE, NS = 34_200 * 10**9, 57_600 * 10**9, 10**9
ref = RefBook()
spreads, mids = [], []
nxt = OPEN
ts_l, k_l, r_l, r2_l, sh_l, px_l, sd_l = (ev[c].tolist() for c in ("ts", "kind", "ref", "ref2", "shares", "price", "side"))
for i in range(len(ts_l)):
    ts, k, r = ts_l[i], k_l[i], r_l[i]
    if ts >= CLOSE:
        break
    while ts >= nxt and nxt < CLOSE:
        b, s = ref.best()
        if b is not None and s is not None:
            spreads.append((s - b) / 100.0)
            mids.append((s + b) / 2.0 / 10000.0)
        nxt += NS
    if k in (65, 70):
        ref.add(r, BUY if sd_l[i] == 66 else SELL, px_l[i], sh_l[i])
    elif k in (69, 67, 88):
        ref.reduce(r, sh_l[i])
    elif k == 68:
        ref.delete(r)
    elif k == 85:
        ref.replace(r, r2_l[i], sh_l[i], px_l[i])
sp, mi = np.array(spreads), np.array(mids)
dm = np.diff(mi)
m = dict(day=a.day, symbol=a.symbol, secs=int(len(sp)), median_spread_ticks=float(np.median(sp)), mean_spread_ticks=float(sp.mean()),
         mean_mid=float(mi.mean()), sigma_1s_dollars=float(dm.std()), frac_spread_1tick=float((sp <= 1.0001).mean()))
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump({"metrics": m, "manifest": manifest(f"regime_{a.day}_{a.symbol}", vars(a), {a.day: data_sha256(a.day)}, [], time.time() - t0)}, open(a.out, "w"), indent=1)
print(m)
