# Independent reference model for the LOB spec (PROJECT.md 'Matching engine' + 'Error contract').
# Plain lists and dicts, no cleverness. Written without reading any engine code.
# Resting orders live in two python lists; list order == time priority.

INT_MAX = 2 ** 63 - 1
INT_MIN = -(2 ** 63)


def _chk_int(v):
    if isinstance(v, bool) or not isinstance(v, int):
        raise TypeError("not an int")
    if v > INT_MAX or v < INT_MIN:
        raise OverflowError("int64")


class Model:
    def __init__(self, stp):
        self.stp = stp
        self.bids = []
        self.asks = []

    def live_ids(self):
        return [o["id"] for o in self.bids + self.asks]

    def find(self, oid):
        for o in self.bids + self.asks:
            if o["id"] == oid:
                return o
        return None

    def _remove(self, o):
        if o in self.bids:
            self.bids.remove(o)
        else:
            self.asks.remove(o)

    def _validate(self, oid, price, qty, check_price):
        _chk_int(oid)
        if check_price:
            _chk_int(price)
        _chk_int(qty)
        if qty <= 0:
            raise ValueError("qty")
        if check_price and price <= 0:
            raise ValueError("price")
        if oid in self.live_ids():
            raise ValueError("dup")

    def _cands(self, side, price):
        if side == "buy":
            out = sorted(self.asks, key=lambda o: o["price"])
            if price is not None:
                out = [o for o in out if o["price"] <= price]
        else:
            out = sorted(self.bids, key=lambda o: -o["price"])
            if price is not None:
                out = [o for o in out if o["price"] >= price]
        return out

    def _is_self(self, trader, o):
        return self.stp != "none" and trader != 0 and o["trader"] == trader

    def _takeable(self, side, price, trader):
        total = 0
        for o in self._cands(side, price):
            if self._is_self(trader, o):
                if self.stp == "cancel_oldest":
                    continue
                break
            total += o["qty"]
        return total

    def _match(self, oid, side, price, qty, trader):
        trades = []
        rem = qty
        dropped = False
        while rem > 0:
            c = self._cands(side, price)
            if not c:
                break
            o = c[0]
            if self._is_self(trader, o):
                if self.stp == "cancel_newest":
                    dropped = True
                    break
                if self.stp == "cancel_oldest":
                    self._remove(o)
                    continue
                self._remove(o)
                dropped = True
                break
            f = min(rem, o["qty"])
            trades.append((o["price"], f, oid, o["id"]))
            rem -= f
            o["qty"] -= f
            if o["qty"] == 0:
                self._remove(o)
        return trades, rem, dropped

    def limit(self, oid, side, price, qty, trader=0, tif="gtc", post_only=False):
        self._validate(oid, price, qty, True)
        if post_only and tif == "gtc":
            c = self._cands(side, price)
            if c:
                return []
        if tif == "fok":
            if self._takeable(side, price, trader) < qty:
                return []
        trades, rem, dropped = self._match(oid, side, price, qty, trader)
        if rem > 0 and not dropped and tif == "gtc":
            o = {"id": oid, "trader": trader, "price": price, "qty": rem}
            (self.bids if side == "buy" else self.asks).append(o)
        return trades

    def market(self, oid, side, qty, trader=0):
        self._validate(oid, None, qty, False)
        trades, rem, dropped = self._match(oid, side, None, qty, trader)
        return trades

    def cancel(self, oid):
        o = self.find(oid)
        if o is None:
            return False
        self._remove(o)
        return True

    def modify(self, oid, new_qty):
        _chk_int(oid)
        _chk_int(new_qty)
        o = self.find(oid)
        if o is None:
            raise KeyError(oid)
        if new_qty <= 0 or new_qty >= o["qty"]:
            raise ValueError("modify")
        o["qty"] = new_qty

    def levels(self):
        def agg(lst, rev):
            d = {}
            for o in lst:
                t = d.setdefault(o["price"], [0, 0])
                t[0] += o["qty"]
                t[1] += 1
            return [(p, d[p][0], d[p][1]) for p in sorted(d, reverse=rev)]
        return agg(self.bids, True), agg(self.asks, False)


def apply(m, op):
    kind = op[0]
    try:
        if kind == "limit":
            _, oid, side, price, qty, trader, tif, po = op
            r = {"trades": m.limit(oid, side, price, qty, trader, tif, po)}
        elif kind == "market":
            _, oid, side, qty, trader = op
            r = {"trades": m.market(oid, side, qty, trader)}
        elif kind == "cancel":
            r = {"cancel": m.cancel(op[1])}
        elif kind == "modify":
            m.modify(op[1], op[2])
            r = {"trades": []}
        else:
            raise AssertionError(kind)
    except (TypeError, ValueError, KeyError, OverflowError) as e:
        r = {"exc": type(e).__name__}
    r["bids"], r["asks"] = m.levels()
    return r


def run(stp, ops):
    m = Model(stp)
    return [apply(m, op) for op in ops]
