"""Streaming reader for Nasdaq TotalView-ITCH 5.0 daily files (length-prefixed framing)."""

from __future__ import annotations

import gzip
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from lobreplay import _itch

CHUNK_BYTES = 1 << 26
ROW_CAP = 1 << 21

EVENT_DTYPE = np.dtype(
    [
        ("ts", np.int64),
        ("kind", np.uint8),
        ("loc", np.uint16),
        ("ref", np.uint64),
        ("ref2", np.uint64),
        ("shares", np.uint32),
        ("price", np.uint32),
        ("side", np.uint8),
        ("aux", np.uint8),
    ]
)

FIELDS = ("ts", "kind", "loc", "ref", "ref2", "shares", "price", "side", "aux")
Events = npt.NDArray[np.void]


@dataclass
class ParseStats:
    """Counts from one pass over a file."""

    messages: int = 0
    rows: int = 0
    bytes_in: int = 0


def stock_name(packed: int) -> str:
    """Decode the 8-byte space-padded symbol that the parser stores in `ref` for R rows."""
    return packed.to_bytes(8, "big").decode("ascii").strip()


def iter_events(
    path: str | Path, locates: set[int] | None, stats: ParseStats | None = None
) -> Iterator[Events]:
    """Yield batches of events for the wanted stock locates (S and R rows always kept).

    locates=None selects nothing but still returns S and R rows.
    """
    want = np.zeros(65536, dtype=np.uint8)
    for lc in locates or ():
        want[lc] = 1
    opener = gzip.open if str(path).endswith(".gz") else open
    carry = b""
    with opener(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_BYTES)
            data = carry + chunk
            if not data:
                break
            buf = np.frombuffer(data, dtype=np.uint8)
            pos = 0
            while True:
                cols = {name: np.empty(ROW_CAP, dtype=EVENT_DTYPE[name]) for name in FIELDS}
                pos, rows, seen = _itch.parse_chunk(
                    buf, pos, want, cols["ts"], cols["kind"], cols["loc"], cols["ref"],
                    cols["ref2"], cols["shares"], cols["price"], cols["side"], cols["aux"],
                )
                if stats is not None:
                    stats.messages += seen
                    stats.rows += rows
                if rows:
                    out = np.empty(rows, dtype=EVENT_DTYPE)
                    for name in FIELDS:
                        out[name] = cols[name][:rows]
                    yield out
                if rows < ROW_CAP:
                    break
            carry = data[pos:]
            if stats is not None:
                stats.bytes_in += len(chunk)
            if not chunk:
                if carry:
                    raise ValueError(f"{len(carry)} trailing bytes do not form a message")
                break


def directory(path: str | Path, symbols: set[str]) -> dict[str, int]:
    """Stock-locate for each wanted symbol, from the stock-directory (R) messages.

    The directory is sent at the start of the day, so only the first batch is read.
    """
    found: dict[str, int] = {}
    first = next(iter_events(path, None), None)
    if first is None:
        return found
    for row in first[first["kind"] == ord("R")]:
        name = stock_name(int(row["ref"]))
        if name in symbols:
            found[name] = int(row["loc"])
    return found
