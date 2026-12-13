import csv, json

A = json.load(open("results/stage2_analysis.json"))
S = json.load(open("results/summaries.json"))
am, sm = A["metrics"], S["metrics"]
H = am["hypotheses"]
tab = {(r["regime"], r["strat"], r["model"], r["lat"]): r for r in am["table"]}
vals, rows = {}, []


def add(cid, text, value, ci=None, src="results/claims_values.json", caveat="", tol=1e-9):
    vals[cid] = float(value)
    rows.append(dict(claim_id=cid, claim_text=text, result_file=src, json_path=cid, expected_value=repr(float(value)), tol=tol, git_sha="",
                     ci_low="" if ci is None else repr(float(ci[0])), ci_high="" if ci is None else repr(float(ci[1])), stochastic=0 if ci is None else 1, caveats=caveat))


S1 = "Nasdaq ITCH 5.0, 5 tickers, 09:30 to 16:00, 5 test days"
for k, t in (("messages", "Test-day messages compared"), ("mismatched", "Test-day mismatches across engine, reference and dict book"),
             ("exec_bad", "Test-day executions mishandled by the matching path"), ("cy_match", "Test-day executions replayed through the Cython matching path"),
             ("e_head_hit", "Test-day share of E executions that hit the queue head"), ("min_e_head_hit_ticker_day", "Lowest E head-hit share over 25 ticker-days"),
             ("c_head_hit", "Test-day share of C cancels that hit the queue head")):
    add(f"s1.test.{k}", t, sm["test"][k], caveat=S1)
add("s1.dev.messages", "Dev-day messages compared", sm["dev"]["messages"], caveat="2 dev days")
add("s1.dev.mismatched", "Dev-day mismatches", sm["dev"]["mismatched"], caveat="2 dev days")
add("s1.heldout.n_determined", "Held-out cases with a spec-determined answer", sm["heldout"]["n_determined"], caveat="author-written oracle")
add("s1.heldout.fail_determined", "Held-out determined cases failed (both engines)", sm["heldout"]["cy_fail_determined"] + sm["heldout"]["py_fail_determined"], caveat="author-written oracle")
CV = "Stage 2: 1-share virtual orders, 5 test days, 5 tickers, M2 latency 0 unless stated; bootstrap over 5 days"
for reg in ("tight", "wide"):
    h3 = H["H3"][reg]
    add(f"h3.{reg}.median_fills_ratio", f"fixed:1 fills M2/M0, median over ticker-days ({reg})", h3["median"], caveat="Stage 2 test days")
    add(f"h3.{reg}.median_fills_ratio_alive", f"fixed:1 fills per second alive M2/M0, median ({reg})", h3["median_per_alive_second"], caveat="Stage 2 test days")
for st in ("ppo", "as_tuned", "as_train", "fixed1", "fixed_tuned", "skew_tuned"):
    for reg in ("tight", "wide"):
        r = tab[(reg, st, "M2", 0)]
        add(f"h5.{reg}.{st}.pnl", f"Mean episode P&L in ticks, {st} ({reg})", r["pnl"], (r["pnl_lo"], r["pnl_hi"]), caveat=CV)
        add(f"h5.{reg}.{st}.fph", f"Fills per hour, {st} ({reg})", r["fph"], (r["fph_lo"], r["fph_hi"]), caveat=CV)
        add(f"h5.{reg}.{st}.stop", f"Share of episodes stopped by inventory limit, {st} ({reg})", r["stop"], (r["stop_lo"], r["stop_hi"]), caveat=CV)
for reg in ("tight", "wide"):
    for o in ("as_tuned", "skew_tuned", "fixed_tuned"):
        x = H["H5"][f"{reg}:ppo-{o}"]
        add(f"h5.{reg}.ppo_minus_{o}", f"PPO minus {o} mean episode P&L in ticks ({reg})", x["ci"][0], (x["ci"][1], x["ci"][2]), caveat=CV)
    add(f"h5.{reg}.ppo_ratio_episode", f"PPO episode-level mean/std ({reg})", H["H5"][f"{reg}:ppo_ratio_episode_level"], caveat="pooled over test episodes, not a Sharpe ratio")
for st in ("ppo", "as_tuned"):
    add(f"h4.{st}.mean_m0_minus_m2", f"10 s adverse selection per fill, M0 minus M2, {st}", H["H4"][st]["mean"], caveat="tight, 5 days")
    add(f"h4.{st}.p", f"One-sided sign-flip p, {st}", H["H4"][st]["p"], caveat="min attainable 1/32")
for st in ("fixed1", "as_tuned", "ppo"):
    add(f"h7.{st}.m3_over_m2", f"M3/M2 fills median, {st} (tight)", H["H7"][st]["m3_over_m2_median"], caveat="Stage 2 test days")
    add(f"h7.{st}.m1_over_m2", f"M1/M2 fills median, {st} (tight)", H["H7"][st]["m1_over_m2_median"], caveat="Stage 2 test days")
for st in ("ppo", "as_tuned"):
    for reg in ("tight", "wide"):
        add(f"h6.{reg}.{st}.net10_lat0", f"Net 10 s P&L per fill in ticks, {st} ({reg})", H["H6"][f"{reg}:{st}"]["net10_by_latency"]["0"], caveat="negative so no collapse threshold")
        add(f"h6.{reg}.{st}.net10_lat10ms", f"Net 10 s P&L per fill at 10 ms, {st} ({reg})", H["H6"][f"{reg}:{st}"]["net10_by_latency"]["10000000"], caveat="latency 10 ms")
nest = {}
for k, v in vals.items():
    cur = nest
    parts = k.split(".")
    for q in parts[:-1]:
        cur = cur.setdefault(q, {})
    cur[parts[-1]] = v
json.dump(dict(metrics=nest, manifest=am_m if (am_m := A["manifest"]) else {}), open("results/claims_values.json", "w"), indent=1)
with open("CLAIMS.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(len(rows), "claims")
