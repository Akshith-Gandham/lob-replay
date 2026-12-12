# Held-out adversarial cases for the LOB engine, derived from PROJECT.md only.
#
# CASES is a list of dicts: name, stp_mode, ops, expect, ambiguous, generated.
#   ops    : ("limit", id, side, price, qty, trader, tif, post_only)
#            ("market", id, side, qty, trader)
#            ("cancel", id)
#            ("modify", id, new_qty)           side is 'buy' or 'sell'
#   expect : {"steps": [one dict per op]}; each step has
#            "trades" -> [(price, qty, aggressor_id, passive_id)]   (submit / successful modify)
#            "cancel" -> bool                                      (cancel)
#            "exc"    -> 'ValueError' | 'KeyError' | 'TypeError' | 'OverflowError'
#                        (raised by Order construction or the call; book must be unchanged)
#            plus "bids" and "asks": [(price, total_qty, order_count)] best first, after the op.
#   ambiguous : list of tags (see NOTES.md); empty list = believed fully determined by spec.
#
# The hand-written cases (generated=False) carry expectations derived by hand.
# The cases with generated=True (the last 10, 30+ ops each) get their expectations by
# running oracle.run() (an independent plain-Python model), at import time.
import random
from oracle import run, Model, apply


def B(i, px, q, tr=0, tif="gtc", po=False):
    return ("limit", i, "buy", px, q, tr, tif, po)


def A(i, px, q, tr=0, tif="gtc", po=False):
    return ("limit", i, "sell", px, q, tr, tif, po)


def MB(i, q, tr=0):
    return ("market", i, "buy", q, tr)


def MS(i, q, tr=0):
    return ("market", i, "sell", q, tr)


def s(trades, bids, asks):
    return {"trades": trades, "bids": bids, "asks": asks}


def c(res, bids, asks):
    return {"cancel": res, "bids": bids, "asks": asks}


def x(exc, bids, asks):
    return {"exc": exc, "bids": bids, "asks": asks}


CASES = []


def case(name, stp, ops, steps, amb=()):
    assert len(ops) == len(steps), name
    CASES.append({"name": name, "stp_mode": stp, "ops": ops, "expect": {"steps": steps},
                  "ambiguous": list(amb), "generated": False})


N = "none"
NEW, OLD, BOTH = "cancel_newest", "cancel_oldest", "cancel_both"

# ---- basic matching -------------------------------------------------------
case("rest_bid_only", N, [B(1, 100, 5)], [s([], [(100, 5, 1)], [])])
case("rest_ask_only", N, [A(1, 100, 5)], [s([], [], [(100, 5, 1)])])
case("full_cross", N, [A(1, 100, 5), B(2, 100, 5)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])])
case("price_improvement_buy", N, [A(1, 100, 5), B(2, 105, 3)],
     [s([], [], [(100, 5, 1)]), s([(100, 3, 2, 1)], [], [(100, 2, 1)])])
case("price_improvement_sell", N, [B(1, 100, 5), A(2, 95, 3)],
     [s([], [(100, 5, 1)], []), s([(100, 3, 2, 1)], [(100, 2, 1)], [])])
case("partial_fill_remainder_rests", N, [A(1, 100, 3), B(2, 101, 5)],
     [s([], [], [(100, 3, 1)]), s([(100, 3, 2, 1)], [(101, 2, 1)], [])])
case("fifo_same_level", N, [A(1, 100, 2), A(2, 100, 2), A(3, 100, 2), B(4, 100, 5)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 4, 2)]), s([], [], [(100, 6, 3)]),
      s([(100, 2, 4, 1), (100, 2, 4, 2), (100, 1, 4, 3)], [], [(100, 1, 1)])])
case("sweep_exact_boundary_no_rest", N,
     [A(1, 100, 2), A(2, 101, 3), A(3, 102, 4), B(4, 102, 5)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (101, 3, 1)]),
      s([], [], [(100, 2, 1), (101, 3, 1), (102, 4, 1)]),
      s([(100, 2, 4, 1), (101, 3, 4, 2)], [], [(102, 4, 1)])])
case("sweep_limit_stops_remainder_rests", N,
     [A(1, 100, 2), A(2, 101, 3), A(3, 102, 4), B(4, 101, 6)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (101, 3, 1)]),
      s([], [], [(100, 2, 1), (101, 3, 1), (102, 4, 1)]),
      s([(100, 2, 4, 1), (101, 3, 4, 2)], [(101, 1, 1)], [(102, 4, 1)])])
case("sweep_all_levels_then_rest", N, [A(1, 100, 1), A(2, 101, 1), B(3, 105, 5)],
     [s([], [], [(100, 1, 1)]), s([], [], [(100, 1, 1), (101, 1, 1)]),
      s([(100, 1, 3, 1), (101, 1, 3, 2)], [(105, 3, 1)], [])])
