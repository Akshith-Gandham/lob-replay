"""Minimal order-book reconstruction from ITCH messages, with no matching logic."""

from __future__ import annotations

from bisect import insort
from dataclasses import dataclass, field

BUY = 0
SELL = 1

Level = tuple[int, int, int]


@dataclass
class _Order:
    side: int
    price: int
    shares: int
    seq: int


@dataclass
class RefBook:
    """Dict-based book keyed by ITCH reference number; levels hold total size and order count."""

    orders: dict[int, _Order] = field(default_factory=dict)
    totals: tuple[dict[int, list[int]], dict[int, list[int]]] = field(
        default_factory=lambda: ({}, {})
    )
    members: tuple[dict[int, dict[int, int]], dict[int, dict[int, int]]] = field(
        default_factory=lambda: ({}, {})
    )
    prices: tuple[list[int], list[int]] = field(default_factory=lambda: ([], []))
    seq: int = 0
    unknown_ref: int = 0

    def add(self, ref: int, side: int, price: int, shares: int) -> None:
        """Rest a new order at the back of its level."""
        self.seq += 1
        self.orders[ref] = _Order(side, price, shares, self.seq)
        lv = self.totals[side].get(price)
        if lv is None:
            self.totals[side][price] = [shares, 1]
            self.members[side][price] = {ref: shares}
            insort(self.prices[side], price)
        else:
            self.members[side][price][ref] = shares
            lv[0] += shares
            lv[1] += 1

    def _drop(self, o: _Order) -> None:
        lv = self.totals[o.side][o.price]
        lv[0] -= o.shares
        lv[1] -= 1
        if lv[1] == 0:
            del self.totals[o.side][o.price]
            del self.members[o.side][o.price]
            self.prices[o.side].remove(o.price)

    def reduce(self, ref: int, shares: int) -> int | None:
        """Remove `shares` from an order (execution or cancel); return what is left, or None if unknown."""
        o = self.orders.get(ref)
        if o is None:
            self.unknown_ref += 1
            return None
        if shares >= o.shares:
            self.members[o.side][o.price].pop(ref, None)
            self._drop(o)
            del self.orders[ref]
            return 0
        o.shares -= shares
        self.totals[o.side][o.price][0] -= shares
        self.members[o.side][o.price][ref] = o.shares
        return o.shares

    def delete(self, ref: int) -> bool:
        """Remove an order entirely."""
        o = self.orders.pop(ref, None)
        if o is None:
            self.unknown_ref += 1
            return False
        self.members[o.side][o.price].pop(ref, None)
        self._drop(o)
        return True

    def replace(self, old: int, new: int, shares: int, price: int) -> bool:
        """Delete `old` and rest `new` on the same side at the back of its level."""
        o = self.orders.get(old)
        if o is None:
            self.unknown_ref += 1
            return False
        side = o.side
        self.delete(old)
        self.add(new, side, price, shares)
        return True

    def top(self, n: int) -> tuple[list[Level], list[Level]]:
        """Best-first (price, total, count) for up to n bid and ask levels."""
        bids = [(p, *self.totals[BUY][p]) for p in reversed(self.prices[BUY][-n:])]
        asks = [(p, *self.totals[SELL][p]) for p in self.prices[SELL][:n]]
        return bids, asks  # type: ignore[return-value]

    def crossed(self) -> bool:
        """True if best bid is at or above best ask."""
        return bool(self.prices[BUY]) and bool(self.prices[SELL]) and (
            self.prices[BUY][-1] >= self.prices[SELL][0]
        )

    def in_arrival_order(self) -> list[tuple[int, _Order]]:
        """Resting orders oldest first, which is the FIFO order within each level."""
        return sorted(self.orders.items(), key=lambda kv: kv[1].seq)

    def best(self) -> tuple[int | None, int | None]:
        """Best bid and best ask price, None for an empty side."""
        b = self.prices[BUY]
        a = self.prices[SELL]
        return (b[-1] if b else None), (a[0] if a else None)

    def level_total(self, side: int, price: int) -> int:
        """Total resting size at a level."""
        lv = self.totals[side].get(price)
        return lv[0] if lv else 0
