import gzip
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest

import itch_encode as enc
from lobreplay import itch


def stream():
    return b"".join([
        enc.sys_event(1, "O"),
        enc.directory(7, "AAPL"), enc.directory(9, "MSFT"),
        enc.add(7, 100, 11, "B", 300, "AAPL", 1_000_000),
        enc.add(9, 101, 12, "S", 50, "MSFT", 1_010_000),
        enc.add(7, 102, 13, "S", 20, "AAPL", 1_000_100, mpid="NSDQ"),
        enc.execute(7, 103, 11, 100, 555),
        enc.execute_px(7, 104, 13, 5, 556, 1_000_050),
        enc.cancel(7, 105, 11, 50),
        enc.replace(7, 106, 11, 14, 150, 999_900),
        enc.trade(7, 107, 0, "B", 10, "AAPL", 1_000_000, 557),
        enc.delete(7, 108, 14),
        enc.halt(7, 109, "AAPL", "H"),
        enc.delete(9, 110, 12),
    ])


def test_known_answer_parse(tmp_path):
    p = tmp_path / "day.bin"
    p.write_bytes(stream())
    stats = itch.ParseStats()
    ev = np.concatenate(list(itch.iter_events(p, {7}, stats)))
    assert stats.messages == 14
    kinds = bytes(ev["kind"]).decode()
    assert kinds == "SRRAFECXUPDH"
    a = ev[ev["kind"] == ord("A")][0]
    assert (a["ts"], a["ref"], a["shares"], a["price"], bytes([a["side"]])) == (100, 11, 300, 1_000_000, b"B")
    e = ev[ev["kind"] == ord("E")][0]
    assert (e["ref"], e["shares"], e["ref2"]) == (11, 100, 555)
    c = ev[ev["kind"] == ord("C")][0]
    assert (c["shares"], c["price"]) == (5, 1_000_050)
    u = ev[ev["kind"] == ord("U")][0]
    assert (u["ref"], u["ref2"], u["shares"], u["price"]) == (11, 14, 150, 999_900)
    p_ = ev[ev["kind"] == ord("P")][0]
    assert (p_["shares"], p_["price"], p_["ref2"]) == (10, 1_000_000, 557)
    assert set(bytes(ev["kind"][ev["loc"] == 9]).decode()) == {"R"}


def test_directory(tmp_path):
    p = tmp_path / "day.gz"
    p.write_bytes(gzip.compress(stream()))
    assert itch.directory(p, {"AAPL", "MSFT", "ZZZZ"}) == {"AAPL": 7, "MSFT": 9}


def test_chunk_boundary_independent(tmp_path, monkeypatch):
    p = tmp_path / "day.bin"
    p.write_bytes(stream())
    whole = np.concatenate(list(itch.iter_events(p, {7, 9})))
    for size in (7, 13, 40):
        monkeypatch.setattr(itch, "CHUNK_BYTES", size)
        part = np.concatenate(list(itch.iter_events(p, {7, 9})))
        assert np.array_equal(whole, part)


def test_row_cap_overflow(tmp_path, monkeypatch):
    p = tmp_path / "day.bin"
    p.write_bytes(stream())
    whole = np.concatenate(list(itch.iter_events(p, {7, 9})))
    monkeypatch.setattr(itch, "ROW_CAP", 3)
    part = np.concatenate(list(itch.iter_events(p, {7, 9})))
    assert np.array_equal(whole, part)


def test_truncated_file_raises(tmp_path):
    p = tmp_path / "day.bin"
    p.write_bytes(stream()[:-3])
    with pytest.raises(ValueError):
        list(itch.iter_events(p, {7}))