case("level_aggregation_sorted", N,
     [B(1, 100, 2, 1), B(2, 100, 3), B(3, 99, 4), B(4, 101, 1), A(5, 105, 2), A(6, 104, 1), A(7, 105, 3)],
     [s([], [(100, 2, 1)], []), s([], [(100, 5, 2)], []),
      s([], [(100, 5, 2), (99, 4, 1)], []), s([], [(101, 1, 1), (100, 5, 2), (99, 4, 1)], []),
      s([], [(101, 1, 1), (100, 5, 2), (99, 4, 1)], [(105, 2, 1)]),
      s([], [(101, 1, 1), (100, 5, 2), (99, 4, 1)], [(104, 1, 1), (105, 2, 1)]),
      s([], [(101, 1, 1), (100, 5, 2), (99, 4, 1)], [(104, 1, 1), (105, 5, 2)])])
case("price_priority_beats_time", N, [A(1, 101, 1), A(2, 100, 1), B(3, 101, 1)],
     [s([], [], [(101, 1, 1)]), s([], [], [(100, 1, 1), (101, 1, 1)]),
      s([(100, 1, 3, 2)], [], [(101, 1, 1)])])
case("sell_aggressor_sweeps_bids_best_first", N,
     [B(1, 99, 2), B(2, 100, 2), B(3, 98, 2), A(4, 99, 3)],
     [s([], [(99, 2, 1)], []), s([], [(100, 2, 1), (99, 2, 1)], []),
      s([], [(100, 2, 1), (99, 2, 1), (98, 2, 1)], []),
      s([(100, 2, 4, 2), (99, 1, 4, 1)], [(99, 1, 1), (98, 2, 1)], [])])

# ---- IOC / FOK ------------------------------------------------------------
case("ioc_partial_leftover_dropped", N, [A(1, 100, 3), B(2, 100, 5, 0, "ioc")],
     [s([], [], [(100, 3, 1)]), s([(100, 3, 2, 1)], [], [])])
case("ioc_no_liquidity", N, [B(1, 100, 5, 0, "ioc")], [s([], [], [])])
case("ioc_price_not_reached", N, [A(1, 101, 5), B(2, 100, 5, 0, "ioc")],
     [s([], [], [(101, 5, 1)]), s([], [], [(101, 5, 1)])])
case("fok_full_two_levels", N, [A(1, 100, 3), A(2, 101, 3), B(3, 101, 6, 0, "fok")],
     [s([], [], [(100, 3, 1)]), s([], [], [(100, 3, 1), (101, 3, 1)]),
      s([(100, 3, 3, 1), (101, 3, 3, 2)], [], [])])
case("fok_insufficient_book_untouched", N, [A(1, 100, 3), A(2, 101, 2), B(3, 101, 6, 0, "fok")],
     [s([], [], [(100, 3, 1)]), s([], [], [(100, 3, 1), (101, 2, 1)]),
      s([], [], [(100, 3, 1), (101, 2, 1)])])
case("fok_exact_quantity", N, [A(1, 100, 5), B(2, 100, 5, 0, "fok")],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])])
case("fok_one_unit_short", N, [A(1, 100, 5), B(2, 100, 6, 0, "fok")],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 5, 1)])])
case("fok_limit_excludes_deeper_liquidity", N, [A(1, 100, 3), A(2, 102, 5), B(3, 101, 5, 0, "fok")],
     [s([], [], [(100, 3, 1)]), s([], [], [(100, 3, 1), (102, 5, 1)]),
      s([], [], [(100, 3, 1), (102, 5, 1)])])
case("fok_sell_side_two_levels", N, [B(1, 100, 2), B(2, 99, 2), A(3, 99, 4, 0, "fok")],
     [s([], [(100, 2, 1)], []), s([], [(100, 2, 1), (99, 2, 1)], []),
      s([(100, 2, 3, 1), (99, 2, 3, 2)], [], [])])
case("fok_empty_book", N, [B(1, 100, 1, 0, "fok")], [s([], [], [])])
case("fok_partial_level_leaves_rest", N, [A(1, 100, 10), B(2, 100, 4, 0, "fok")],
     [s([], [], [(100, 10, 1)]), s([(100, 4, 2, 1)], [], [(100, 6, 1)])])

# ---- market orders --------------------------------------------------------
case("market_on_empty_book", N, [MB(1, 5), B(2, 100, 1)],
     [s([], [], []), s([], [(100, 1, 1)], [])])
