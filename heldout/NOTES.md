# Held-out LOB cases: assumptions and ambiguities

Derived from PROJECT.md only. Cases whose `ambiguous` list is non-empty carry the tags below; report them separately.
Not run against the engine. Hand expectations were cross-checked only against oracle.py (my own model).

Conventions the harness must map: side is the string 'buy'/'sell'; exceptions may come from Order construction or from submit/cancel/modify (either counts); on any exception the book must be unchanged.

- A1 trader_id 0 means "no STP". Spec never says this (it came from the task brief). Assumed: 0 never self-matches in any mode; default trader_id=0 on both sides therefore trades. Tagged on trader_zero_* cases and long_09/long_10.
- A2 FOK pre-check under STP. Spec: "counts only liquidity the order could actually take". Assumed: cancel_newest and cancel_both stop counting at the first own resting order in price-time order (the aggressor would be cancelled there); cancel_oldest skips own orders (they get cancelled) and keeps counting. Own orders beyond the limit price are irrelevant. Tagged on fok_stp_* cases whose result depends on this.
- A3 A failed FOK under STP has no side effects (own resting orders are not cancelled, no trades). Spec says all-or-nothing but not explicitly about STP cancels. Tagged on failing fok_stp_* cases.
- A4 modify_reduce edge cases are unspecified: unknown/filled id -> KeyError; new_qty <= 0 -> ValueError (not an implicit cancel); new_qty >= current -> ValueError (equal is not a silent no-op); float -> TypeError. Successful strict reduction keeps queue position (assumed from the name and brief). Tagged on modify_* error cases.
- A5 post-only crossing own resting order under STP: assumed the post-only reject happens before any matching/STP, so the resting order is not cancelled.

Other readings assumed but judged determined enough not to tag:
- STP semantics: cancel_newest drops the aggressor remainder and keeps the resting order; cancel_oldest removes the resting order and the aggressor continues (and its GTC remainder may rest); cancel_both removes both and the aggressor remainder never rests. Trades made before the self-match stand. Self-match only triggers for a resting order the aggressor would actually reach (within limit price, in priority order).
- Trade price is the passive order's price.
- Market orders never rest; remainder expires. IOC/market/FOK leftovers expire (not on the book, cancel() of them returns False).
- Post-only crossing includes a locked price (limit equal to best opposite). Post-only reject is a market outcome (no exception, no trades) and does not reserve the id.
- post_only combined with ioc/fok is not tested (spec says post_only is for GTC limits); the oracle ignores post_only for non-gtc, and generated cases never combine them.
- Duplicate-id check applies to market orders too, and against live ids on either side.
- Invalid values: qty<=0 or price<=0 -> ValueError; float/str/None -> TypeError; outside int64 -> OverflowError; -2**63 is in range so it is a ValueError. bool is never used.
- Level total_qty near int64 limits: only totals up to 8e18 are tested; sums past 2**63-1 are deliberately not tested.
- Generated cases (long_01..long_10, 57 to 98 ops) use oracle.py; they avoid ambiguous modify inputs (only strict reductions on live orders) but do include unknown-id cancels, duplicate live ids and invalid qty/price.
