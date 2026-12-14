# Pre-registered hypotheses

Written and committed before any reconciliation or replay experiment. Anything added later is marked AMENDMENT with date and reason; nothing above is rewritten. Prior art and scope: `docs/PRIOR_ART.md`, `docs/SCOPE.md`, `docs/DATA_INVENTORY.md`. Replay with queue models is a known method; this project is about the measurement, not novelty.

## Data (frozen)

- Source: Nasdaq TotalView-ITCH 5.0 daily files from `emi.nasdaq.com/ITCH/Nasdaq ITCH/`. Seven days: 2019-01-30, 2019-03-27, 2019-07-30, 2019-08-30, 2019-10-30, 2019-12-30, 2020-01-30. SHA-256 of each file is recorded in `data/checksums.txt`; the files are not committed or redistributed.
- Dev days (design, tuning, ticker classification, debugging): 2019-01-30, 2019-03-27.
- Test days (scored once per hypothesis): 2019-07-30, 2019-08-30, 2019-10-30, 2019-12-30, 2020-01-30. Any rerun after a code change is logged in `results/RERUN_LOG.md` with the reason and the first-run numbers stay reported.
- Tickers (fixed now, before looking at any message): AAPL, MSFT, INTC, AMZN, GOOGL. A ticker-day is dropped only if the symbol is absent from the day's stock directory; drops are reported.
- Spread regimes are assigned from dev days only, by median quoted spread during 09:30 to 16:00: at most 2 ticks = `tight`, at least 10 ticks = `wide`, anything else = `mid` and reported separately. Tick = $0.01.
- Window: replay from 09:30:00.000 to 15:59:59.999 exchange time. The book at 09:30:00 is the end-of-pre-market book of the independent reconstruction. Opening and closing crosses are outside the window.
- Independence: seven days, no two adjacent, is the unit of resampling. Five tickers on the same day share the market factor and are not independent samples. Seven days still gives wide intervals and the README will say so.

## Stage 1: book reconciliation

Three book implementations process the same visible messages (A add, F add with attribution, E executed, C executed with price, X cancel, D delete, U replace): the compiled `lobsim` engine, the pure-Python `lobsim` reference, and an independent minimal dict-based reconstruction written for this project (`ref -> side, price, shares`, no matching logic). Executions, cancels and deletes become `modify_reduce` / `cancel`, replace becomes cancel plus a new GTC add at the back of the level, adds become non-matching GTC limits. Non-displayed trades (P), crosses (Q), broken trades (B) and trading-action messages (H) have no visible-book effect and are counted, not dropped silently.

Definitions: a message *matches* if, after it, the top-10 price/size levels on both sides and the order count are identical across the three implementations. Mask = an explicit list of message classes excluded from the denominator, each with its count.

- **H1a (primary):** 100% of in-window visible messages match across the three implementations on every test ticker-day, after masking only the classes listed under H1b. Pass: every divergence is explained and classified as engine bug / data convention / unsupported feature / hidden liquidity. Fail: any unexplained divergence. Prediction: no engine bug found (my prior, 85%). Divergences I expect to be data conventions: orders in the book at 09:30 with ids that later receive events that the engine sees correctly (none expected); halts producing a locked or crossed visible book (expected, masked as `halt`).
- **H1b (masks, committed in advance):** `halt` (from a trading-action message that is not Trading until the next Trading, and the first 10 seconds after resumption for the reopening cross), messages for a ticker-day after any `X`/`D` with an unknown reference (counted as `unknown_ref`, should be 0 in window). Anything else needing a mask is an AMENDMENT.
- **H1c (descriptive):** fraction of executions that hit the head of the level queue (a price-time priority check on exchange data). Prediction: at least 99.9% of E/C messages hit the head order; the rest are reported with their classes (for example odd-lot, midpoint-peg or reserve-order refresh behaviour).
- **Kill rule:** if the engine fails on more than 0.1% of messages for a reason not fixable in two working days, report the rate and root causes and run Stage 2 on the independent reconstruction instead, stating that the engine was not used.

## Quint spec

`specs/lob_matching.qnt`: integer-tick price-time book, GTC/IOC/FOK/post-only, `modify_reduce`, all four STP modes, over a bounded universe (3 prices, 3 sizes, 2 traders, 2 to 3 resting orders). Invariants: quantity conservation, FOK all-or-nothing under STP, no self-trade under any STP mode, no crossed book after every operation.

- **H2 (primary):** the bounded model check reaches depth at least 6 with at least 50,000 distinct states and zero counterexamples, and the spec traces, replayed against `_book.pyx` and `reference.py`, produce identical books and events in all cases. Prior: zero counterexamples 75%; some mismatch between spec and engine 25%, of which most likely a spec ambiguity rather than an engine bug.
- Kill criterion: if the spec does not run under `quint` at depth at least 6 after 2 working days, drop it and say so. A clean run is reported as "no counterexample up to depth N, S states", never "verified". The spec author is the engine author, so it checks consistency and exhaustiveness, not agreement with an exchange.

## Stage 2: queue model and latency sensitivity

### Strategies (frozen)

