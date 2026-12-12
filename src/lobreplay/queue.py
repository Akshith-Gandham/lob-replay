"""Queue-position fill models for a one-share virtual limit order.

Models (see HYPOTHESES.md): M0 touch, M1 risk-averse, M2 exact FIFO from order ids,
M3 probabilistic from level totals only, M4 trade-through lower bound.

In M1 to M4 an execution at a strictly worse price than mine fills me: it proves my level was consumed.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

BUY = 0
SELL = 1
MODELS = ("M0", "M1", "M2", "M3", "M4")


@dataclass
class Tracker:
    """One resting virtual order; feed it book events and it reports when it would fill."""

    model: str
    side: int
    price: int
    ahead_refs: dict[int, int]
    behind: int
    rng: random.Random
    power: float = 3.0
    ahead: int = field(init=False)
    ahead0: int = field(init=False)
    cum_exec: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.ahead = sum(self.ahead_refs.values())
        self.ahead0 = self.ahead

    def _hit_by_price(self, side: int, price: int) -> bool:
        if side != self.side:
            return False
        return price <= self.price if self.side == BUY else price >= self.price

    def _through(self, side: int, price: int) -> bool:
        """Did resting orders trade strictly beyond my price, which proves my level was consumed?"""
        if side != self.side:
            return False
        return price < self.price if self.side == BUY else price > self.price

    def on_exec(self, ref: int, side: int, price: int, vol: int, level_empty: bool) -> bool:
        """An execution of resting order `ref` at (side, price). True if this fills the virtual order."""
        if self.model == "M0":
            return self._hit_by_price(side, price)
        if self._through(side, price):
            return True
        if self.model == "M4":
            return False
        if side != self.side or price != self.price:
            return False
        if self.model == "M1":
            self.cum_exec += vol
            return self.cum_exec > self.ahead0
        if self.model == "M2":
            if ref in self.ahead_refs:
                left = self.ahead_refs[ref] - vol
                self.ahead -= min(vol, self.ahead_refs[ref])
                if left > 0:
                    self.ahead_refs[ref] = left
                else:
                    del self.ahead_refs[ref]
                return False
            return self.ahead == 0
        if self.model == "M3":
            self.ahead -= vol
            return self.ahead < 0
        return False

    def on_remove(self, ref: int, side: int, price: int, amount: int) -> None:
        """Size removed without an execution (cancel, delete, replace) at (side, price)."""
        if side != self.side or price != self.price:
            return
        if self.model == "M2":
            if ref in self.ahead_refs:
                take = min(amount, self.ahead_refs[ref])
                self.ahead -= take
                left = self.ahead_refs[ref] - take
                if left > 0:
                    self.ahead_refs[ref] = left
                else:
                    del self.ahead_refs[ref]
            else:
                self.behind = max(0, self.behind - amount)
        elif self.model == "M3":
            f_ahead = self.ahead**self.power
            f_behind = self.behind**self.power
            tot = f_ahead + f_behind
            p_front = f_ahead / tot if tot > 0 else 0.0
            if self.rng.random() < p_front:
                self.ahead = max(0, self.ahead - amount)
            else:
                self.behind = max(0, self.behind - amount)

    def on_add(self, side: int, price: int, shares: int) -> None:
        """New size joined behind the virtual order at (side, price)."""
        if side == self.side and price == self.price:
            self.behind += shares
