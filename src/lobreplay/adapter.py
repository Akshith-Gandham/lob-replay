"""Drive a lobsim engine with ITCH order-level events."""

from __future__ import annotations

from types import ModuleType
from typing import Any

from lobreplay.refbook import Level, RefBook

SIDE_NAME = ("buy", "sell")


class EngineBook:
    """A lobsim LimitOrderBook fed with ITCH adds, executions, cancels, deletes and replaces.

    Per-order side and size are tracked here because the engine does not expose them;
    the book itself is only judged through its level totals and counts.
    """

    def __init__(self, mod: ModuleType, name: str) -> None:
        self.mod = mod
        self.name = name
        self.book: Any = mod.LimitOrderBook()
        self.side: dict[int, int] = {}
        self.size: dict[int, int] = {}
        self.price: dict[int, int] = {}
        self.traded = 0
        self.exec_trades = 0
        self.exec_bad = 0
        self._uid = -1

    def reseed(self, ref: RefBook) -> None:
        """Rebuild the engine from the reference book, keeping per-level arrival order."""
        self.book = self.mod.LimitOrderBook()
        self.side = {}
        self.size = {}
        self.price = {}
        self.traded = 0
        for oid, o in ref.in_arrival_order():
            self.book.submit(self.mod.Order(oid, SIDE_NAME[o.side], o.price, o.shares))
            self.side[oid] = o.side
            self.size[oid] = o.shares
            self.price[oid] = o.price

    def add(self, ref: int, side: int, price: int, shares: int, ts: int) -> None:
        trades = self.book.submit(self.mod.Order(ref, SIDE_NAME[side], price, shares, timestamp=ts))
        self.traded += len(trades)
        self.side[ref] = side
        self.size[ref] = shares
        self.price[ref] = price

    def execute(self, ref: int, shares: int, ts: int) -> str:
        """Replay an exchange execution as a marketable IOC order when the matching path applies.

        Used when `ref` is the head of its level and that level is the best on its side; the
        engine must then fill exactly `shares` against `ref`. Otherwise the order is reduced
        in place. Returns which path ran: 'match', 'reduce' or 'unknown'.
        """
        if ref not in self.size:
            return "unknown"
        side = self.side[ref]
        px = self.price[ref]
        best = self.book.best_bid() if side == 0 else self.book.best_ask()
        if shares > self.size[ref] or best != px or self.book.queue_ahead(ref) != 0:
            self.reduce(ref, shares)
            return "reduce"
        self._uid -= 1
        trades = self.book.submit(
            self.mod.Order(self._uid, SIDE_NAME[1 - side], px, shares, timestamp=ts, tif="ioc")
        )
        self.exec_trades += len(trades)
        if len(trades) != 1 or trades[0].passive_order_id != ref or trades[0].quantity != shares \
                or trades[0].price != px:
            self.exec_bad += 1
        left = self.size[ref] - shares
        if left > 0:
            self.size[ref] = left
        else:
            del self.size[ref]
            del self.side[ref]
            del self.price[ref]
        return "match"

    def reduce(self, ref: int, shares: int) -> None:
        if ref not in self.size:
            return
        left = self.size[ref] - shares
        if left > 0:
            self.book.modify_reduce(ref, left)
            self.size[ref] = left
        else:
            self.delete(ref)

    def delete(self, ref: int) -> None:
        if ref in self.size:
            self.book.cancel(ref)
            del self.size[ref]
            del self.side[ref]
            del self.price[ref]

    def replace(self, old: int, new: int, shares: int, price: int, ts: int) -> None:
        if old not in self.size:
            return
        side = self.side[old]
        self.delete(old)
        self.add(new, side, price, shares, ts)

    def queue_ahead(self, ref: int) -> int | None:
        """Quantity resting ahead of `ref` in its level, or None if it is not on the book."""
        return int(self.book.queue_ahead(ref)) if ref in self.size else None

    def top(self, n: int) -> tuple[list[Level], list[Level]]:
        """Best-first (price, total, count) for up to n bid and ask levels."""
        return self.book.bid_levels(n), self.book.ask_levels(n)

    def order_count(self) -> int:
        return int(self.book.order_count())
