import glob, json, time
import numpy as np
from collections import defaultdict
from lobreplay.manifest import manifest

t0 = time.time()
regime = {"AAPL": "tight", "MSFT": "tight", "INTC": "tight", "AMZN": "wide", "GOOGL": "wide"}
cells = defaultdict(lambda: defaultdict(list))
fills = defaultdict(lambda: defaultdict(list))
for f in sorted(glob.glob("results/stage2_dev/*.json")):
    m = json.load(open(f))["metrics"]
    for r in m["runs"]:
        if r["model"] != "M2" or r["latency_ns"] != 0:
            continue
        reg = regime[m["symbol"]]
        key = r["strategy"]
        if key.startswith("as:") and key != "as:0.1:20:0.02":
            key = ":".join(key.split(":")[:3])
        cells[reg][key].append(float(np.mean(r["ep_pnl"])))
        fills[reg][key].append(r["n_fills"])
out, table = {}, {}
for reg in ("tight", "wide"):
    full = {s: float(np.mean(v)) for s, v in cells[reg].items() if len(v) == (6 if reg == "tight" else 4)}
    elig = {s: v for s, v in full.items() if np.mean(fills[reg][s]) >= 50}
    relaxed = []
    for fam in ("as:", "fixed:", "skew:"):
        if not any(s.startswith(fam) and s != "as:0.1:20:0.02" for s in elig):
            relaxed.append(fam)
            elig.update({s: v for s, v in full.items() if s.startswith(fam) and s != "as:0.1:20:0.02"})
    as_c = {s: v for s, v in elig.items() if s.startswith("as:") and s != "as:0.1:20:0.02"}
    fx = {s: v for s, v in elig.items() if s.startswith("fixed:")}
    sk = {s: v for s, v in elig.items() if s.startswith("skew:")}
    best_as = max(as_c, key=as_c.get)
    best_fx = max(fx, key=fx.get)
    best_sk = max(sk, key=sk.get)
    g, k = best_as.split(":")[1:3]
    out[reg] = dict(as_gamma=float(g), as_kappa=float(k), fixed_k=int(best_fx.split(":")[1]),
                    skew_k=int(best_sk.split(":")[1]), skew_c=float(best_sk.split(":")[2]),
                    as_dev_pnl=as_c[best_as], fixed_dev_pnl=fx[best_fx], skew_dev_pnl=sk[best_sk],
                    eligible_as=len(as_c), eligible_fixed=len(fx), eligible_skew=len(sk), fill_minimum_dropped_for=relaxed)
    table[reg] = {s: {"mean_ep_pnl": float(np.mean(v)), "mean_fills": float(np.mean(fills[reg][s]))} for s, v in sorted(cells[reg].items())}
out["manifest"] = manifest("tuned", {}, {}, [0], time.time() - t0)
out["dev_table"] = table
json.dump(out, open("results/tuned.json", "w"), indent=1)
for reg in ("tight", "wide"):
    print(reg, {k: v for k, v in out[reg].items()})
