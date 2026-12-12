# Restated scope (Stage 0, 2026-12-12)

U2 `LOBReplay` replays real exchange message data (LOBSTER free samples) through the existing Cython engine and its pure-Python reference, reconciles the book against LOBSTER's own snapshots message by message, and then uses the same stream to measure how the fills and adverse selection of the existing synthetic-trained PPO market maker and an Avellaneda-Stoikov baseline change with the queue-position assumption and the cancel/replace latency. Results are fills, P&L per fill and adverse selection per fill with block-bootstrap intervals, shown as a function of the assumptions, not a headline Sharpe.

## Kept

| Item | Why |
|---|---|
| Stage 1 reconciliation | Most defensible deliverable; measurable (match rate, first divergence, classified mismatches). |
| Stage 2 queue x latency sensitivity | The question the plan was after; reported as sensitivity bounds. |
| Known-answer test of the queue model on a synthetic stream | Required before touching real data. |
| Independent held-out check for the engine (separate agent writes adversarial message sequences) | Same process that improved U1. |
| Stage 3 latency percentiles (stretch) | Only if time allows, only with profiling-verified claims. |

## Dropped

| Item | Why |
|---|---|
| Quint/TLA+ spec of FOK x STP | A spec would check quantity conservation and all-or-nothing under STP. `reference.py` is already an independent implementation with a differential test on random streams, and `test_engine_stp.py` and `test_engine_invariants.py` already assert these invariants. A spec I write alone encodes my own reading of the same semantics. If Stage 1 finds an FOK/STP bug, I add a regression test, not a spec. |
| Deterministic simulation testing harness | The replay is deterministic by construction (no randomness except bootstrap seeds). A bit-exact two-run check is one test, not a harness. Fault injection of dropped and reordered fills has nothing to inject into without a live OMS. |
| ASan/UBSan job | Cython plus sanitizers needs preloaded runtimes and gives a binary "clean" result unrelated to the question. Reconsider as a stretch item in CI only; no claim until it runs. |
| Retraining PPO inside the replay environment | Only if time allows. Evaluating a policy trained on a different environment is a transfer test; I will label it as one. |
| Rewriting the engine for a speedup | Not before profiling. |

## Facts found that change the plan

1. **No PPO checkpoint in the git repo.** `rl-market-maker` has no `models/` directory; the checkpoints are in the older, non-git `ReinforcementLearningMarketMakingAgent\models\` (final plus 20 intermediate files). I have to verify that its training config equals the `rl-market-maker` one before using it.
2. **The agent's observation is in synthetic units.** Mid change (sigma 0.02 per step), a spread feature and inventory/20 are fed to the policy; real mid changes per event are on a different scale. The mapping from replay state to observation, and its step definition, must be fixed in `HYPOTHESES.md` before running. Out-of-distribution inputs are a fairness issue and will be flagged, with A-S given the same state.
3. **Offsets are in ticks from mid, and the quote is 1 share.** On wide-spread tickers this quotes inside the spread. Results are split by spread regime.
4. **lob-simulator README discrepancy is resolved.** Re-running `default.yaml`, 50,000 steps, seed 42 at HEAD gives P&L 85.2 and informed drift 0.018/0.017/0.060. The README's 99.42 and 0.031/0.089/0.142 matched nothing and are replaced (local commit 55ef9fa in `lob-simulator`, not pushed). The committed `results/summary.json` (P&L 508.1, 24,641 fills) matches the drifts but not the P&L; across-seed sd is about 85 so the P&L difference is plausible variation from an earlier build, but I did not establish which.
5. **Data not yet in hand.** See `DATA_INVENTORY.md`.

## AMENDMENT 2026-12-12 (later): Quint and the simulation harness are back in, narrowed

The user decided to keep both. Dropping them was my recommendation, not a constraint. Each now has a job I can measure and a kill criterion.

**Quint spec (`specs/lob_matching.qnt`).** What it can check that the existing tests cannot: exhaustive small-scope coverage. Hypothesis samples random streams; a bounded model check enumerates every operation sequence up to length N over a small universe (2 to 3 prices, 2 sizes, 2 traders, all TIF x post-only x STP combinations) and checks four invariants on every reachable state: quantity conservation, FOK all-or-nothing, no self-trade under any STP mode, no crossed book. Spec traces (ITF) then drive both `_book.pyx` and `reference.py` as model-based conformance tests.
- Limits to state in the README: the spec is written by the same person who wrote the engine semantics, so it checks internal consistency and exhaustiveness, not that the semantics match any exchange. Bounded depth is not a proof.
- Kill criterion (pre-registered in HYPOTHESES.md): if after a fixed budget of 2 working days the spec does not run under `quint` at depth >= 6, it is dropped and the README says so. A clean run is reported as "no counterexample up to depth N, S states", never as verified correct.
- Quint needs Node; `node` and `npm` availability is checked first.

**Simulation harness (`src/lobreplay/sim.py`).** It is the Stage 2 engine, not a separate deliverable: a single-threaded event loop with one seeded PRNG that replays the exchange stream, delays my quotes and cancels by a latency draw, and can drop or reorder fill notifications and disconnect the strategy, with an order-state reconciliation check after each fault. What I measure: (a) two runs with the same seed are byte-identical in the event log (test), (b) strategy-side order state equals engine order state after every injected fault (invariant, counted), (c) the latency sweep is produced by this loop.
- Kill criterion: if the reconciliation invariant cannot be stated precisely enough to test, the fault-injection part is cut and only the latency loop stays.

**ASan/UBSan** remains dropped unless time allows, and nothing is claimed about it.
