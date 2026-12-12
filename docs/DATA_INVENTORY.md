# Data inventory and reality check (Stage 0, 2026-12-12)

Status: **no LOBSTER file has been obtained yet.** lobsterdata.com is a client-side app; plain HTTP fetches return a 457-byte HTML shell and the Chrome extension was not connected, so I could not read the sample page or download the sample zips. Everything below marked (secondary) comes from a third-party reader script that quotes LOBSTER's format notes; (unverified) is my recollection and must be checked on the real files.

## File format (secondary)

- Two CSVs per ticker-day: `message` and `orderbook`, no header.
- Message columns: time (seconds after midnight), event type, order id, size, price (dollars x 10000), direction.
- Event types: 1 new limit order, 2 partial cancellation, 3 full deletion, 4 execution of a visible order, 5 execution of a hidden order, 7 trading halt indicator. Type 6 (cross trade) and the halt price conventions are not in the source I could read (unverified).
- Direction is the side of the resting limit order: an execution of a sell order (-1) is a buyer-initiated trade.
- Orderbook columns per level: ask price, ask size, bid price, bid size, repeated to the requested depth. The orderbook row at line k is the book after message k.
- Placeholder values for empty levels: not stated in what I read (unverified).
- Free sample naming (secondary): `LOBSTER_SampleFile_<TICKER>_2012-06-21_<levels>.zip`, levels 5 in the reader's example. I recall five tickers (AAPL, AMZN, GOOG, INTC, MSFT) on that single day at 1, 5 and 10 levels (unverified).

## What the sample size can and cannot support

Assuming the sample is what I recall (5 tickers, one day, 2012-06-21):

- One day. Zero independent days. Time blocks inside a day (for example 30-minute blocks, 13 per ticker-day) are the only resampling unit, and intraday blocks are dependent (volatility, news, the same market-wide events). Five tickers on the same day share the market factor, so they are not five independent samples either.
- A Sharpe ratio from one day is not a result. I will report fills, P&L per fill, adverse selection per fill and block-bootstrap intervals, and say plainly when intervals are too wide to rank two strategies.
- The agent quotes 1 share at 1 to 6 ticks from mid. AAPL, AMZN and GOOG in 2012 had spreads of many ticks, so such quotes sit inside the spread and lead their price level (queue ahead = 0 by construction). INTC and MSFT were tick-constrained (spread of about 1 tick), where queue position matters. The two groups answer different questions and will be reported separately, with the grouping fixed before looking at results.
- Any dev/test split is across tickers or time blocks within the single day, not across days. Tuning on one ticker and scoring on others shares the day's market regime. This limits what "out-of-sample" can mean and goes in the README limits.

## Whether own-order queue position is recoverable

- Visible orders: yes. Message rows carry order ids, so the sizes resting ahead of a hypothetical order at its joined price level can be tracked exactly through cancels and executions of known ids.
- Not recoverable: orders resting before the first message (the sample starts with a non-empty book; messages can reference ids never seen submitted), hidden liquidity (type 5 executions do not reduce visible queue), and the effect of my own order on others.
- Expected reconciliation conventions to test, not assumed: unknown ids at the start of day, executions of orders submitted before the window, type 5 and 7 rows not changing the orderbook file, price levels beyond the displayed depth entering the window.

## Data handling

- Files are not committed or redistributed (LOBSTER terms). The repo records SHA-256 checksums and fetch instructions only. I have not read the terms page; I will ask the user to confirm the terms before any publication of derived tables.

## What I need from the user

Download the free sample zips (all tickers, the 10-level versions if offered) from the LOBSTER site into `lobreplay\data\raw\` and tell me. Downloading from that site needs a browser. I will compute checksums and fill in the real sample sizes here.

## AMENDMENT 2026-12-12 (later): LOBSTER free sample is not available

Read in a real browser: lobsterdata.com/home offers sign-in portals (individual, institute, student at 0.1 LDC/MB, conference and institution trials) and a "Book Sample Data" form that is only for owners of the book "Trades, Quotes and Prices" (purchase proof, emailed time-limited link). The `DataSamples.php` page renders empty. I found no free public sample. The sample-file facts above (5 tickers, one day) are therefore my recollection of an older offer and may no longer be obtainable. I did not fill in any form or create an account.

### Free alternative with many independent days: Nasdaq TotalView-ITCH 5.0 daily files

`https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/` is a public directory of full-market, order-level (L3) files with md5 sums. Listing read on 2026-12-12 (gz sizes):

| File | Size |
|---|---|
| 01302019.NASDAQ_ITCH50.gz | 4.76 GB |
| 03272019.NASDAQ_ITCH50.gz | 5.51 GB |
| 07302019.NASDAQ_ITCH50.gz | 3.66 GB |
| 08302019.NASDAQ_ITCH50.gz | 4.08 GB |
| 10302019.NASDAQ_ITCH50.gz | 3.87 GB |
| 12302019.NASDAQ_ITCH50.gz | 3.52 GB |
| 01302020.NASDAQ_ITCH50.gz | 5.60 GB |

The directory also lists newer files (S-prefixed names, 4.7 to 17.9 GB each, mostly contiguous days) that I have not examined, and 2018 md5 files without data.

What this gives and costs:
- Seven days spread over 13 months is the first sample that can support day-level resampling. Seven is still small; intervals will be wide and the README will say so.
- ITCH carries order ids, adds, executes (with and without price), cancels, deletes, replaces, non-displayed trades and halts: the same information LOBSTER is built from, so exact visible-queue position is recoverable.
- There is no LOBSTER-style snapshot file, so Stage 1 cannot be "match LOBSTER's orderbook file". It becomes: (a) Cython engine vs `reference.py` vs an independent third-party reconstruction (itch-book or similar) on the same messages, (b) ITCH self-consistency checks the engine must satisfy (execution hits the order at the front of its level at its price, executed size <= resting size, no crossed book outside auctions, replace semantics), (c) every disagreement classified. This is weaker as ground truth than an exchange-published snapshot and must be described that way.
- I need a streaming ITCH 5.0 parser (spec PDF is public, 1.2 MB). Plan: Cython, filter to a chosen ticker set by stock-locate, write per-ticker per-day parquet. Not committed; checksums only.
- Download needs the user's explicit OK per the project rules: 7 files, about 31 GB, from emi.nasdaq.com, 322 GB free on P:.

## Acquired data (2026-12-12)

Seven files downloaded from `emi.nasdaq.com/ITCH/Nasdaq ITCH/`; the server's `.md5sum` files return 404, so integrity is `gzip -t` (all seven pass) plus the SHA-256 values in `docs/data_checksums.txt`. Sizes match the directory listing. All five fixed tickers (AAPL, MSFT, INTC, AMZN, GOOGL) are present on all seven days. The extraction keeps messages for those five stock locates only (`scripts/02_extract.py`); each day has 150 to 420 million messages in total and 4.5 to 8 million kept rows. Raw files and extracted arrays are not committed.
