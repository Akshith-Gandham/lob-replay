import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

tab = json.load(open("results/stage2_analysis.json"))["metrics"]["table"]
T = {(r["regime"], r["strat"], r["model"], r["lat"]): r for r in tab}
models = ["M0", "M1", "M3", "M2", "M4"]
names = {"M0": "M0 touch\n(optimistic)", "M1": "M1 risk-averse", "M3": "M3 prob.", "M2": "M2 exact FIFO", "M4": "M4 trade-through\n(pessimistic)"}
strats = [("ppo", "PPO", "#1f4e79"), ("as_train", "A-S as trained", "#c0504d"), ("skew_tuned", "inventory skew (dev-tuned)", "#6b8e23"), ("fixed1", "fixed 1 tick", "#888888")]
fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
for a, reg in zip(ax, ("tight", "wide")):
    for st, lab, col in strats:
        y = [T[(reg, st, m, 0)]["pnl"] for m in models]
        lo = [T[(reg, st, m, 0)]["pnl_lo"] for m in models]
        hi = [T[(reg, st, m, 0)]["pnl_hi"] for m in models]
        a.errorbar(range(len(models)), y, yerr=[[p - l for p, l in zip(y, lo)], [h - p for p, h in zip(y, hi)]], marker="o", ms=4, capsize=2, color=col, label=lab)
    a.axhline(0, color="k", lw=.6)
    a.set_xticks(range(len(models)), [names[m] for m in models], fontsize=7)
    a.set_title(f"{reg} spread names", fontsize=10)
    a.set_ylabel("mean marked episode P&L (ticks)")
ax[0].legend(fontsize=7)
fig.suptitle("Queue-position assumption changes the level, not the sign: nothing is profitable (5 test days, 95% day-bootstrap)", fontsize=9)
fig.tight_layout()
fig.savefig("figures/queue_models.png", dpi=150)
lats = [0, 100_000, 1_000_000, 10_000_000, 100_000_000]
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
for a, reg in zip(ax, ("tight", "wide")):
    for st, lab, col in strats:
        a.plot(range(5), [T[(reg, st, "M2", l)]["net10"] for l in lats], marker="o", ms=4, color=col, label=lab)
    a.set_xticks(range(5), ["0", "100 us", "1 ms", "10 ms", "100 ms"])
    a.set_xlabel("latency (order entry, cancel, fill notification)")
    a.set_ylabel("net 10 s P&L per fill (ticks)")
    a.set_title(f"{reg}, M2", fontsize=10)
ax[0].legend(fontsize=7)
fig.tight_layout()
fig.savefig("figures/latency.png", dpi=150)
