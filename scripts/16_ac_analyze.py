import glob, itertools, json, time
import numpy as np
from lobreplay.manifest import manifest

t0 = time.time()
KS = ["0", "1", "2", "4"]
REG = {"AAPL": "tight", "MSFT": "tight", "INTC": "tight", "AMZN": "wide", "GOOGL": "wide"}
DT = 60.0
rng = np.random.default_rng(0)


def load(split):
    out = []
    for f in sorted(glob.glob(f"results/ac_{split}/*.json")):
        d = json.load(open(f))
        out.append(d["metrics"])
    return out


dev, test = load("dev"), load("test")
eta = {}
for sym in REG:
    xs, ys = [], []
    for m in dev:
        if m["symbol"] != sym:
            continue
        for r in m["runs"]:
            for k in KS:
                for v, got, slip in r["by_kappa"][k]["slices"]:
                    xs.append(v / DT)
                    ys.append(slip / 1e4)
    A = np.vstack([np.ones(len(xs)), xs]).T
    c, e = np.linalg.lstsq(A, np.array(ys), rcond=None)[0]
    eta[sym] = dict(intercept_usd=float(c), eta=float(e), n=len(xs))


def cost(run, k):
    b = run["by_kappa"][k]
    if not b["slices"]:
        return None
    f = sum(g for _, g, _ in b["slices"])
    c = sum(g * s for _, g, s in b["slices"])
    return dict(bps=c / (f * run["mid0"]) * 1e4, usd=c / 1e4, f=f, sum_v2=b["sum_v2"], short=b["shortfall_bps"], comp=b["completion"])


rows = []
for m in test:
    for r in m["runs"]:
        for k in KS:
            c = cost(r, k)
            if c:
                rows.append(dict(day=m["day"], sym=m["symbol"], reg=REG[m["symbol"]], start=r["start_s"], k=k, **c))
days = sorted({r["day"] for r in rows})


def day_means(sel, key):
    return {k: np.array([np.mean([r[key] for r in rows if r["day"] == d and r["k"] == k and sel(r)]) for d in days]) for k in KS}


def boot(x, B=5000):
    idx = rng.integers(0, len(x), (B, len(x)))
    mm = x[idx].mean(1)
    return float(x.mean()), float(np.quantile(mm, .025)), float(np.quantile(mm, .975))


def signflip(d):
    obs = d.mean()
    return float(np.mean([(d * np.array(s)).mean() >= obs - 1e-12 for s in itertools.product([1, -1], repeat=len(d))]))


out = dict(eta_dev=eta, n_runs=len(rows), days=days)
for name, sel in (("all", lambda r: True), ("tight", lambda r: r["reg"] == "tight"), ("wide", lambda r: r["reg"] == "wide")):
    dm = day_means(sel, "bps")
    sd = day_means(sel, "short")
    out[name] = dict(
        exec_cost_bps={k: boot(dm[k]) for k in KS},
        adjacent_diff={f"{a}->{b}": dict(mean=float((dm[b] - dm[a]).mean()), days_positive=int(((dm[b] - dm[a]) > 0).sum()), p_signflip=signflip(dm[b] - dm[a]))
                       for a, b in zip(KS[:-1], KS[1:])},
        twap_vs_4=dict(mean=float((dm["4"] - dm["0"]).mean()), days_positive=int(((dm["4"] - dm["0"]) > 0).sum()), p_signflip=signflip(dm["4"] - dm["0"])),
        shortfall_vs_arrival_bps_mean={k: float(sd[k].mean()) for k in KS},
        shortfall_vs_arrival_bps_std_across_starts={k: float(np.std([r["short"] for r in rows if r["k"] == k and sel(r)], ddof=1)) for k in KS},
        completion_min={k: float(min(r["comp"] for r in rows if r["k"] == k and sel(r))) for k in KS},
    )
mono = all(out["all"]["adjacent_diff"][f"{a}->{b}"]["mean"] > 0 for a, b in zip(KS[:-1], KS[1:]))
out["H10_monotone_increasing_pooled"] = bool(mono)
out["H10_twap_lowest"] = bool(out["all"]["exec_cost_bps"]["0"][0] == min(v[0] for v in out["all"]["exec_cost_bps"].values()))
pred, real = 0.0, 0.0
per = {}
by = {}
for r in rows:
    by.setdefault((r["day"], r["sym"], r["start"]), {})[r["k"]] = r
for (d, s, st), g in by.items():
    if "0" in g and "4" in g:
        p = eta[s]["eta"] * (g["4"]["sum_v2"] - g["0"]["sum_v2"]) / DT
        q = g["4"]["usd"] - g["0"]["usd"]
        pred += p
        real += q
        a = per.setdefault(s, [0.0, 0.0])
        a[0] += p
        a[1] += q
out["H11"] = dict(predicted_increase_usd=pred, realised_increase_usd=real, ratio=pred / real if real else None,
                  per_ticker={s: dict(predicted=v[0], realised=v[1], ratio=v[0] / v[1] if v[1] else None) for s, v in per.items()})
json.dump(dict(metrics=out, manifest=manifest("ac_analysis", {}, {}, [0], time.time() - t0)), open("results/ac_analysis.json", "w"), indent=1)
print(json.dumps(out, indent=1)[:6000])