case("market_thin_remainder_expires", N, [A(1, 100, 2), MB(2, 5)],
     [s([], [], [(100, 2, 1)]), s([(100, 2, 2, 1)], [], [])])
case("market_sweeps_levels", N, [A(1, 100, 1), A(2, 101, 1), A(3, 102, 1), MB(4, 2)],
     [s([], [], [(100, 1, 1)]), s([], [], [(100, 1, 1), (101, 1, 1)]),
      s([], [], [(100, 1, 1), (101, 1, 1), (102, 1, 1)]),
      s([(100, 1, 4, 1), (101, 1, 4, 2)], [], [(102, 1, 1)])])
case("market_sell_thin", N, [B(1, 100, 3), B(2, 99, 1), MS(3, 10)],
     [s([], [(100, 3, 1)], []), s([], [(100, 3, 1), (99, 1, 1)], []),
      s([(100, 3, 3, 1), (99, 1, 3, 2)], [], [])])
case("market_exact_book_size", N, [A(1, 100, 5), MB(2, 5)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])])
case("market_partial_level", N, [A(1, 100, 5), MB(2, 2)],
     [s([], [], [(100, 5, 1)]), s([(100, 2, 2, 1)], [], [(100, 3, 1)])])
case("market_does_not_rest_on_other_side", N, [B(1, 99, 2), MB(2, 5)],
     [s([], [(99, 2, 1)], []), s([], [(99, 2, 1)], [])])

# ---- post-only ------------------------------------------------------------
case("post_only_locked_price_rejected", N, [A(1, 100, 5), B(2, 100, 3, 0, "gtc", True)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 5, 1)])])
case("post_only_through_book_rejected", N, [A(1, 100, 5), B(2, 105, 3, 0, "gtc", True)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 5, 1)])])
case("post_only_one_tick_away_rests", N, [A(1, 100, 5), B(2, 99, 3, 0, "gtc", True)],
     [s([], [], [(100, 5, 1)]), s([], [(99, 3, 1)], [(100, 5, 1)])])
case("post_only_sell_locked_rejected", N, [B(1, 100, 5), A(2, 100, 3, 0, "gtc", True)],
     [s([], [(100, 5, 1)], []), s([], [(100, 5, 1)], [])])
case("post_only_sell_one_tick_away_rests", N, [B(1, 100, 5), A(2, 101, 3, 0, "gtc", True)],
     [s([], [(100, 5, 1)], []), s([], [(100, 5, 1)], [(101, 3, 1)])])
case("post_only_empty_book_rests", N, [B(1, 100, 5, 0, "gtc", True)], [s([], [(100, 5, 1)], [])])
case("post_only_reject_does_not_reserve_id", N,
     [A(1, 100, 5), B(2, 100, 1, 0, "gtc", True), B(2, 99, 1, 0, "gtc", True)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 5, 1)]), s([], [(99, 1, 1)], [(100, 5, 1)])])
case("post_only_crossing_only_deeper_level", N,
     [A(1, 100, 5), A(2, 102, 5), B(3, 101, 2, 0, "gtc", True)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 5, 1), (102, 5, 1)]),
      s([], [], [(100, 5, 1), (102, 5, 1)])])
case("post_only_rejected_even_vs_own_resting_under_stp", OLD,
     [A(1, 100, 5, 1), B(2, 100, 3, 1, "gtc", True)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 5, 1)])], ["A5"])

# ---- STP --------------------------------------------------------------------
case("stp_none_allows_self_trade", N, [A(1, 100, 5, 1), B(2, 100, 5, 1)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])])
case("stp_newest_self_at_front", NEW, [A(1, 100, 5, 1), A(2, 100, 5, 2), B(3, 100, 8, 1)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 10, 2)]), s([], [], [(100, 10, 2)])])
case("stp_newest_partial_then_self", NEW, [A(1, 100, 5, 2), A(2, 100, 5, 1), B(3, 100, 8, 1)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 10, 2)]),
      s([(100, 5, 3, 1)], [], [(100, 5, 1)])])
case("stp_newest_self_mid_levels", NEW,
     [A(1, 100, 2, 2), A(2, 101, 2, 1), A(3, 102, 2, 2), B(4, 102, 6, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (101, 2, 1)]),
      s([], [], [(100, 2, 1), (101, 2, 1), (102, 2, 1)]),
      s([(100, 2, 4, 1)], [], [(101, 2, 1), (102, 2, 1)])])
case("stp_newest_other_trader_trades_normally", NEW, [A(1, 100, 5, 2), B(2, 100, 5, 1)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])])
case("stp_newest_own_resting_beyond_limit_ignored", NEW,
     [A(1, 100, 2, 2), A(2, 105, 2, 1), B(3, 101, 5, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (105, 2, 1)]),
      s([(100, 2, 3, 1)], [(101, 3, 1)], [(105, 2, 1)])])