- **PPO:** `ppo_mm_final.zip`, deterministic, zero-shot (trained only on the synthetic Poisson/Brownian environment).
- **A-S (training params):** gamma 0.1, kappa 20, sigma 0.02, the repo's quantisation.
- **A-S (dev-tuned):** gamma in {0.01, 0.1, 1}, kappa in {1, 5, 20, 100}, sigma set to the realised 1-second mid-change standard deviation of the ticker on dev days; best cell by dev-day P&L per fill under queue model M2 at zero latency, chosen per regime. Selected before any test day is read.
- **Fixed offset k:** symmetric quotes at k ticks from mid, k in 1..6, best k chosen on dev days the same way.
- PPO is not tuned on real data. That favours the baselines and is stated as the transfer-test asymmetry, not hidden. Retraining PPO in the replay environment is a stretch item; if done it is reported separately and labelled in-environment.

### Environment mapping (frozen)

- Decision interval 1 second; an episode is 1,000 seconds (the synthetic episode length). Inventory starts at 0 each episode, 1-share quotes on each side, offsets 1 to 6 ticks from the mid at the decision time. Episode ends early if |inventory| exceeds 20; inventory is marked to the mid at episode end.
- Observation: `[mid change over the last interval in dollars, sign of the last visible aggressor trade (+1 buy, -1 sell, 0 none), inventory/20, 1 - t/T, own last quoted full spread in dollars]`, matching the training environment's definitions. PPO inputs on real data are out of distribution (volatility and trade-sign statistics differ); this is reported, not corrected.
- A quote whose price is unchanged from the previous interval keeps its order and queue position; a changed quote is cancel-and-replace and joins the back of its level. Same rule for every strategy.
- Quotes that would cross the visible book are not sent (post-only rule), counted as `rejected_quotes`.
- Own orders do not affect the replayed stream (no market impact, no reaction by others). Fills are for 1 share.

### Queue models

- **M0 touch (optimistic bound):** a bid fills when a visible execution at a price at or below my bid price occurs; instantly.
- **M1 risk-averse:** position ahead = visible size at my price when I join; it decreases only by executions at my level; cancels ahead are assumed to be behind me. (hftbacktest-style, reimplemented here.)
- **M2 exact FIFO (reference):** position ahead tracked through order ids: cancels, deletes, replaces and executions of orders ahead each reduce it. Fill when the queue ahead is empty and an execution reaches me. Visible orders only; hidden liquidity is not modelled.
- **M3 probabilistic:** from level totals only (no ids), a size decrease at my level that is not an execution reduces the queue ahead with probability f(ahead) / (f(ahead) + f(behind)), f(x) = x^3; seeded; 5 seeds.
- **M4 pessimistic bound:** a fill counts only when my price level is fully consumed (the level is exhausted by executions). This is an assumption, not an empirical model; results under M4 are shown as a lower bound, never as a finding.
- M2 is the reference because it uses order-level ground truth. M0, M1, M4 are bounds. M3 is judged against M2.

### Latency

Order-entry-to-live latency and cancel latency are equal and swept over {0, 100 microseconds, 1 ms, 10 ms, 100 ms}. A cancel decided at time t takes effect at t+L; a new order joins the queue at t+L. The simulation loop is single-threaded and driven by one seeded PRNG, and the same seed gives a byte-identical event log (tested). Fault injection (dropped or reordered fill notifications, strategy disconnect) is tested separately and is not part of the sweep.

### Metrics

Per (ticker, day, strategy, queue model, latency): fills, fills per hour, P&L per fill relative to the mid at fill time (ticks), adverse selection per fill at 1 s, 10 s and 60 s (signed mid change after the fill, in ticks), episode P&L marked to mid. Resampling: day-level bootstrap (7 days, 5 test days for scored hypotheses) as the primary interval; within-day circular block bootstrap over episodes (block length at least 3 episodes) as a secondary interval. No annualised Sharpe is reported. The "Sharpe ~30" in `rl-market-maker` is the ratio of mean to std of final P&L across 50 synthetic episodes; the equivalent statistic (episode-level mean/std, with its interval) is reported next to it for comparison and labelled as that statistic.

### Known-answer checks (before real data)

1. A synthetic stream with a known Poisson fill process: for a single queue with arrival rate lam of executions and an initial queue of size n, M1 and M2 must produce a fill-time distribution matching the analytic Gamma(n) time within a Kolmogorov-Smirnov test at 1%.
2. M0 >= M2 >= M4 in fill count by construction on every stream (checked as an invariant, not a hypothesis).
3. M2 with zero latency on a hand-built L3 sequence with known answers (unit tests).

### Hypotheses (primary ones are Holm-corrected together over the five-test-day family; everything else is descriptive)

- **H3 (primary, fill ratio):** on `tight` tickers, fills under M2 are fewer than half of fills under M0 for the dev-tuned A-S at 1-tick offsets (median across test ticker-days); on `wide` tickers the M2/M0 ratio is above 0.8 because quotes sit inside the spread at the front of the queue. Fail: either ratio on the wrong side of its threshold.
- **H4 (primary, selection):** on `tight` tickers, mean 10-second adverse selection per fill is worse (more negative for the market maker) under M2 than under M0, for each of PPO and A-S dev-tuned. Sign prediction only.
- **H5 (primary, transfer):** the synthetic headline does not transfer. Under M2 at zero latency on test days, (a) the PPO episode-level mean/std ratio is below 3, and (b) the day-level 95% interval for PPO minus A-S (dev-tuned) mean episode P&L includes 0 or is below 0. Fail if the PPO ratio is at least 3 or PPO beats dev-tuned A-S with an interval above 0.
- **H6 (primary, latency):** P&L per fill degrades monotonically with latency, with under 10% of the zero-latency value lost up to 10 ms (the strategies requote once per second) and a visible loss at 100 ms. If P&L per fill is not positive at zero latency under M2, a collapse threshold is undefined and that is the result.
- **H7 (descriptive):** M3 reproduces M2's fill count within 25% on `tight` tickers. M1 under-fills M2.

