"""Quoting strategies that map the training environment's observation to tick offsets."""

from __future__ import annotations

import math
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

MAX_OFFSET = 6


class Strategy(Protocol):
    """Maps [mid change, flow sign, inventory/20, time remaining, last quoted spread] to offsets."""

    name: str

    def act(self, obs: npt.NDArray[np.float32]) -> tuple[int, int]:
        """Return (bid offset, ask offset) in ticks from mid, each in 1..6."""
        ...


class AvellanedaStoikov:
    """Avellaneda-Stoikov (2008) offsets under arithmetic Brownian motion, quantised to ticks."""

    def __init__(self, gamma: float, kappa: float, sigma: float, tick: float = 0.01,
                 inv_scale: float = 20.0, name: str = "as") -> None:
        self.gamma, self.kappa, self.sigma = gamma, kappa, sigma
        self.tick, self.inv_scale, self.name = tick, inv_scale, name

    def act(self, obs: npt.NDArray[np.float32]) -> tuple[int, int]:
        q = float(obs[2]) * self.inv_scale
        tau = min(max(float(obs[3]), 1e-6), 1.0)
        half = 0.5 * self.gamma * self.sigma**2 * tau + math.log1p(self.gamma / self.kappa) / self.gamma
        skew = q * self.gamma * self.sigma**2 * tau
        bid = int(np.clip(np.round((half + skew) / self.tick - 1.0), 0, MAX_OFFSET - 1)) + 1
        ask = int(np.clip(np.round((half - skew) / self.tick - 1.0), 0, MAX_OFFSET - 1)) + 1
        return bid, ask


class FixedOffset:
    """Symmetric quotes at a constant number of ticks from mid."""

    def __init__(self, k: int) -> None:
        self.k = k
        self.name = f"fixed{k}"

    def act(self, obs: npt.NDArray[np.float32]) -> tuple[int, int]:
        return self.k, self.k


class InventorySkew:
    """Fixed base offset k, shifted by `c` ticks per share of inventory toward flattening."""

    def __init__(self, k: int, c: float, inv_scale: float = 20.0) -> None:
        self.k, self.c, self.inv_scale = k, c, inv_scale
        self.name = f"skew{k}_{c}"

    def act(self, obs: npt.NDArray[np.float32]) -> tuple[int, int]:
        shift = int(np.round(self.c * float(obs[2]) * self.inv_scale))
        bid = int(np.clip(self.k + shift, 1, MAX_OFFSET))
        ask = int(np.clip(self.k - shift, 1, MAX_OFFSET))
        return bid, ask


class PPOPolicy:
    """A stable-baselines3 PPO checkpoint, deterministic, used zero-shot."""

    def __init__(self, path: str, name: str = "ppo") -> None:
        from stable_baselines3 import PPO

        self.model: Any = PPO.load(path, device="cpu")
        self.name = name

    def act(self, obs: npt.NDArray[np.float32]) -> tuple[int, int]:
        action, _ = self.model.predict(obs, deterministic=True)
        return int(action[0]) + 1, int(action[1]) + 1
