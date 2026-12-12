import argparse, glob, itertools, json, time
import numpy as np
import pandas as pd
from lobreplay.manifest import manifest

ap = argparse.ArgumentParser()
ap.add_argument("--dir", default="results/stage2_test")
ap.add_argument("--out", default="results/stage2_analysis.json")
ap.add_argument("--tuned", default="results/tuned.json")
a = ap.parse_args()
t0 = time.time()
tuned = json.load(open(a.tuned))
REG = {"AAPL": "tight", "MSFT": "tight", "INTC": "tight", "AMZN": "wide", "GOOGL": "wide"}
rows, shas = [], set()
ppo_eps = {}
for f in sorted(glob.glob(f"{a.dir}/*.json")):
    d = json.load(open(f))
    m, man = d["metrics"], d["manifest"]
    shas.add((man["git_sha"], man["dirty"]))
    for r in m["runs"]:
        sp = r["strategy"]
        if sp == "ppo": lab = "ppo"
        elif sp == "as:0.1:20:0.02": lab = "as_train"
        elif sp.startswith("as:"): lab = "as_tuned"
        elif sp == "fixed:1": lab = "fixed1"
        elif sp.startswith("fixed:"): lab = "fixed_tuned"
        else: lab = "skew_tuned"
        ep = np.array(r["ep_pnl"])
        if lab == "ppo" and r["model"] == "M2" and r["latency_ns"] == 0:
            ppo_eps.setdefault(REG[m["symbol"]], []).extend(ep.tolist())
        rows.append(dict(day=m["day"], symbol=m["symbol"], regime=REG[m["symbol"]], strat=lab, model=r["model"], lat=r["latency_ns"], seed=r["seed"],
                         fills=r["n_fills"], eps=len(ep), fph=r["n_fills"] / (len(ep) * 1000 / 3600), cap=r["spread_capture"], as1=r["as1"], as10=r["as10"], as60=r["as60"],
                         pnl=float(ep.mean()), pnl_sd=float(ep.std(ddof=1)) if len(ep) > 1 else np.nan,
                         alive_total=float(np.sum(r["ep_alive"])), stop=float(np.mean(r["ep_stopped"])), alive=float(np.mean(r["ep_alive"])), rej=r["rejected"]))
df = pd.DataFrame(rows)
dup = df[(df.strat == "fixed1") & (df.regime == "tight")].copy()
dup["strat"] = "fixed_tuned"
df = pd.concat([df, dup], ignore_index=True)
df["net10"] = df["cap"] + df["as10"]
df["fpa"] = df["fills"] / df["alive_total"]
# average the M3 seeds first
key = ["day", "symbol", "regime", "strat", "model", "lat"]
df = df.groupby(key, as_index=False).mean(numeric_only=True)
days = sorted(df["day"].unique())
rng = np.random.default_rng(0)


def day_level(sub, col):
    return sub.groupby("day")[col].mean().reindex(days)


def boot_ci(x, B=5000):
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return (np.nan, np.nan, np.nan)
    idx = rng.integers(0, len(x), (B, len(x)))
    means = x[idx].mean(1)
    return (float(x.mean()), float(np.quantile(means, .025)), float(np.quantile(means, .975)))


def signflip_p(diffs, greater=True):
    d = np.asarray(diffs, float)
    d = d[~np.isnan(d)]
    n = len(d)
    if n == 0:
        return np.nan
    obs = d.mean()
    cnt = 0
    for s in itertools.product([1, -1], repeat=n):
        v = (d * np.array(s)).mean()
        cnt += (v >= obs - 1e-12) if greater else (v <= obs + 1e-12)
    return cnt / 2 ** n


out = {"git": sorted(shas), "n_days": len(days), "days": days}
# main table: regime x strat x model x lat -> day-level means with CI
tab = []
for (reg, st, mo, la), sub in df.groupby(["regime", "strat", "model", "lat"]):
    rec = dict(regime=reg, strat=st, model=mo, lat=int(la))
    for col in ("fph", "fpa", "cap", "as10", "as60", "net10", "pnl", "stop", "alive", "fills"):
        mean, lo, hi = boot_ci(day_level(sub, col))
        rec[col] = mean; rec[col + "_lo"] = lo; rec[col + "_hi"] = hi
    tab.append(rec)