Multiple testing: H3 to H6 are the only claims presented as hypothesis tests; Holm correction over them using day-level permutation or sign-flip p-values (5 test days limits the smallest attainable p-value to 1/32 for a one-sided sign-flip test, which is stated). Every other table is descriptive and labelled so.

## What would make me report a null or negative result

- If M2 P&L per fill is non-positive for every strategy at zero latency, the headline is "the synthetic edge does not survive queue realism in this data", reported with the assumption that decides it (queue model) and intervals, and not framed as a latency collapse.
- If the intervals across five test days are wider than the differences between strategies, the ranking is reported as not resolved by this sample.

## Stage 3 (stretch, no predictions until started)

Latency percentiles of the replay loop (p50/p95/p99/p99.9 with intervals), and the same replay on the Almgren-Chriss schedules from `execution-tca`. Any speedup claim requires a profile and a before/after on the same machine.

## AMENDMENT 2026-12-12 (after the dev-day reconciliation, before any test-day run)

Dev days (2019-01-30, 2019-03-27) were reconciled for all five tickers: 14.4 million in-window messages compared, 0 mismatches against the dict reconstruction in either engine, no halts or crossed books in window. What changed, and why:

1. **Executions now exercise the matching path.** The original text turned E/C into `modify_reduce`/`cancel`, which never runs the engine's matching code. Now, when the executed order is the head of its level and that level is the best on its side, the execution is replayed as a marketable IOC order for the executed size and the engine must produce exactly one trade against that order id, at that price and size (`exec_bad` counts violations). Otherwise it is reduced in place (counted as `reduce` path). This is still only the matching path for plain limit-vs-limit; STP, FOK and post-only are not exercised by exchange data and rest on the existing tests and the Quint spec.
2. **H1c missed on dev, restated for test.** Original H1c predicted at least 99.9% of E/C executions hit the head of the queue. On dev days the pooled rate is far lower, because C messages (executions at a price other than the displayed price, so not a price-time-priority event at the displayed level) mostly do not hit the head, and E messages hit it 98.9% to 99.9% depending on ticker. The 99.9% prediction is recorded as failed on dev. Test-day prediction, written after seeing dev: E head-hit rate at least 98.5% on every test ticker-day, and C head-hit rate below 50% pooled. Descriptive, no pass/fail weight.
3. Head-hit counts are reported per message kind (E and C separately).
4. Run manifests (git SHA, dirty flag, lobsim SHA, data SHA-256, seeds, config, wall time) are written with every result.

## AMENDMENT 2026-12-12 (before any tuning or Stage 2 run)

1. **Tuning objective.** The strategy section said the dev-tuned A-S and fixed-offset cells are chosen by "dev-day P&L per fill". P&L per fill relative to the mid at fill time is spread capture and rises with offset, so it would select the widest quotes and ignore post-fill drift and inventory. The objective is instead **mean marked episode P&L in ticks under M2 at zero latency, averaged over the two dev days and the tickers of the regime**, with at least 50 fills per dev ticker-day in the cell (cells below that are not eligible). Cells are chosen per regime (`tight`, `wide`), and A-S sigma is set per ticker to the mean realised 1-second mid-change standard deviation over the two dev days. Nothing has been run with these strategies yet.
2. **Regime assignment (rule from the original text, now computed on dev days).** Median quoted spread in ticks: INTC 1, MSFT 1, AAPL 2 (both dev days) = `tight`; AMZN 50 to 52, GOOGL 55 to 57 = `wide`. No ticker falls in `mid`.
3. **Stage 1 verdict (H1a, H1b, H1c), clean run 2 identical to run 1:**
   - H1a passes: 25,327,251 test-day messages compared across 25 ticker-days, 0 mismatches in either engine against the independent dict book, 0 bad engine executions on the matching path (about 1.0 million executions replayed as marketable orders), 0 unknown references. Dev days: 15,023,669 messages, 0 mismatches. Prediction "no engine bug" held. Scope of that statement: exchange data exercises only limit-vs-limit matching, resting, cancel and reduce; it does not exercise STP, FOK, post-only or market orders.
   - H1b: no halt or crossed-book message fell in the window for these tickers on these days, so both masks were empty. The mask machinery is covered only by synthetic tests.
   - H1c missed: the first-pass prediction (at least 99.9% pooled) failed on dev; the test-day prediction "E head-hit at least 98.5% on every ticker-day" failed on 5 of 25 (AMZN 2019-07-30 97.3%, AMZN 2019-10-30 97.5%, AMZN 2019-12-30 97.3%, GOOGL 2019-12-30 96.9%, MSFT 2019-12-30 96.9%); pooled E head-hit rate 99.11%. "C head-hit below 50% pooled" held (24.6%). Non-head E executions are not explained here; candidate causes (reserve or odd-lot handling, replaced-order priority) are untested.