case("stp_newest_market_stops_at_self", NEW, [A(1, 100, 1, 2), A(2, 101, 5, 1), MB(3, 4, 1)],
     [s([], [], [(100, 1, 1)]), s([], [], [(100, 1, 1), (101, 5, 1)]),
      s([(100, 1, 3, 1)], [], [(101, 5, 1)])])
case("stp_newest_ioc_self", NEW, [A(1, 100, 2, 2), A(2, 100, 2, 1), B(3, 100, 3, 1, "ioc")],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 4, 2)]),
      s([(100, 2, 3, 1)], [], [(100, 2, 1)])])
case("stp_oldest_self_front_then_fill", OLD, [A(1, 100, 5, 1), A(2, 100, 5, 2), B(3, 100, 5, 1)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 10, 2)]), s([(100, 5, 3, 2)], [], [])])
case("stp_oldest_partial_fill_then_self_then_fill", OLD,
     [A(1, 100, 2, 2), A(2, 100, 5, 1), A(3, 100, 5, 2), B(4, 100, 4, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 7, 2)]), s([], [], [(100, 12, 3)]),
      s([(100, 2, 4, 1), (100, 2, 4, 3)], [], [(100, 3, 1)])])
case("stp_oldest_no_other_liquidity_aggressor_rests", OLD, [A(1, 100, 5, 1), B(2, 100, 3, 1)],
     [s([], [], [(100, 5, 1)]), s([], [(100, 3, 1)], [])])
case("stp_oldest_market_skips_own_then_expires", OLD, [A(1, 100, 2, 1), A(2, 101, 2, 2), MB(3, 3, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (101, 2, 1)]), s([(101, 2, 3, 2)], [], [])])
case("stp_oldest_sell_side_mid_self", OLD,
     [B(1, 100, 2, 2), B(2, 99, 2, 1), B(3, 98, 2, 2), A(4, 98, 5, 1)],
     [s([], [(100, 2, 1)], []), s([], [(100, 2, 1), (99, 2, 1)], []),
      s([], [(100, 2, 1), (99, 2, 1), (98, 2, 1)], []),
      s([(100, 2, 4, 1), (98, 2, 4, 3)], [], [(98, 1, 1)])])
case("stp_oldest_two_own_in_a_row", OLD,
     [A(1, 100, 2, 1), A(2, 100, 2, 1), A(3, 100, 2, 2), B(4, 100, 2, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 4, 2)]), s([], [], [(100, 6, 3)]),
      s([(100, 2, 4, 3)], [], [])])
case("stp_oldest_ioc_leftover_expires", OLD, [A(1, 100, 5, 1), B(2, 100, 3, 1, "ioc")],
     [s([], [], [(100, 5, 1)]), s([], [], [])])
case("stp_oldest_cancel_resting_gone_and_aggressor_cancelable", OLD,
     [A(1, 100, 5, 1), B(2, 100, 3, 1), ("cancel", 1), ("cancel", 2)],
     [s([], [], [(100, 5, 1)]), s([], [(100, 3, 1)], []), c(False, [(100, 3, 1)], []),
      c(True, [], [])])
case("stp_both_self_at_front", BOTH, [A(1, 100, 5, 1), A(2, 100, 5, 2), B(3, 100, 5, 1)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 10, 2)]), s([], [], [(100, 5, 1)])])
case("stp_both_partial_fill_then_self", BOTH,
     [A(1, 100, 2, 2), A(2, 100, 5, 1), A(3, 100, 5, 2), B(4, 100, 6, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 7, 2)]), s([], [], [(100, 12, 3)]),
      s([(100, 2, 4, 1)], [], [(100, 5, 1)])])
case("stp_both_only_liquidity", BOTH, [A(1, 100, 5, 1), B(2, 100, 5, 1)],
     [s([], [], [(100, 5, 1)]), s([], [], [])])
case("stp_both_aggressor_remainder_not_rested", BOTH, [A(1, 100, 2, 1), B(2, 101, 9, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [])])
case("stp_both_other_trader_deeper_untouched", BOTH,
     [A(1, 100, 2, 2), A(2, 101, 2, 1), B(3, 100, 2, 1)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (101, 2, 1)]),
      s([(100, 2, 3, 1)], [], [(101, 2, 1)])])
for _m in (NEW, OLD, BOTH, N):
    case("trader_zero_never_self_matches_" + _m, _m, [A(1, 100, 5), B(2, 100, 5)],
         [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])], ["A1"])
case("trader_zero_vs_nonzero_trades", NEW, [A(1, 100, 5, 0), B(2, 100, 5, 1)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], [])], ["A1"])

