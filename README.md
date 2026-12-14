# LOBReplay

Replay recorded Nasdaq order flow through an order-book engine and a 1-share virtual market maker, to answer two questions.

## Question

1. Does the Cython limit-order-book engine in `lob-simulator` (and its pure-Python reference) reproduce a real exchange book message by message?
2. How much of the edge of a PPO market maker trained on synthetic flow (and compared with Avellaneda-Stoikov in `rl-market-maker`) survives realistic queue position and latency?

## Result

**Engine: no divergence found.** On 25.3M in-window messages from 5 test days and 5 tickers (AAPL, MSFT, INTC, AMZN, GOOGL), the Cython engine, the Python reference and an independently written dictionary book agree on the top 10 levels and on order counts after every message: 0 mismatches, 0 mishandled executions, no halts or crossed books in the window. About 715k executions went through the engine's matching path. Dev days: 15.0M messages, 0 mismatches. A frozen held-out set of 151 cases (author-written oracle) gives 0 failures on the 121 cases the spec determines, for both engines; one ambiguous case (`modify_same_qty`) is a spec gap, not a bug.

**Strategy: the synthetic edge does not transfer, and no strategy is profitable on these names.** Mean marked P&L per 1,000-second episode, exact-FIFO queue (M2), zero latency, 5 test days, 95% bootstrap over days:

| | tight names (AAPL, MSFT, INTC) | wide names (AMZN, GOOGL) |
|---|---|---|
| PPO | -21.3 ticks (-41, -7) | -1,453 (-1,618, -1,274) |
| A-S as trained | -35.7 (-59, -13) | -1,221 (-1,316, -1,074) |
| inventory skew, dev-tuned | -13.0 (-24, -2) | -1,200 (-1,318, -1,042) |
| fixed 1 tick | -107.0 (-147, -76) | -1,660 (-1,833, -1,465) |

- On tight names PPO minus A-S is +14 ticks (-4, +37): not distinguishable from 0 in 5 days, and the dev-tuned skew strategy is better than PPO (-8 ticks, CI -19 to -2). On wide names PPO is worse than every baseline on every test day.
- Net 10-second P&L per fill is negative for every strategy at zero latency (tight -0.7 to -0.9 ticks, wide -19 to -23), so no latency "collapse threshold" exists to report. Up to 10 ms it moves by at most about 12% (PPO), and by up to about 24% at 100 ms for one strategy; the strategies requote once a second, so these latencies are small against the decision interval.
- The queue assumption moves levels, not signs (`figures/queue_models.png`). Fills under exact FIFO are 62% of fills under the optimistic touch model per second alive on tight names (range 52% to 89%); the pre-registered prediction was under 50% and missed.
- "Pessimistic" and "optimistic" queue models are sensitivity bounds, not findings about the market.

![queue models](figures/queue_models.png)
![latency](figures/latency.png)

Every number above is in `CLAIMS.csv` and checked by `python scripts/verify_claims.py --strict`.

## Pre-registered predictions and misses

`HYPOTHESES.md` was written before the experiments and amended with dated entries; nothing was rewritten. Scored on the test days:

| | prediction | verdict |
|---|---|---|
| H1a | engines match the book on all test messages | held |
| H1c | execution at queue head at least 98.5% on every ticker-day; cancels mostly not at head | missed: pooled 99.1% but 5 of 25 ticker-days between 96.9% and 97.5%; cancel part held (24.6%) |
| H3 | M2/M0 fills under 0.5 on tight, over 0.8 on wide | missed on tight (0.70 raw, 0.62 per second alive); wide held, but mechanically (quotes inside a wide spread make every execution behind them a fill) |
| H4 | adverse selection per fill worse under M2 than M0 | not supported (PPO -0.03, A-S +0.03 ticks, p 0.63 and 0.34) |
| H5 | PPO does not beat dev-tuned A-S with an interval above 0; PPO ratio below 3 | held |
| H6 | P&L per fill degrades monotonically with latency | undefined: negative at zero latency, as pre-registered |
| H7 | M3 within 25% of M2 fills; M1 under-fills M2 | held |

With 5 test days the smallest one-sided sign-flip p-value is 1/32, so no Holm-corrected test can reach 0.05; Stage 2 results are descriptive intervals, not significance claims.

## How it went wrong once, and what changed

A blind audit (an agent given only the code, results and `HYPOTHESES.md`) found that quote prices were rounded asymmetrically when the spread was one tick, which made the 1-tick strategies buy-biased on INTC and MSFT. The first Stage 2 test run and its verdicts were withdrawn, kept under `results/superseded_quote_mapping/`, and the dev selection and test run were redone after the fix. The five test days were therefore scored twice (disclosed in `HYPOTHESES.md`); the predictions were not changed. The audit also led to a pooled fill minimum in dev selection and an episode-level ratio.

## Limits

