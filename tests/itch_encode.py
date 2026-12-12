import struct

STOCK = lambda s: s.ljust(8).encode()


def frame(body: bytes) -> bytes:
    return struct.pack(">H", len(body)) + body


def head(t: str, loc: int, ts: int) -> bytes:
    return t.encode() + struct.pack(">HH", loc, 0) + ts.to_bytes(6, "big")


def sys_event(ts, code="O"):
    return frame(head("S", 0, ts) + code.encode())


def directory(loc, name, ts=0):
    return frame(head("R", loc, ts) + STOCK(name) + b"Q" + b"N" + struct.pack(">I", 100) + b"N" + b" " + b"P" + b" " + b"N" + b" " + struct.pack(">I", 1) + b"N")


def add(loc, ts, ref, side, shares, name, price, mpid=None):
    body = head("F" if mpid else "A", loc, ts) + struct.pack(">Q", ref) + side.encode() + struct.pack(">I", shares) + STOCK(name) + struct.pack(">I", price)
    if mpid:
        body += mpid.encode()
    return frame(body)


def execute(loc, ts, ref, shares, match):
    return frame(head("E", loc, ts) + struct.pack(">QIQ", ref, shares, match))


def execute_px(loc, ts, ref, shares, match, price, printable="Y"):
    return frame(head("C", loc, ts) + struct.pack(">QIQ", ref, shares, match) + printable.encode() + struct.pack(">I", price))


def cancel(loc, ts, ref, shares):
    return frame(head("X", loc, ts) + struct.pack(">QI", ref, shares))


def delete(loc, ts, ref):
    return frame(head("D", loc, ts) + struct.pack(">Q", ref))


def replace(loc, ts, old, new, shares, price):
    return frame(head("U", loc, ts) + struct.pack(">QQII", old, new, shares, price))


def trade(loc, ts, ref, side, shares, name, price, match):
    return frame(head("P", loc, ts) + struct.pack(">Q", ref) + side.encode() + struct.pack(">I", shares) + STOCK(name) + struct.pack(">I", price) + struct.pack(">Q", match))


def halt(loc, ts, name, state):
    return frame(head("H", loc, ts) + STOCK(name) + state.encode() + b" " + b"    ")
