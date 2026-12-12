import types

import numpy as np

from lobreplay import itch
from lobreplay.reconcile import reconcile
from lobsim.engine import _book as cy
from lobsim.engine import reference as py

ENG = {"cy": cy, "py": py}
SEC = 10**9


def ev(rows):
    out = np.zeros(len(rows), dtype=itch.EVENT_DTYPE)
    for i, r in enumerate(rows):
        kind, ts, ref = r[0], r[1], r[2]
        out["kind"][i] = ord(kind)
        out["ts"][i] = ts
        out["ref"][i] = ref
        extra = r[3] if len(r) > 3 else {}
        for k, v in extra.items():
            out[k][i] = ord(v) if isinstance(v, str) else v
    return out


def add(ts, ref, side, shares, price):
    return ("A", ts, ref, dict(side=side, shares=shares, price=price))


def run(rows, engines=ENG, **kw):
    return reconcile(ev(rows), engines, open_ns=0, close_ns=10**15, **kw)


def test_full_lifecycle_matches_and_counts_head_hits():
    rows = [
        add(1, 1, "B", 100, 1000), add(2, 2, "B", 50, 1000), add(3, 3, "S", 70, 1010),
        add(4, 4, "B", 10, 990), add(5, 5, "S", 5, 1020),
        ("E", 6, 1, dict(shares=40)),
        ("C", 7, 3, dict(shares=70)),
        ("X", 8, 2, dict(shares=20)),
        ("U", 9, 4, dict(ref2=9, shares=15, price=995)),
        ("D", 10, 5, {}),
        ("E", 11, 1, dict(shares=60)),
    ]
    rep = run(rows)
    assert rep.mismatched == {} and sum(rep.head_misses.values()) == 0 and sum(rep.head_hits.values()) == 3
    assert rep.matched == rep.compared > 0
    assert rep.unknown_ref == 0
    assert rep.exec_paths["cy:match"] == 3 and rep.exec_paths["py:match"] == 3 and rep.exec_bad == 0


def test_execution_behind_head_is_counted_not_hidden():
    rows = [add(1, 1, "B", 100, 1000), add(2, 2, "B", 50, 1000), add(3, 3, "S", 9, 1100),
            ("E", 4, 2, dict(shares=10))]
    rep = run(rows)
    assert rep.exec_paths["cy:reduce"] == 1
    assert sum(rep.head_misses.values()) == 1 and sum(rep.head_hits.values()) == 0 and rep.mismatched == {}


def test_halt_and_crossed_messages_are_masked_then_resync():
    rows = [add(1, 1, "B", 10, 1000), add(2, 2, "S", 10, 1010),
            ("H", 3, 0, dict(aux="H")),
            add(4, 3, "B", 5, 1020),
            ("H", 5, 0, dict(aux="T")),
            ("D", 6, 3, {}),
            add(5 * SEC, 6, "S", 5, 1100),
            add(11 * SEC, 7, "B", 5, 1005)]
    rep = run(rows)
    assert rep.masked["halt"] >= 2
    assert rep.mismatched == {}
    assert rep.matched >= 1
    assert rep.resyncs >= 1


def test_crossed_reference_is_masked():
    rows = [add(1, 1, "B", 10, 1000), add(2, 2, "S", 10, 1010), add(3, 3, "B", 4, 1010),
            add(4, 4, "B", 4, 1000)]
    rep = run(rows)
    assert rep.masked["crossed_reference"] == 2
    assert rep.mismatched == {}


def test_injected_fault_is_reported_with_first_divergence():
    class Faulty(types.SimpleNamespace):
        pass

    class BadBook(cy.LimitOrderBook):
        calls = 0

        def modify_reduce(self, oid, qty):
            BadBook.calls += 1
            if BadBook.calls == 2:
                return
            return super().modify_reduce(oid, qty)

    bad = Faulty(LimitOrderBook=BadBook, Order=cy.Order)
    rows = [add(1, 1, "B", 100, 1000), add(2, 2, "B", 100, 990)]
    rows += [("X", 3 + j, 1, dict(shares=10)) for j in range(5)]
    BadBook.calls = 0
    rep = run(rows, engines={"bad": bad, "py": py})
    assert rep.mismatched["bad"] >= 1
    first = rep.first[0]
    assert first.who == "bad" and first.kind == "X" and first.index == 3