# ---- FOK x STP grid: aggressor id 9 trader 1 buys 6 at 100; own resting = trader 1 -----
# asks: three orders of 3 at 100 (ids 1,2,3); trader 1 is 'own'. 'only' = single own order of 6.
_GRID = {
    (N, "front"): ([(100, 3, 9, 1), (100, 3, 9, 2)], [(100, 3, 1)], []),
    (N, "middle"): ([(100, 3, 9, 1), (100, 3, 9, 2)], [(100, 3, 1)], []),
    (N, "back"): ([(100, 3, 9, 1), (100, 3, 9, 2)], [(100, 3, 1)], []),
    (N, "only"): ([(100, 6, 9, 1)], [], []),
    (NEW, "front"): ([], [(100, 9, 3)], ["A2", "A3"]),
    (NEW, "middle"): ([], [(100, 9, 3)], ["A2", "A3"]),
    (NEW, "back"): ([(100, 3, 9, 1), (100, 3, 9, 2)], [(100, 3, 1)], ["A2"]),
    (NEW, "only"): ([], [(100, 6, 1)], ["A2", "A3"]),
    (BOTH, "front"): ([], [(100, 9, 3)], ["A2", "A3"]),
    (BOTH, "middle"): ([], [(100, 9, 3)], ["A2", "A3"]),
    (BOTH, "back"): ([(100, 3, 9, 1), (100, 3, 9, 2)], [(100, 3, 1)], ["A2"]),
    (BOTH, "only"): ([], [(100, 6, 1)], ["A2", "A3"]),
    (OLD, "front"): ([(100, 3, 9, 2), (100, 3, 9, 3)], [], ["A2"]),
    (OLD, "middle"): ([(100, 3, 9, 1), (100, 3, 9, 3)], [], ["A2"]),
    (OLD, "back"): ([(100, 3, 9, 1), (100, 3, 9, 2)], [(100, 3, 1)], ["A2"]),
    (OLD, "only"): ([], [(100, 6, 1)], ["A2", "A3"]),
}
for (_mode, _pos), (_tr, _asks, _tags) in _GRID.items():
    if _pos == "only":
        _ops = [A(1, 100, 6, 1), B(9, 100, 6, 1, "fok")]
        _steps = [s([], [], [(100, 6, 1)]), s(_tr, [], _asks)]
    else:
        _own = {"front": 1, "middle": 2, "back": 3}[_pos]
        _ops = [A(i, 100, 3, 1 if i == _own else 2) for i in (1, 2, 3)] + [B(9, 100, 6, 1, "fok")]
        _steps = [s([], [], [(100, 3, 1)]), s([], [], [(100, 6, 2)]), s([], [], [(100, 9, 3)]),
                  s(_tr, [], _asks)]
    case("fok_stp_%s_own_%s" % (_mode, _pos), _mode, _ops, _steps, _tags)

case("fok_stp_oldest_short_after_skipping_own", OLD,
     [A(1, 100, 3, 1), A(2, 100, 3, 2), A(3, 100, 3, 2), B(9, 100, 7, 1, "fok")],
     [s([], [], [(100, 3, 1)]), s([], [], [(100, 6, 2)]), s([], [], [(100, 9, 3)]),
      s([], [], [(100, 9, 3)])], ["A2", "A3"])
case("fok_stp_newest_own_beyond_limit_ignored", NEW,
     [A(1, 100, 3, 2), A(2, 101, 3, 1), B(3, 100, 3, 1, "fok")],
     [s([], [], [(100, 3, 1)]), s([], [], [(100, 3, 1), (101, 3, 1)]),
      s([(100, 3, 3, 1)], [], [(101, 3, 1)])])
case("fok_stp_both_sell_side_own_front_fails", BOTH,
     [B(1, 100, 2, 1), B(2, 100, 2, 2), A(3, 100, 3, 1, "fok")],
     [s([], [(100, 2, 1)], []), s([], [(100, 4, 2)], []), s([], [(100, 4, 2)], [])],
     ["A2", "A3"])
case("fok_stp_oldest_two_levels_own_at_best", OLD,
     [A(1, 100, 2, 1), A(2, 101, 2, 2), A(3, 102, 2, 2), B(9, 102, 4, 1, "fok")],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 2, 1), (101, 2, 1)]),
      s([], [], [(100, 2, 1), (101, 2, 1), (102, 2, 1)]),
      s([(101, 2, 9, 2), (102, 2, 9, 3)], [], [])], ["A2"])

