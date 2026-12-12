# Prior art (Stage 0, 2026-12-12)

Method: web search plus page fetches of READMEs and docs. I did not read source code or run any tool below. Fetch summaries were produced by a small model, so quoted details are second-hand. "Search-only" means I saw a snippet and never opened the page.

## What exists

| Item | What it does | Evidence seen | Not verified |
|---|---|---|---|
| hftbacktest (nkaz001) | Backtester with queue-position-aware fills and feed/order latency models. `RiskAverseQueueModel` advances your position only on trades at your price; `ProbQueueModel` and variants (power, log) also let the queue ahead shrink, with a probability that depends on relative position. An L3 FIFO model takes position directly from order-level data. | L3 tutorial compares the FIFO model with a probabilistic model on one grid strategy (CME BTC future, 6 days, 100 us latency each way). Runtime reported, P&L shown as a plot only. Probability-model tutorial compares three variants on one day. No backtest-vs-live numbers. | Exact probability formulas. Size of the L2-vs-L3 P&L gap. LOBSTER ingestion: docs show its own npz event format and no LOBSTER mention, but I did not search the issue tracker. |
| lobster-l3-orderbook-reconstructor | `LobsterSim` takes a message file and an optional LOBSTER orderbook file, documented as "used solely in debugging/testing to ensure matching between reconstructed and expected". Has a `MatchingError`, handles hidden execution and halt event types. | None: no accuracy numbers on the pages I saw. | How strict the check is, what happens on type 5 and halts, whether it reports a match rate. |
| callamd/orderbook | C++ book with LOBSTER, PITCH and AlgoSeek parsers, Rust and Python bindings. About 4 us per message ("initial tests"). | Speed claim only. | Any validation against LOBSTER orderbook files. |
| itch-book | NASDAQ ITCH 5.0 replay, exports LOBSTER-format CSVs. Reports replay reproducing its own BBO, 99.7-99.9% top-of-book agreement with Databento mbp-1, no crossed books. | See left. | A check against real LOBSTER files. |
| MeatPy | ITCH 5.0 book reconstruction library with a JOSS paper. | Search-only. | Everything. |
| ABIDES, minABIDES | Agent-based simulators with latency models; search snippets say market replay or LOBSTER use exists. | README opened, no replay or queue content in it. | Everything about replay and queue handling. |
| nautilus_trader | L1/L2/L3 books, own-order book. | Order-book concept page has no queue-position content. | Its backtest fill model. |
| Moallemi and Yuan (2017), "A Model for Queue Position Valuation" | Dynamic model of queue-position value in large-tick stocks; value is of the order of the spread. | Search snippet. | Paper not opened. |
| Guo, Ruan, Zhu (arXiv 1505.04810) | Fluid and diffusion limits of order-position dynamics. | Abstract. | Body. |
| Huang, Lehalle, Rosenbaum (arXiv 1312.0563) | Queue-reactive model, proposed as simulator and for TCA. | Abstract. | Whether it tests fill fidelity. |
| Cont, Stoikov, Talreja (2010); Maglaras, Moallemi, Zheng (2021) | Poisson per-level queue model; multi-venue queueing. | Search-only. | Not opened. |
| Lalor and Swishchuk (arXiv 2409.12721) | Reports that fill-probability and adverse-fill modelling change simulated market-making results (futures). | Abstract. | Magnitude. |
| Albers et al. (arXiv 2502.18625; Quant. Finance 2025) | Live crypto experiments: fills worse than a book-snapshot prediction for takers; negative correlation between maker fill likelihood and post-fill return. | Abstracts. | Numbers. |
| Fabre and Ragel (arXiv 2307.04863) | Neural fill-probability estimate that depends on book state. | Abstract. | Numbers. |

I could not find the work I had been asked to look for under the names "Rigtering" and "Kostas" on queue position. It may be a misspelling. It is not cited here.

## What U2 adds, stated narrowly

1. **A published reconciliation accounting.** Every message of a LOBSTER file replayed through an exchange-style matching engine and compared with LOBSTER's own orderbook file to the displayed depth, with an exact match rate, the first divergence, a root cause for every mismatch class, and an explicit mask for unsupported events. The reconstructor above has an optional check; I saw no published rates, no accounting of the quirks, and no engine bugs reported.
2. **A queue-model sensitivity table on equities with ground truth.** Same strategies, same stream, queue models from optimistic to exact FIFO, crossed with a cancel-latency sweep, with P&L per fill and adverse selection per fill. LOBSTER carries order ids, so exact FIFO position is recoverable for visible orders, which gives a reference for the probabilistic models. hftbacktest's tutorials compare models only as plots on futures, and I saw no joint model-by-latency grid.
3. **A concrete reality check of one specific claim** (the synthetic PPO result in `rl-market-maker`), reported as a function of the assumptions that decide it.

## What U2 does NOT add

- No new queue model. I implement the standard bounds (touch, FIFO, risk-averse, probabilistic) and report them as sensitivity, not as a better estimator.
- No claim that exact FIFO equals live fills. Hidden orders, order-size market impact, other participants reacting to my quotes and latency to the exchange are absent from replay.
- No speed claim over hftbacktest or callamd/orderbook unless Stage 3 profiling shows one.
- No claim that a reconstructor or replay tool is missing. Absence of search results is not proof of absence.

## Wording rules for the README

- "Replay with queue-position model" is a known method (hftbacktest and others). Differentiate on the measurement.
- Say "I did not run hftbacktest" unless Stage 2 does run it as a cross-check. If it runs, configure its queue models competently and report its results next to mine.
- Never present an adversarial queue assumption as a finding.