## AMENDMENT 2026-12-12 (clarification, before any tuning or scored Stage 2 run)

Episode stop. "Episode ends early if |inventory| exceeds 20; inventory is marked to the mid at episode end" is read as: an early-stopped episode ends at the stop and is marked at the mid at the stop time, as the training environment terminates at the stop. A first implementation carried the stopped inventory unmanaged to the 1,000-second boundary; a smoke run on one MSFT dev day showed this made episode P&L mostly directional luck (all three episodes stopped at inventory 21 and were marked 1,000 s later), so it was corrected before any tuning or scored run. Per-episode time alive is reported next to episode P&L. Because stopped episodes are shorter, episode P&L is not comparable across strategies with very different stop rates; the stop rate and time alive are reported for every cell, and per-fill metrics are reported beside it.

## AMENDMENT 2026-12-12 (after the first dev grid, before any test-day Stage 2 run)

Written after seeing dev-day results of a first grid. Nothing on test days has been run for Stage 2.

1. **Bug fixed.** The last episode of a day ran about 400 s past its 1,000 s window because quotes stayed live after the final decision. Episodes now end exactly at `open + 23,000 s`; events after that are ignored. The first dev grid is discarded for that reason (dev run, never used for a scored claim).
2. **A-S baseline is degenerate in the original grid.** With realistic sigma the inventory skew `q * gamma * sigma^2 * tau` is far below one tick for gamma up to 1, so every cell is a fixed symmetric offset of about `1/kappa` dollars and gamma has no effect (dev table showed identical results across gamma). The same arithmetic holds in the synthetic environment (sigma 0.02, gamma 0.1, |q| <= 20 gives a skew under 0.001 ticks times tau), which supports the repo's own explanation that quantisation removes the A-S skew. A baseline with no inventory control is a weak comparator against an agent trained to control inventory, so the baseline set is widened before any scored run:
   - A-S grid becomes gamma in {0.1, 1, 10, 100, 1000} x kappa in {20, 50, 100, 200, 500}, sigma as before (25 cells).
   - New family `skew:k:c`: base offset k in 1..6 ticks, shifted by `round(c * inventory)` ticks toward flat, c in {0.1, 0.25, 0.5, 1.0} ticks per share (24 cells).
   - Fixed offsets k in 1..6 as before.
   - Selection per regime and family by the rule in the earlier amendment (mean marked episode P&L under M2 at zero latency on the two dev days, at least 50 fills per dev ticker-day).
   - PPO stays untuned on real data. The as-trained A-S (gamma 0.1, kappa 20, sigma 0.02) is kept as the repository's own baseline.
3. **Strategies in the scored comparison:** PPO, A-S as trained, A-S tuned, fixed tuned, skew tuned.

## AMENDMENT 2026-12-12 (dev selection done, before any test-day Stage 2 run)

1. **Fill-minimum fallback.** In the `wide` regime no cell reached 50 fills on every dev ticker-day (those names fill 15 to 70 times a day), so the eligibility rule left nothing to select. Rule added: if no cell of a family is eligible in a regime, the minimum is dropped for that family in that regime and the best cell by the same objective is taken; the selection output records which families were relaxed. Written after seeing that the rule was empty; the threshold itself was not tuned.
2. **Selected on dev (two days, noisy, recorded verbatim in `results/tuned.json`):**
   - `tight`: A-S gamma 0.1, kappa 50 (offsets equal fixed 2 ticks; dev P&L 25.7 ticks per episode); fixed k = 2; skew k = 2, c = 0.1 (eligible cell, dev P&L -11.0; a skew cell with 30 fills had 18.3 and was excluded by the minimum).
   - `wide`: A-S gamma 0.1, kappa 20 (equal to the as-trained A-S: offsets 5 ticks); fixed k = 5; skew k = 5, c = 0.1; all with a dev mean of 80.2 ticks per episode on 13 to 35 fills, which is not distinguishable from noise.
   - Dev reference: PPO -1.1 (tight), -73.5 (wide); as-trained A-S 2.6 (tight), 80.2 (wide).
3. **H3 clarification.** "Dev-tuned A-S at 1-tick offsets" is not a defined strategy when the tuned A-S sits at 2 or 5 ticks. H3 is evaluated for every strategy, and `fixed:1` is added to the scored set as the 1-tick reference. The primary H3 reading is the fixed 1-tick strategy.
4. Manifests mark a run dirty only if code paths (src, scripts, tests, heldout, specs, pyproject.toml, setup.py) have uncommitted changes.

## AMENDMENT 2026-12-12 (sanity check on dev data, before any test-day Stage 2 run)

A dev sanity run (fixed 2-tick quotes, MSFT 2019-03-27) showed M4 filling more often than M2 (703 vs 569 fills), which contradicts M4 being a lower bound. Cause: M4 as implemented fired when a price level emptied, which can happen with no executed volume reaching my order. Corrected definitions, which replace the earlier M4 text and add one rule to M1 to M3:

- **M4 (pessimistic bound):** a fill counts only on a trade-through: a resting order at a strictly worse price than mine is executed (for a bid at p, an execution of a resting bid below p; for an ask, above p), which proves my level was consumed.
- **Through-trade rule:** in M1, M2 and M3 as well, a trade-through also fills the virtual order. M0 already fills on any execution at or beyond my price.
- By construction the fill sets satisfy M4 contained in M2 contained in M0 for the same quote path (the invariant listed under known-answer check 2).