# ---- modify_reduce vs cancel+resubmit ----------------------------------------
case("modify_reduce_keeps_priority", N,
     [A(1, 100, 5, 1), A(2, 100, 5, 2), ("modify", 1, 2), B(3, 100, 3)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 10, 2)]), s([], [], [(100, 7, 2)]),
      s([(100, 2, 3, 1), (100, 1, 3, 2)], [], [(100, 4, 1)])])
case("cancel_resubmit_loses_priority", N,
     [A(1, 100, 5), A(2, 100, 5), ("cancel", 1), A(1, 100, 5), B(3, 100, 5)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 10, 2)]), c(True, [], [(100, 5, 1)]),
      s([], [], [(100, 10, 2)]), s([(100, 5, 3, 2)], [], [(100, 5, 1)])])
case("modify_then_full_fill", N, [A(1, 100, 5), ("modify", 1, 1), B(2, 100, 5)],
     [s([], [], [(100, 5, 1)]), s([], [], [(100, 1, 1)]), s([(100, 1, 2, 1)], [(100, 4, 1)], [])])
case("modify_bid_keeps_priority_sell_sweep", N,
     [B(1, 100, 5), B(2, 100, 5), ("modify", 1, 1), A(3, 100, 6)],
     [s([], [(100, 5, 1)], []), s([], [(100, 10, 2)], []), s([], [(100, 6, 2)], []),
      s([(100, 1, 3, 1), (100, 5, 3, 2)], [], [])])
case("modify_reduce_updates_level_total_only", N,
     [B(1, 100, 5), B(2, 99, 4), ("modify", 2, 1)],
     [s([], [(100, 5, 1)], []), s([], [(100, 5, 1), (99, 4, 1)], []),
      s([], [(100, 5, 1), (99, 1, 1)], [])])
case("modify_unknown_id", N, [("modify", 99, 1)], [x("KeyError", [], [])], ["A4"])
case("modify_to_zero", N, [A(1, 100, 5), ("modify", 1, 0)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])], ["A4"])
case("modify_negative", N, [A(1, 100, 5), ("modify", 1, -1)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])], ["A4"])
case("modify_increase_rejected", N, [A(1, 100, 5), ("modify", 1, 6)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])], ["A4"])
case("modify_same_qty", N, [A(1, 100, 5), ("modify", 1, 5)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])], ["A4"])
case("modify_float_qty", N, [A(1, 100, 5), ("modify", 1, 2.0)],
     [s([], [], [(100, 5, 1)]), x("TypeError", [], [(100, 5, 1)])], ["A4"])
case("modify_filled_order", N, [A(1, 100, 2), B(2, 100, 2), ("modify", 1, 1)],
     [s([], [], [(100, 2, 1)]), s([(100, 2, 2, 1)], [], []), x("KeyError", [], [])], ["A4"])

# ---- cancels -------------------------------------------------------------------
case("cancel_unknown_id", N, [("cancel", 42)], [c(False, [], [])])
case("cancel_twice", N, [B(1, 100, 5), ("cancel", 1), ("cancel", 1)],
     [s([], [(100, 5, 1)], []), c(True, [], []), c(False, [], [])])
case("cancel_middle_of_queue", N,
     [A(1, 100, 2), A(2, 100, 2), A(3, 100, 2), ("cancel", 2), B(4, 100, 4)],
     [s([], [], [(100, 2, 1)]), s([], [], [(100, 4, 2)]), s([], [], [(100, 6, 3)]),
      c(True, [], [(100, 4, 2)]), s([(100, 2, 4, 1), (100, 2, 4, 3)], [], [])])
case("cancel_after_full_fill", N, [A(1, 100, 2), B(2, 100, 2), ("cancel", 1), ("cancel", 2)],
     [s([], [], [(100, 2, 1)]), s([(100, 2, 2, 1)], [], []), c(False, [], []), c(False, [], [])])
case("cancel_partially_filled_remainder", N, [A(1, 100, 5), B(2, 100, 2), ("cancel", 1)],
     [s([], [], [(100, 5, 1)]), s([(100, 2, 2, 1)], [], [(100, 3, 1)]), c(True, [], [])])
case("cancel_one_of_two_at_level", N, [B(1, 100, 2), B(2, 100, 3), ("cancel", 1)],
     [s([], [(100, 2, 1)], []), s([], [(100, 5, 2)], []), c(True, [(100, 3, 1)], [])])
case("cancel_last_order_removes_level", N, [B(1, 100, 2), B(2, 99, 3), ("cancel", 1)],
     [s([], [(100, 2, 1)], []), s([], [(100, 2, 1), (99, 3, 1)], []), c(True, [(99, 3, 1)], [])])
case("cancel_ioc_or_expired_id_is_false", N, [B(1, 100, 2, 0, "ioc"), ("cancel", 1)],
     [s([], [], []), c(False, [], [])])