out["table"] = tab
res = {}
# H3: fills M2/M0 for fixed1 at lat 0
h3 = {}
for reg in ("tight", "wide"):
    s = df[(df.strat == "fixed1") & (df.lat == 0) & (df.regime == reg)]
    p = s.pivot_table(index=["day", "symbol"], columns="model", values="fills")
    ratio = (p["M2"] / p["M0"]).dropna()
    pa = s.pivot_table(index=["day", "symbol"], columns="model", values="fpa")
    ratio_alive = (pa["M2"] / pa["M0"]).dropna()
    perday = ratio.groupby(level=0).median()
    thr_ok = (perday < 0.5) if reg == "tight" else (perday > 0.8)
    h3[reg] = dict(median=float(ratio.median()), median_per_alive_second=float(ratio_alive.median()), min_per_alive_second=float(ratio_alive.min()), max_per_alive_second=float(ratio_alive.max()), per_ticker_day=ratio.round(3).to_dict().__repr__(), days_meeting=int(thr_ok.sum()), n_days=len(perday),
                   p_signflip=float(0.5 ** len(perday)) if thr_ok.all() else float("nan"))
res["H3"] = h3
# H4: tight, as10 under M2 vs M0, ppo and as_tuned
h4 = {}
for st in ("ppo", "as_tuned"):
    s = df[(df.strat == st) & (df.lat == 0) & (df.regime == "tight") & (df.model.isin(["M0", "M2"]))]
    p = s.pivot_table(index=["day", "symbol"], columns="model", values="as10")
    dd = (p["M0"] - p["M2"]).groupby(level=0).mean()
    h4[st] = dict(day_diffs_M0_minus_M2=dd.round(3).to_dict(), mean=float(dd.mean()), p=signflip_p(dd.values, True))
res["H4"] = h4
# H5
h5 = {}
for reg in ("tight", "wide"):
    s = df[(df.model == "M2") & (df.lat == 0) & (df.regime == reg)]
    ppo = s[s.strat == "ppo"].groupby("day")["pnl"].mean().reindex(days)
    for other in ("as_tuned", "as_train", "fixed_tuned", "skew_tuned"):
        o = s[s.strat == other].groupby("day")["pnl"].mean().reindex(days)
        dd = (ppo - o)
        h5[f"{reg}:ppo-{other}"] = dict(day_diffs=dd.round(2).to_dict(), ci=boot_ci(dd.values), p_ppo_better=signflip_p(dd.values, True))
    e = np.array(ppo_eps[reg])
    h5[f"{reg}:ppo_ratio_episode_level"] = float(e.mean() / e.std(ddof=1))
    h5[f"{reg}:ppo_n_episodes"] = int(len(e))
res["H5"] = h5
# H6: latency effect on net10 per fill, M2
h6 = {}
for reg in ("tight", "wide"):
    for st in ("ppo", "as_tuned", "fixed1", "fixed_tuned", "skew_tuned", "as_train"):
        s = df[(df.strat == st) & (df.model == "M2") & (df.regime == reg)]
        v = {int(l): day_level(s[s.lat == l], "net10").mean() for l in sorted(s.lat.unique())}
        lat0 = v.get(0)
        h6[f"{reg}:{st}"] = dict(net10_by_latency=v, rel_change_10ms=((v[10_000_000] - lat0) / abs(lat0)) if lat0 not in (None, 0) and not np.isnan(lat0) else np.nan,
                                 lat0_positive=bool(lat0 > 0) if lat0 is not None and not np.isnan(lat0) else None)
res["H6"] = h6
# H7: M3 vs M2 fills, tight
h7 = {}
for st in ("fixed1", "as_tuned", "ppo"):
    s = df[(df.strat == st) & (df.lat == 0) & (df.regime == "tight")]
    p = s.pivot_table(index=["day", "symbol"], columns="model", values="fills")
    h7[st] = dict(m3_over_m2_median=float((p["M3"] / p["M2"]).median()), m1_over_m2_median=float((p["M1"] / p["M2"]).median()))
res["H7"] = h7
# invariants
inv = {}
for (reg, st, la), sub in df.groupby(["regime", "strat", "lat"]):
    p = sub.pivot_table(index=["day", "symbol"], columns="model", values="fills")
    inv[f"{reg}:{st}:{la}"] = dict(M0_ge_M2=float((p["M0"] >= p["M2"]).mean()), M2_ge_M4=float((p["M2"] >= p["M4"]).mean()))
res["invariants_fill_order_fraction_of_ticker_days"] = inv
out["hypotheses"] = res
json.dump({"metrics": out, "manifest": manifest("stage2_analysis", vars(a), {}, [0], time.time() - t0)}, open(a.out, "w"), indent=1, default=str)
print("written", a.out)