The dev selection run before this change is discarded and redone on the corrected code (it used M2 without the through-trade rule).

## AMENDMENT 2026-12-12 (second dev selection, on the corrected queue models; supersedes the numbers in the previous selection amendment)

The rerun after the through-trade fix changed the picture, notably in `wide`: quotes inside a 50-tick spread are the best price, so any execution at a worse price proves they would have been hit first. Fills in `wide` rose from 13 to about 1,500 per ticker-day, every `wide` cell is now eligible (the fill-minimum fallback was not needed), and `wide` dev P&L is large and negative for every strategy (about -1,700 ticks per episode) because those fills are overwhelmingly adverse. Dev selection, from `results/tuned.json`:

- `tight`: A-S gamma 1, kappa 100 (dev -14.0 ticks/episode); fixed k = 1 (-18.5); skew k = 2, c = 0.1 (-65.3). PPO -7.7, as-trained A-S -8.7. A cell with 8 fills and +2.3 (fixed 4) was ineligible under the 50-fill minimum.
- `wide`: A-S gamma 0.1, kappa 20 (-1,835); fixed k = 6 (-1,695); skew k = 6, c = 0.1 (-1,680). PPO -2,052, as-trained A-S -1,732.
- On `tight` dev every strategy is negative or indistinguishable from 0 on two days; the selected cells are the least-bad, not profitable ones. This is recorded before the test days are touched.

## AMENDMENT 2026-12-12 (Stage 2 verdicts on the five test days; written after the scored run, results in `results/stage2_test`, analysis in `results/stage2_analysis.json`)

Scored once, 25 test ticker-days, 270 runs each. Only the analysis script's tuned-`fixed` label was fixed after the run (on `tight` the tuned fixed offset is 1 tick, the same strategy as `fixed:1`, so it was missing from the table); no run was repeated or re-selected.

- **H3 MISSED on `tight`, held on `wide`.** `fixed:1` fills M2/M0, median over 15 tight ticker-days: 0.91 (range 0.72 to 0.99); 0 of 5 days under 0.5. Prediction was below 0.5. Wide: 1.0 (min 0.999), all five days above 0.8. Reading: on these three names at 1 and 2 ticks, quotes at one tick from mid are mostly inside or at the touch and the touch queue clears fast enough that queue position costs about 10% of fills for a 1-share order, not half.
- **H4 direction held, not significant.** Mean 10 s adverse selection (ticks per fill, M0 minus M2, positive means M2 worse): PPO +0.12 (one-sided sign-flip p = 0.25, 4 of 5 days positive), A-S tuned +0.08 (p = 0.0625, 4 of 5 days positive). With 5 days the smallest attainable p is 1/32, so Holm cannot reach 0.05 for H3 to H6; stated, not claimed.
- **H5 FAILED on `tight`; held on `wide`.** Under M2, latency 0, mean episode P&L in ticks: PPO -18.3 (day-bootstrap 95% CI -34 to -6), A-S tuned -64.6 (-93 to -36), as-trained A-S -22.1 (-41 to -4), fixed 1-tick -62.9, skew -92.6. PPO minus A-S tuned has CI 26 to 65 above 0 (5 of 5 days, p = 1/32), which is the registered fail condition. Part (a) held trivially: the PPO mean/std ratio is negative (-0.57 pooled), not above 3. Caveats that matter for how this is read: every tight strategy loses money; PPO wins by trading less (48 fills/hour vs about 245) and never hitting the inventory stop, while the dev-tuned cells hit the stop in 93% of episodes (the dev selection picked cells that were least bad on two days and did not carry over); PPO minus as-trained A-S has CI -8 to 15, includes 0. On `wide` PPO is worse than every A-S/fixed/skew cell on all five days (diff -140 to -409 ticks/episode), all strategies lose heavily, inventory stop rate about 43%.
- **H6 undefined at zero latency, as pre-registered.** Net 10 s P&L per fill under M2 at latency 0 is negative for every strategy (tight about -0.85 to -0.90 ticks, wide -18 to -22), so the 10% threshold has no meaning. Latency up to 100 ms changes it by under 1% for the A-S/fixed/skew rows; PPO moves -7% at 10 ms and is non-monotone at 100 ms (strategies requote once per second, so 100 ms is a small fraction of the decision interval). No collapse threshold can be reported.
- **H7 held.** M3/M2 fills median 1.03 (fixed:1), 1.03 (A-S tuned), 1.04 (PPO), inside 25%; M1/M2 0.87 to 0.88, so M1 under-fills M2.
- **Fill-set ordering (M0 >= M2 >= M4) is not exact across runs:** it held for every `tight` ticker-day at latency 0, but on `wide` M2 >= M4 held in only 60 to 80% of ticker-days depending on strategy. The ordering is guaranteed only for the same quote path; here strategies react to fills and the inventory stop truncates episodes, so paths differ. Fill counts therefore are not a clean monotone bound under stops; flagged for the blind audit.

## AMENDMENT 2026-12-12 (blind audit finding: quote mapping bug; the Stage 2 test verdicts above are withdrawn pending rerun)