# ---- same price both sides after cancels ----------------------------------------
case("same_price_other_side_after_cancel", N,
     [B(1, 100, 5), ("cancel", 1), A(2, 100, 5), B(3, 100, 2)],
     [s([], [(100, 5, 1)], []), c(True, [], []), s([], [], [(100, 5, 1)]),
      s([(100, 2, 3, 2)], [], [(100, 3, 1)])])
case("bid_rests_at_vacated_ask_price", N,
     [A(1, 100, 2), B(2, 99, 2), ("cancel", 1), B(3, 100, 2), A(4, 100, 1)],
     [s([], [], [(100, 2, 1)]), s([], [(99, 2, 1)], [(100, 2, 1)]), c(True, [(99, 2, 1)], []),
      s([], [(100, 2, 1), (99, 2, 1)], []),
      s([(100, 1, 4, 3)], [(100, 1, 1), (99, 2, 1)], [])])

# ---- duplicate / reused ids ----------------------------------------------------------
case("duplicate_live_id_same_side", N, [B(1, 99, 5), B(1, 98, 5)],
     [s([], [(99, 5, 1)], []), x("ValueError", [(99, 5, 1)], [])])
case("duplicate_live_id_other_side", N, [B(1, 99, 5), A(1, 101, 5)],
     [s([], [(99, 5, 1)], []), x("ValueError", [(99, 5, 1)], [])])
case("duplicate_id_that_would_cross_does_not_trade", N, [A(1, 100, 5), B(1, 100, 5)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])])
case("duplicate_id_partially_filled_still_live", N, [A(1, 100, 5), B(2, 100, 2), A(1, 105, 1)],
     [s([], [], [(100, 5, 1)]), s([(100, 2, 2, 1)], [], [(100, 3, 1)]),
      x("ValueError", [], [(100, 3, 1)])])
case("reuse_id_after_full_fill", N, [A(1, 100, 5), B(2, 100, 5), A(1, 101, 2)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], []), s([], [], [(101, 2, 1)])])
case("reuse_aggressor_id_after_it_fully_filled", N, [A(1, 100, 5), B(2, 100, 5), B(2, 99, 1)],
     [s([], [], [(100, 5, 1)]), s([(100, 5, 2, 1)], [], []), s([], [(99, 1, 1)], [])])
case("reuse_id_after_cancel", N, [B(1, 99, 5), ("cancel", 1), B(1, 98, 3)],
     [s([], [(99, 5, 1)], []), c(True, [], []), s([], [(98, 3, 1)], [])])
case("reuse_id_after_ioc_expiry", N, [B(1, 99, 1, 0, "ioc"), B(1, 99, 1)],
     [s([], [], []), s([], [(99, 1, 1)], [])])
case("duplicate_id_on_market_order", N, [B(1, 99, 1), MS(1, 1)],
     [s([], [(99, 1, 1)], []), x("ValueError", [(99, 1, 1)], [])])
case("reuse_id_after_stp_cancelled_resting", OLD,
     [A(1, 100, 5, 1), B(2, 100, 3, 1), A(1, 105, 1, 2)],
     [s([], [], [(100, 5, 1)]), s([], [(100, 3, 1)], []), s([], [(100, 3, 1)], [(105, 1, 1)])])

# ---- extremes and invalid values -------------------------------------------------------
_BIG = 2 ** 63 - 1
case("min_price_min_qty_trade", N, [A(1, 1, 1), B(2, 1, 1)],
     [s([], [], [(1, 1, 1)]), s([(1, 1, 2, 1)], [], [])])
case("max_int64_price_and_large_qty_trade", N,
     [A(1, _BIG, 4 * 10 ** 18), B(2, _BIG, 4 * 10 ** 18)],
     [s([], [], [(_BIG, 4 * 10 ** 18, 1)]), s([(_BIG, 4 * 10 ** 18, 2, 1)], [], [])])
case("large_qty_partial_fill_exact_remainder", N, [A(1, 100, 4 * 10 ** 18), B(2, 100, 1)],
     [s([], [], [(100, 4 * 10 ** 18, 1)]), s([(100, 1, 2, 1)], [], [(100, 4 * 10 ** 18 - 1, 1)])])
case("large_qty_level_total_fits_int64", N, [B(1, 100, 4 * 10 ** 18), B(2, 100, 4 * 10 ** 18)],
     [s([], [(100, 4 * 10 ** 18, 1)], []), s([], [(100, 8 * 10 ** 18, 2)], [])])
