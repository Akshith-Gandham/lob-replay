"""Message-by-message comparison of engine books against an independent reconstruction."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from lobreplay.adapter import EngineBook
from lobreplay.itch import Events
from lobreplay.refbook import BUY, SELL, Level, RefBook

NS_PER_SEC = 1_000_000_000
OPEN_NS = 34_200 * NS_PER_SEC
CLOSE_NS = 57_600 * NS_PER_SEC
HALT_TAIL_NS = 10 * NS_PER_SEC
BOOK_KINDS = frozenset(ord(c) for c in "AFECXDU")
K_A, K_F, K_E, K_C, K_X, K_D, K_U, K_H = (ord(c) for c in "AFECXDUH")


@dataclass
class Divergence:
    """One message after which an implementation disagreed with the reference book."""

    index: int
    ts: int
    kind: str
    ref: int
    who: str
    ref_top: tuple[list[Level], list[Level]]
    got_top: tuple[list[Level], list[Level]]


@dataclass
class Report:
    """Counts and first divergences from one ticker-day."""

    messages_in_window: int = 0
    compared: int = 0
    matched: int = 0
    kinds: Counter[str] = field(default_factory=Counter)
    masked: Counter[str] = field(default_factory=Counter)
    mismatched: Counter[str] = field(default_factory=Counter)
    resyncs: int = 0
    head_hits: Counter[str] = field(default_factory=Counter)
    head_misses: Counter[str] = field(default_factory=Counter)
    exec_paths: Counter[str] = field(default_factory=Counter)
    exec_bad: int = 0
    head_disagree: int = 0
    unknown_ref: int = 0
    seed_orders: int = 0
    first: list[Divergence] = field(default_factory=list)
    non_book: Counter[str] = field(default_factory=Counter)



def reconcile(
    ev: Events,
    engines: dict[str, ModuleType],
    depth: int = 10,
    open_ns: int = OPEN_NS,
    close_ns: int = CLOSE_NS,
    keep_first: int = 20,
    exec_mode: str = "aggressor",
) -> Report:
    """Replay one ticker-day through each engine and compare to the dict book after every message.

    Messages before `open_ns` only build the reference book. At `open_ns` every engine is seeded from
    it. Halts, plus 10 seconds after they end, and messages that leave the reference book locked or
    crossed are masked (counted, never dropped silently), and the engines are re-seeded afterwards.
    """
    rep = Report()
    ref = RefBook()
    books = {name: EngineBook(mod, name) for name, mod in engines.items()}
    ts_l = ev["ts"].tolist()
    kind_l = ev["kind"].tolist()
    ref_l = ev["ref"].tolist()
    ref2_l = ev["ref2"].tolist()
    sh_l = ev["shares"].tolist()
    px_l = ev["price"].tolist()
    side_l = ev["side"].tolist()
    aux_l = ev["aux"].tolist()
    seeded = False
    halted = False
    halt_until = 0
    need_resync = False
    for i in range(len(ts_l)):
        ts = ts_l[i]
        k = kind_l[i]
        if k == K_H:
            state = chr(aux_l[i])
            if state != "T":
                halted = True
            elif halted:
                halted = False
                halt_until = ts + HALT_TAIL_NS
            if open_ns <= ts < close_ns:
                rep.non_book["H"] += 1
            continue
        if k not in BOOK_KINDS:
            if open_ns <= ts < close_ns and k != ord("S") and k != ord("R"):
                rep.non_book[chr(k)] += 1
            continue
        if ts >= close_ns:
            break
        in_window = ts >= open_ns
        r = ref_l[i]
        if k == K_A or k == K_F:
            ref.add(r, BUY if side_l[i] == ord("B") else SELL, px_l[i], sh_l[i])
        elif k == K_E or k == K_C:
            if in_window and seeded:
                heads = {n: b.queue_ahead(r) for n, b in books.items()}
                vals = set(heads.values())
                if len(vals) > 1:
                    rep.head_disagree += 1
                if heads and all(v == 0 for v in heads.values()):
                    rep.head_hits[chr(k)] += 1
                elif heads:
                    rep.head_misses[chr(k)] += 1
            ref.reduce(r, sh_l[i])
        elif k == K_X:
            ref.reduce(r, sh_l[i])
        elif k == K_D:
            ref.delete(r)
        elif k == K_U:
            ref.replace(r, ref2_l[i], sh_l[i], px_l[i])
        if not in_window:
            continue
        if not seeded:
            for b in books.values():
                b.reseed(ref)
            rep.seed_orders = len(ref.orders)
            seeded = True
            need_resync = False
            if ref.crossed():
                need_resync = True
            # the message that triggered the seed is already in the reference book: reseed included it
            rep.messages_in_window += 1
            rep.kinds[chr(k)] += 1
            rep.masked["seed_message"] += 1
            continue
        rep.messages_in_window += 1
        rep.kinds[chr(k)] += 1
        for b in books.values():
            if k == K_A or k == K_F:
                b.add(r, BUY if side_l[i] == ord("B") else SELL, px_l[i], sh_l[i], ts)
            elif k == K_E or k == K_C:
                if exec_mode == "aggressor":
                    path = b.execute(r, sh_l[i], ts)
                    rep.exec_paths[f"{b.name}:{path}"] += 1
                else:
                    b.reduce(r, sh_l[i])
            elif k == K_X:
                b.reduce(r, sh_l[i])
            elif k == K_D:
                b.delete(r)
            elif k == K_U:
                b.replace(r, ref2_l[i], sh_l[i], px_l[i], ts)
        reason = None
        if halted or ts < halt_until:
            reason = "halt"
        elif ref.crossed():
            reason = "crossed_reference"
        if reason is not None:
            rep.masked[reason] += 1
            need_resync = True
            continue
        if need_resync:
            for b in books.values():
                b.reseed(ref)
            rep.resyncs += 1
            need_resync = False
            rep.masked["resync_message"] += 1
            continue
        rep.compared += 1
        want = ref.top(depth)
        want_n = len(ref.orders)
        bad: list[str] = []
        got_tops: dict[str, tuple[list[Level], list[Level]]] = {}
        for n, b in books.items():
            got = b.top(depth)
            got_tops[n] = got
            if got != want or b.order_count() != want_n:
                bad.append(n)
        if not bad:
            rep.matched += 1
            continue
        rep.mismatched["+".join(bad)] += 1
        if len(rep.first) < keep_first:
            rep.first.append(
                Divergence(i, ts, chr(k), r, "+".join(bad), want, got_tops[bad[0]])
            )
        for b in books.values():
            b.reseed(ref)
        rep.resyncs += 1
    rep.unknown_ref = ref.unknown_ref
    rep.exec_bad = sum(b.exec_bad for b in books.values())
    return rep


def summarise(rep: Report) -> dict[str, Any]:
    """JSON-ready metrics for a Report."""
    return {
        "messages_in_window": rep.messages_in_window,
        "compared": rep.compared,
        "matched": rep.matched,
        "match_rate": rep.matched / rep.compared if rep.compared else float("nan"),
        "mismatched": dict(rep.mismatched),
        "masked": dict(rep.masked),
        "kinds": dict(rep.kinds),
        "non_book": dict(rep.non_book),
        "resyncs": rep.resyncs,
        "head_hits": dict(rep.head_hits),
        "head_misses": dict(rep.head_misses),
        "exec_paths": dict(rep.exec_paths),
        "exec_bad": rep.exec_bad,
        "head_disagree": rep.head_disagree,
        "unknown_ref": rep.unknown_ref,
        "seed_orders": rep.seed_orders,
    }