A blind auditor (given only code, results and this file) found that `sim.py` mapped offsets to prices with `floor(mid/tick + 0.5)`. With a 1-tick spread the mid is half-integer, so offset 1 put the bid at the touch and the ask one tick behind it. On INTC and MSFT (1-tick spread 99% of the time on dev) the fixed 1-tick strategy and the tuned A-S (which selected offset 1) were buy-biased: M2 buy share 0.89 (INTC) and 0.72 (MSFT) against 0.50 for PPO, which drove the 93% inventory-stop rate and made the tight H5 comparison unfair. I confirmed the arithmetic in the code. Nothing else about the finding is in doubt, so:

- **Fix:** bid price = ceil(mid - k ticks), ask price = floor(mid + k ticks), so a 1-tick spread with offset 1 joins both touches; integer mids are unchanged. Known-answer test added.
- **Everything that depended on the old mapping is invalidated:** the second dev selection, the Stage 2 test run and the verdicts in the preceding amendment (H3 to H7). They are kept for the record under `results/superseded_quote_mapping/` and are not used by any claim. Stage 1 is unaffected (it does not use the strategy mapping).
- **Redo order:** dev grid on the dev days, selection, test run on the same five test days. The test days were already scored once under the buggy mapping; they are therefore no longer untouched, and this is disclosed. The H3 to H7 predictions above stay as registered and are scored again on the rerun, not rewritten after seeing it. To limit freedom, the only other changes are listed below and made before any new result is seen.
- **Selection rule change (audit finding 2):** the 50-fill minimum was applied to the weakest of six dev ticker-days, which forced the tuning toward the most aggressive offsets. New rule: a cell is eligible if its mean fills per ticker-day within the regime is at least 50. Objective unchanged (mean marked episode P&L under M2, latency 0 on dev).
- **Analysis changes (audit findings 3 and 4):** H5(a) is computed at episode level (mean over std of all episode P&Ls pooled over test ticker-days), not over ticker-day means; H3 is reported both as raw fills and as fills per second alive, because the inventory stop truncates episodes sooner under optimistic models; wide-regime M2/M0 near 1 is stated as a property of through-trade fills for quotes inside a wide spread, not as evidence about queue position.
- **Known limitations recorded now (audit findings 5 and 7):** Stage 2 replays against the independent dictionary book, not the Cython engine; Stage 1 validates the engines, not the replay. Strategy observations (mid change, trade sign) are not delayed by latency, only orders, cancels and fill notifications.

## AMENDMENT 2026-12-12 (third dev selection, on the symmetric quote mapping and pooled fill minimum; supersedes the second; recorded before the rerun on test days)

`results/tuned.json`, selected on the two dev days only:
- `tight`: A-S gamma 0.1, kappa 20 with per-ticker sigma (dev -11.4 ticks/episode); fixed k = 4 (-9.3); skew k = 6, c = 0.5 (-7.8).
- `wide`: A-S gamma 0.1, kappa 20 (-1,867); fixed k = 6 (-1,712); skew k = 6, c = 0.1 (-1,714).
- Every dev cell in both regimes has negative mean P&L; the selected cells are the least bad. The tuned `tight` baselines are now wide-offset, low-fill cells, so PPO is no longer compared against a forced-aggressive baseline; `fixed:1` stays in the scored set as the 1-tick reference.

## AMENDMENT 2026-12-12 (Stage 2 verdicts, rerun on the symmetric quote mapping; replaces the withdrawn verdicts; results in `results/stage2_test`, analysis in `results/stage2_analysis.json`, manifests git e3bdc62, clean)

Five test days, five tickers, 270 runs per ticker-day, scored after the third dev selection. The test days had been scored once before under the buggy mapping (disclosed above). Predictions are the ones registered originally.

- **H3 MISSED on `tight`, held on `wide`.** `fixed:1` M2/M0 fills, median over 15 tight ticker-days: 0.70 raw, 0.62 per second alive (range 0.52 to 0.89); no day under the 0.5 threshold. Direction is right (queue position costs a large share of fills) but the size prediction was too strong. Wide: 1.00 (min 0.999), all five days above 0.8; this is mechanical, since quotes inside a 50-tick spread are the best price and every execution behind them is a through-trade, so it says nothing about queue position there.
- **H4 NOT SUPPORTED.** 10 s adverse selection per fill, M0 minus M2 (positive means M2 worse), mean over five days: PPO -0.03 (one-sided sign-flip p = 0.63, 3 of 5 days positive), A-S tuned +0.03 (p = 0.34, 3 of 5 days positive). No evidence of the predicted selection effect.
- **H5 HELD.** Under M2, latency 0, mean episode P&L in ticks with day-bootstrap 95% CI. `tight`: PPO -21.3 (-41 to -7); A-S tuned -35.7 (-59 to -13), identical to the as-trained A-S because the tuned cell (gamma 0.1, kappa 20, per-ticker sigma) quotes the same offsets; PPO minus A-S tuned +14.3 (-3.8 to 36.8), includes 0, p = 0.22. Registered fail condition (PPO above dev-tuned A-S with interval above 0) not met. Episode-level mean/std ratio -0.24 over 345 episodes (below 3). Other baselines on tight: fixed k=4 -65.7, fixed 1-tick -107.0 (stop rate 0.52), skew k6 c0.5 -13.0, which is better than PPO (PPO minus skew -8.4, CI -18.5 to -1.5). So PPO does not beat the best baseline, and no tight strategy is profitable. `wide`: PPO is worse than every baseline on all five days (-128 to -407 ticks/episode), ratio -0.77 over 230 episodes.
- **H6 UNDEFINED at zero latency, as pre-registered.** Net 10 s P&L per fill is negative for every strategy and regime under M2 (tight -0.70 to -0.89 ticks, wide -18.6 to -22.6), so the 10% criterion has no meaning. Latency up to 10 ms moves it by 1% to 12% on tight (PPO 12% worse at 10 ms, A-S 6%) and under 1% on wide; effects are not monotone at 100 ms for several strategies. Strategies requote once per second, so these latencies are small against the decision interval. No collapse threshold is reported.
- **H7 HELD.** M3/M2 fills median 1.13 (fixed:1), 1.04 (A-S), 1.03 (PPO), all inside 25%; M1/M2 0.69 (fixed:1), 0.86, 0.86, so M1 under-fills M2.
- **Multiple testing.** With five test days the smallest attainable one-sided sign-flip p is 1/32, so no Holm-corrected test over H3 to H6 can reach 0.05; the H5 and H4 numbers above are descriptive intervals and uncorrected p-values.