case("price_just_past_int64_overflow", N, [B(1, 2 ** 63, 1)], [x("OverflowError", [], [])])
case("qty_just_past_int64_overflow", N, [B(1, 100, 2 ** 63)], [x("OverflowError", [], [])])
case("qty_below_int64_min_overflow", N, [B(1, 100, -2 ** 63 - 1)], [x("OverflowError", [], [])])
case("qty_int64_min_is_value_error", N, [B(1, 100, -2 ** 63)], [x("ValueError", [], [])])
case("qty_zero_limit", N, [A(1, 100, 5), B(2, 100, 0)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])])
case("qty_negative_limit", N, [A(1, 100, 5), B(2, 100, -3)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])])
case("price_zero", N, [B(1, 0, 5)], [x("ValueError", [], [])])
case("price_negative", N, [A(1, -5, 5)], [x("ValueError", [], [])])
case("price_float", N, [B(1, 100.0, 5)], [x("TypeError", [], [])])
case("price_float_fractional", N, [B(1, 100.5, 5)], [x("TypeError", [], [])])
case("qty_float", N, [B(1, 100, 5.0)], [x("TypeError", [], [])])
case("price_string", N, [B(1, "100", 5)], [x("TypeError", [], [])])
case("qty_none", N, [B(1, 100, None)], [x("TypeError", [], [])])
case("market_qty_zero", N, [A(1, 100, 5), MB(2, 0)],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])])
case("market_qty_negative", N, [MS(1, -1)], [x("ValueError", [], [])])
case("market_qty_float", N, [MS(1, 1.5)], [x("TypeError", [], [])])
case("invalid_order_does_not_consume_id", N, [B(1, 100, 0), B(1, 100, 1)],
     [x("ValueError", [], []), s([], [(100, 1, 1)], [])])
case("invalid_order_never_matches", N, [A(1, 100, 5), B(2, 100, 0, 0, "ioc")],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])])
case("invalid_fok_zero_qty", N, [A(1, 100, 5), B(2, 100, 0, 0, "fok")],
     [s([], [], [(100, 5, 1)]), x("ValueError", [], [(100, 5, 1)])])


# ---- generated long cases (expectations from oracle.py) --------------------------------------
def _gen(seed, n, stp, traders):
    rng = random.Random(seed)
    m = Model(stp)
    ops, steps = [], []
    nxt = 1
    dead = []
    for _ in range(n):
        r = rng.random()
        live = m.live_ids()
        side = rng.choice(["buy", "sell"])
        tr = rng.choice(traders)
        if r < 0.50:
            tif = rng.choice(["gtc", "gtc", "gtc", "ioc", "fok"])
            po = tif == "gtc" and rng.random() < 0.15
            oid = rng.choice(dead) if dead and rng.random() < 0.2 and dead[-1] not in live else nxt
            op = ("limit", oid, side, rng.randint(97, 103), rng.randint(1, 9), tr, tif, po)
        elif r < 0.62:
            oid = nxt
            op = ("market", oid, side, rng.randint(1, 12), tr)
        elif r < 0.78:
            tgt = rng.choice(live) if live and rng.random() < 0.75 else 10 ** 6 + rng.randint(0, 9)
            op = ("cancel", tgt)
        elif r < 0.88:
            cand = [o for o in m.bids + m.asks if o["qty"] > 1]
            if not cand:
                continue
            o = rng.choice(cand)
            op = ("modify", o["id"], rng.randint(1, o["qty"] - 1))
        elif r < 0.92 and live:
            op = ("limit", rng.choice(live), side, 100, 1, tr, "gtc", False)
        elif r < 0.96:
            op = ("limit", nxt, side, 100, rng.choice([0, -2]), tr, "gtc", False)
        else:
            op = ("limit", nxt, side, rng.choice([0, -1]), 1, tr, "gtc", False)
        if op[0] in ("limit", "market") and op[1] == nxt:
            nxt += 1
        if op[0] in ("limit", "market"):
            dead.append(op[1])
        ops.append(op)
        steps.append(apply(m, op))
    return ops, steps


for _k, (_stp, _tr) in enumerate([
        (N, [1, 2, 3]), (NEW, [1, 2, 3]), (OLD, [1, 2, 3]), (BOTH, [1, 2, 3]),
        (NEW, [1, 2]), (OLD, [1, 2]), (BOTH, [1, 2]), (N, [1, 2, 3]),
        (OLD, [0, 1, 2]), (BOTH, [0, 1, 2])]):
    _ops, _steps = _gen(1000 + _k, 60 + 5 * _k, _stp, _tr)
    assert _steps == run(_stp, _ops)
    CASES.append({"name": "long_%02d_%s" % (_k + 1, _stp), "stp_mode": _stp, "ops": _ops,
                  "expect": {"steps": _steps}, "ambiguous": ["A1"] if 0 in _tr else [],
                  "generated": True})
