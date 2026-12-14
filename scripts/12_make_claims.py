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
SR = json.load(open("results/spec_replay.json"))["metrics"]
LT = json.load(open("results/latency.json"))["metrics"]
AC = json.load(open("results/ac_analysis.json"))["metrics"]
add("q.traces", "Quint traces replayed", SR["traces"], caveat="random simulation of specs/lob_matching.qnt, 12 steps")
add("q.transitions", "Spec transitions replayed against both engines", SR["transitions"], caveat="spec author is the engine author")
add("q.mismatch_cy", "Replay mismatches, Cython engine", SR["mismatches"]["cy"], caveat="events and book incl. queue order")
add("q.mismatch_py", "Replay mismatches, reference engine", SR["mismatches"]["py"], caveat="events and book incl. queue order")
add("q.distinct_full", "Distinct full spec states visited", SR["distinct_states_full"], caveat="includes last-operation variables")
add("q.distinct_core", "Distinct book/id/STP states visited", SR["distinct_states_book_nextid_stp"], caveat="book, next id, STP mode")
add("q.trades", "Replayed transitions containing a trade", SR["events"]["trade"], caveat="coverage of matching is thin")
for n, nm in (("cy", "Cython"), ("py", "reference")):
    for q in ("50", "95", "99", "99.9"):
        v = LT["percentiles_ns"][n][q]
        add(f"s3a.{n}.p{q.replace('.', '_')}_ns", f"{nm} adapter call latency p{q} (ns)", v[0], (v[1], v[2]), caveat="2 test days, 5 tickers, run concurrently with a JVM; includes Python bookkeeping; 100-200 ns timer resolution")
for k, v in LT["ratios"].items():
    if isinstance(v, list):
        add(f"s3a.{k}", f"Latency ratio {k}", v[0], (v[1], v[2]), caveat="block bootstrap, 10,000-message blocks")
    else:
        add(f"s3a.{k}", f"Latency tail ratio {k}", v, caveat="point estimate")
for k in ("0", "1", "2", "4"):
    v = AC["all"]["exec_cost_bps"][k]
    add(f"s3b.exec_cost_bps.k{k}", f"AC replay execution cost vs slice mid, kappa*T={k} (bps)", v[0], (v[1], v[2]), caveat="5 test days, 1,100 parents per schedule, no impact on later flow (cost floor)")
add("s3b.twap_vs_k4", "Cost difference kappa*T=4 minus TWAP (bps)", AC["all"]["twap_vs_4"]["mean"], caveat="all 5 days positive; p=1/32 floor")
add("s3b.h11_ratio", "Predicted over realised cost increase TWAP to kappa*T=4", AC["H11"]["ratio"], caveat="eta fitted on 2 dev days")
for sym in ("AAPL", "MSFT", "INTC", "AMZN", "GOOGL"):
    add(f"s3b.h11_ratio_{sym}", f"H11 ratio for {sym}", AC["H11"]["per_ticker"][sym]["ratio"], caveat="eta fitted on 2 dev days")
for k in ("0", "4"):
    add(f"s3b.completion_min.k{k}", f"Minimum completion fraction, kappa*T={k}", AC["all"]["completion_min"][k], caveat="all starts")
for cid, text, pat, val in (("san.tests_passed", "Engine tests passed under ASan and UBSan", r"(\d+) passed", 71), ("san.asan_symbols", "ASan symbols in the instrumented _book.so", r"asan symbols in _book.so: (\d+)", 26),
                            ("san.ubsan_symbols", "UBSan symbols in the instrumented _book.so", r"ubsan symbols in _book.so: (\d+)", 13)):
    rows.append(dict(claim_id=cid, claim_text=text, result_file="results/sanitizers.txt", json_path="re:" + pat, expected_value=repr(float(val)), tol=0, git_sha="",
                     ci_low="", ci_high="", stochastic=0, caveats="WSL Ubuntu, GCC 13.3, lob-simulator 8593966; leak detection off"))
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