## AMENDMENT 2026-12-13 (Stage 3 pre-registration; written before any Stage 3 number exists; dev days used only for the eta fit and sizing)

Quint, sanitizer and Stage 3 were added at the user's request after Stage 2 closed. Nothing below has been run yet.

**S3a, per-message latency of the replay engines.** Time the engine call for each in-window message (add, execute/reduce, delete, replace) with `perf_counter_ns` for `lobsim.engine._book` and `reference.py` separately, on the five tickers over two test days (2019-07-30, 2019-12-30), run when no other heavy job is running. Percentiles p50, p95, p99, p99.9 per engine with block-bootstrap 95% intervals (blocks of 10,000 consecutive messages, 1,000 resamples). The timer overhead is measured separately on an empty call and reported, not subtracted from the percentiles.
- **H8 (primary):** Cython p50 at least 3 times lower than the reference p50 (pooled over tickers). Fail otherwise.
- **H9 (descriptive):** p99.9 over p50 above 10 for both engines (a heavy tail from level creation, large sweeps and the allocator).
- No speedup claim is made beyond this before/after on the same machine with the same stream; no profile is attached, so the README says "measured ratio", not "speedup due to X".

**S3b, replay of Almgren-Chriss schedules (`execution-tca`).** A buy parent order of about $200,000 notional per ticker (shares = round(200000 / arrival mid)) is split over T = 1,800 s into N = 30 slices of 60 s using `ac_optimal_trajectory` with kappa*T in {0 (TWAP), 1, 2, 4}; risk aversion is computed from the target kappa, sigma (dev realised 1 s sigma) and eta tilde. Each slice is a marketable buy that walks up to 10 ask levels of the recorded book at the slice time; the book is not changed by the order (no impact on later flow, so costs are a floor), unfilled shares are carried to the next slice, and anything unfilled at T is reported as non-completion, not priced. Starts: every 30 minutes from 10:00 to 15:00 (11 per ticker-day). Shortfall in basis points of the arrival mid at the start time, volume-weighted over filled shares. eta (temporary impact per share per share/second) is fitted on the two dev days from single slices of varied size and the AC model predicted cost is `eta * sum(v^2) / dt`.
- **H10 (primary):** mean shortfall is lowest for TWAP and increases monotonically with kappa*T, because front-loading concentrates sweeps in the convex part of the book. Fail if any adjacent pair is out of order on the pooled five-test-day mean, or TWAP is not lowest.
- **H11 (primary):** the fitted AC temporary-impact model predicts the realised shortfall increase from TWAP to kappa*T = 4 within a factor of 2 (ratio of predicted to realised increase between 0.5 and 2). Prior: fails (60%), since displayed depth is not linear in slice size.
- **H12 (descriptive):** completion fraction at T is 100% for every schedule on tight names; on wide names slices are small relative to depth so completion is also expected to be 100%. Any shortfall is reported.
- Descriptive only: spread of shortfall across starts; no claim about timing risk because the replay has no impact and realised paths are single draws.
- Day-level bootstrap intervals (5 test days) and exact sign-flip p-values, uncorrected, with the 1/32 floor stated.

**H2 wording (Quint).** Apalache reports whether an invariant holds to a given depth but not a reachable-state count, so "at least 50,000 distinct states" is evaluated on the states visited by the random-simulation traces that are also replayed against both engines (counted explicitly), and the symbolic check is reported as "no counterexample up to depth N". This is a change to how the number is obtained, made before the large run's count was inspected.

## AMENDMENT 2026-12-13 (S3b metric, before any test-day Stage 3 run)

A first look at one dev ticker-day (AAPL 2019-01-30, four starts) showed that shortfall against the arrival mid is dominated by the price drift over the 30 minutes (values from -27 to +35 bps), which has nothing to do with how the schedule sweeps the book. H10 as written would then be decided by drift. Change, made before any test-day output exists: **H10's primary metric is execution cost against the mid at each slice time**, volume-weighted over filled shares, in bps of the arrival mid: sum of filled shares times (average fill price minus slice mid) divided by filled shares times arrival mid. Shortfall against the arrival mid is reported as a descriptive column only, with its spread across starts. H10's prediction and fail rule are otherwise unchanged. H11 uses the same cost definition in dollars.