- 7 trading days (2 dev, 5 test) and 5 large-cap tickers that share a market factor; the five test days are not independent draws of the market.
- Virtual orders are 1 share with no market impact; hidden-order executions are ignored. Wide-spread P&L (about -1,200 to -1,700 ticks per episode) is large mostly because quotes inside a 50-tick spread are hit by every aggressor, and the replay cannot say what the real book would have done to them.
- PPO was applied zero-shot at sigma 0.02; the tickers have 1-second sigma from $0.005 (INTC) to $0.15 (AMZN). The result is "this checkpoint, unadapted", not "reinforcement learning cannot".
- Baselines were tuned on 2 dev days (grid over A-S gamma and kappa, fixed offset, inventory skew); PPO was not tuned at all, so the baselines had more tuning than PPO. Dev selection is noisy, and every dev cell was negative; on tight names the selected A-S cell quotes the same offsets as the as-trained A-S.
- Stage 1 exercises limit-versus-limit matching only: exchange data contains no STP, FOK, post-only rejection or market orders, so those paths are covered by unit and held-out tests, not by replay. The independent dictionary book and the held-out oracle were written by the same author as the engine.
- Stage 2 replays against the dictionary book, not the Cython engine. Strategy observations are not delayed by latency (only orders, cancels and fill notifications are). Fill-count ordering M0 >= M2 >= M4 is guaranteed for one quote path but not across runs, because strategies react to fills and the inventory stop truncates episodes.
- "Sharpe 30" in `rl-market-maker` is mean/std over 50 synthetic episodes, not a time-series Sharpe; no annualised Sharpe is reported here.

## Added later: executable spec, sanitizers, replay timing, Almgren-Chriss schedules

**Quint spec** (`specs/lob_matching.qnt`, 3 prices, 3 sizes, 3 traders, at most 3 resting orders, all TIF and STP modes). The spec is an executable model of the matching rules; its four invariants (quantity conservation, FOK all-or-nothing, no self-trade, no crossed book) were never violated in simulation. 20,000 random traces (240,000 transitions, 8,491 with a trade) were replayed step by step against both engines: 0 mismatches in events or book state including queue order. Mutation check: two of three deliberately broken specs were caught by the invariants; the third passes the invariants and was caught by the replay only at 20,000 traces (21 mismatches), not at 3,000. The symbolic Apalache check reports "no counterexample up to depth N" only; no counterexample up to depth 6 on the small instance (about 15.5 hours of solver time; see `HYPOTHESES.md`). The spec author is the engine author, so this checks consistency, not agreement with an exchange, and random traces are dominated by cancels.

**Sanitizers** (`docs/SANITIZERS.md`): ASan and UBSan build of the engine in WSL, 71 tests and 600,000 random operations against the reference, no report; leak detection off; the exchange replay itself was not run under them.

**Replay timing** (2 test days, 5 tickers, 8.8M messages per engine, adapter call including Python bookkeeping, taken while a JVM ran in the background): Cython p50 9.2 us, p99.9 293 us; reference p50 27.7 us, p99.9 659 us. The p50 ratio is 2.996 (2.97 to 3.02): the pre-registered "at least 3x" is missed by a hair. Tails are 24 to 32 times the median.

**Almgren-Chriss schedules** replayed on the recorded book (about $200,000 parent buy, 30 minutes, 30 slices, no impact on later flow): execution cost against slice mid rises with front-loading, TWAP 1.09 bps to 1.16 bps at kappa*T = 4 (5 of 5 days, p = 1/32 floor). The effect is small. A temporary-impact slope fitted on two dev days predicts the increase within a factor 1.3 pooled (0.46 to 1.89 by ticker); this is a fit, not independent validation, and costs here are a floor because there is no impact on later flow.

## Data

Nasdaq TotalView-ITCH 5.0 free daily files, 2019-01-30, 2019-03-27 (dev), 2019-07-30, 2019-08-30, 2019-10-30, 2019-12-30, 2020-01-30 (test), fetched from `emi.nasdaq.com`. The data is not in this repository and must not be redistributed; `docs/data_checksums.txt` has the SHA-256 of each file and `docs/fetch_itch.sh` the fetch commands (run from `data/`). (The LOBSTER free sample originally planned is no longer public; see `docs/DATA_INVENTORY.md`.)

## Reproduce

```
make setup
make reproduce        # tests, analysis, claims, figures, claim check from committed result JSONs: about 2 minutes
make reproduce-full   # raw ITCH to every result: about 33 CPU-hours for Stage 2 test, 2.7 for dev, 0.7 for Stage 1
```

`make reproduce` was run and took 1 min 47 s on a 20-core Windows 11 machine. `make reproduce-full` was run in pieces, not as one command. Result files carry manifests (git SHA, dirty flag, data checksums, seeds).

Layout: `src/lobreplay` (parser, books, reconciliation, queue models, simulator), `scripts/` (experiments), `tests/`, `heldout/`, `docs/PRIOR_ART.md`, `HYPOTHESES.md`, `CLAIMS.csv`, `results/`.

MIT licence.
