import argparse, glob, json, os
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--split", required=True, choices=["dev", "test"])
ap.add_argument("--out", required=True)
ap.add_argument("--tuned", default="results/tuned.json")
a = ap.parse_args()
DEV = ["01302019", "03272019"]
TEST = ["07302019", "08302019", "10302019", "12302019", "01302020"]
SYMS = ["AAPL", "MSFT", "INTC", "AMZN", "GOOGL"]
regime = {"AAPL": "tight", "MSFT": "tight", "INTC": "tight", "AMZN": "wide", "GOOGL": "wide"}
sigma = {}
for s in SYMS:
    v = [json.load(open(f"results/regimes/dev_{d}_{s}.json"))["metrics"]["sigma_1s_dollars"] for d in DEV]
    sigma[s] = float(np.mean(v))
os.makedirs(a.out, exist_ok=True)
LATS = [0, 100_000, 1_000_000, 10_000_000, 100_000_000]
if a.split == "dev":
    days = DEV
    for d in days:
        for s in SYMS:
            lines = ["ppo M2 0 0", "as:0.1:20:0.02 M2 0 0"]
            for g in (0.1, 1, 10, 100, 1000):
                for k in (20, 50, 100, 200, 500):
                    lines.append(f"as:{g}:{k}:{sigma[s]:.6f} M2 0 0")
            for k in range(1, 7):
                lines.append(f"fixed:{k} M2 0 0")
                for c in (0.1, 0.25, 0.5, 1.0):
                    lines.append(f"skew:{k}:{c} M2 0 0")
            open(f"{a.out}/{d}_{s}.txt", "w").write("\n".join(lines) + "\n")
else:
    tuned = json.load(open(a.tuned))
    for d in TEST:
        for s in SYMS:
            r = regime[s]
            g, k = tuned[r]["as_gamma"], tuned[r]["as_kappa"]
            strats = ["ppo", "as:0.1:20:0.02", f"as:{g}:{k}:{sigma[s]:.6f}", f"fixed:{tuned[r]['fixed_k']}",
                      f"skew:{tuned[r]['skew_k']}:{tuned[r]['skew_c']}"]
            if "fixed:1" not in strats:
                strats.append("fixed:1")
            lines = []
            for st in strats:
                for lat in LATS:
                    for m in ("M0", "M1", "M2", "M4"):
                        lines.append(f"{st} {m} {lat} 0")
                    for sd in range(5):
                        lines.append(f"{st} M3 {lat} {sd}")
            open(f"{a.out}/{d}_{s}.txt", "w").write("\n".join(lines) + "\n")
print("sigma", sigma)