## AMENDMENT 2026-12-14 (S3a run conditions, before the timing run)

The S3a timing run could not wait for an idle machine: the unbounded Apalache depth-6 check (one JVM, up to 4 GB heap) is still running, and its runtime is unknown. The timing run goes ahead concurrently on a 20-core machine with that JVM and nothing else heavy, and the README states this. The timed call is the replay adapter's call into each engine (engine call plus the Python bookkeeping that is the same for both), not the bare engine call. H8 and H9 and their thresholds are unchanged.

## AMENDMENT 2026-12-14 (Stage 3 verdicts and Quint replay result; results in `results/latency.json`, `results/ac_analysis.json`, `results/spec_replay.json`)

**S3a (two test days, five tickers, 8.82M messages per engine, timing taken while the Apalache JVM ran).** Adapter call per message, p50 / p95 / p99 / p99.9 with block-bootstrap 95% intervals: Cython 9.2 us (8.9 to 9.5) / 32 us / 62 us / 293 us (280 to 303); reference 27.7 us (27.2 to 28.1) / 107 us / 192 us / 659 us (642 to 677). Timer overhead p50 0.4 us, resolution 0.1 to 0.2 us, not subtracted.
- **H8 MISSED by a hair.** Ratio of p50s is 2.996 (2.970 to 3.022): the point estimate is under the registered 3 and the interval straddles it, so the honest reading is "about 3x, not distinguishable from the threshold". The ratio is compressed because both timings include the same Python bookkeeping in the adapter; the bare engine ratio is larger and was not measured. At p99.9 the ratio is 2.25 (2.20 to 2.33).
- **H9 HELD.** p99.9 over p50 is 31.7 for Cython and 23.8 for the reference.
- No claim is made about why the Cython path is faster; there is no profile.

**S3b (five test days, five tickers, 11 starts per ticker-day, 1,100 parent orders per schedule; no impact on later flow, so costs are a floor).**
- **H10 HELD.** Pooled execution cost against slice mid, bps of arrival mid: TWAP 1.09 (0.99 to 1.18), kappa*T 1: 1.10, 2: 1.11, 4: 1.16 (1.04 to 1.26). Every adjacent step is positive on 5 of 5 days (one-sided sign-flip p = 1/32 each, uncorrected, the floor with five days); TWAP is lowest. The effect is small: 0.06 bps from TWAP to kappa*T = 4. On tight names 0.63 to 0.66, on wide 1.79 to 1.89.
- **H11 HELD, against my prior.** Fitted temporary-impact model (eta from two dev days) predicts a TWAP to kappa*T = 4 cost increase of $449 against $347 realised, ratio 1.29, inside 0.5 to 2. By ticker the ratio is 0.72 (AAPL), 0.46 (MSFT), 0.54 (INTC), 1.49 (AMZN), 1.89 (GOOGL): MSFT is just outside the band on its own. A fit on two days with a linear form and five free slopes has room to land near the realised value; this is not independent evidence that the AC model describes impact.
- **H12 HELD.** Completion 100% for every schedule on every start.
- Descriptive: spread of shortfall against the arrival mid across starts falls with front-loading (15.0 bps std for TWAP to 9.2 for kappa*T = 4), while its mean is flat (1.94 to 1.87 bps) and is dominated by drift. A real timing-risk benefit is plausible but this replay (single price path per start, no impact) cannot establish it.

**H2 (Quint), partial.** 20,000 random traces from the final spec (240,000 transitions, trades in 8,491, STP cancellations in 2,003) replayed against `_book.pyx` and `reference.py`: 0 mismatches in events or book state (including queue order) for both engines, 69,889 distinct full states visited (18,666 distinct on book, id counter and STP mode only), 0 invariant violations in simulation. Mutation check: of three deliberate spec bugs, two were caught by the invariants; the third (FOK pre-check ignoring `cancel_oldest`) passes the invariants and was caught by replay only at 20,000 traces (21 mismatches in 240,000 transitions), not at 3,000. Apalache result is added when the run ends.

## AMENDMENT 2026-12-14 (Apalache interim, written before the repository was made public)

`quint verify --max-steps=6` on the final spec (started 2026-12-13 23:41, no time limit) reports all invariants holding at states 0 to 4 (checked 2026-12-14 00:38) and is working on depth 5. Until it finishes the only claim is "no counterexample up to depth 4"; the 2-day kill criterion (depth 6) has not expired. This entry is replaced by a dated one with the final outcome.

## AMENDMENT 2026-12-14 (Apalache final outcome)

`quint verify --max-steps=6 --invariant=allInvariants` on the final spec (started 2026-12-13 23:41, no time limit) finished at 2026-12-14 15:13 local time with `The outcome is: NoError` and `[ok] No violation found (55949966ms)`, about 15.5 hours of wall clock. All five invariants held at every state from 0 to 6. The H2 depth criterion (depth at least 6, inside the 2-day kill window) is met. The 50,000-state part of H2 is evaluated on simulation traces, as amended earlier. The interim entry above is superseded. The claim is bounded: no counterexample up to depth 6 for the spec's small instance (at most 3 resting orders, prices 1 to 3, quantities 1 to 3, 3 traders, matching loop capped at 4 iterations), not a proof for unbounded books.

