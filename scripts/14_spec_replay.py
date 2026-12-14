import argparse, glob, json, time
from lobsim.engine import _book as cy
from lobsim.engine import reference as py
from lobreplay.manifest import manifest

ap = argparse.ArgumentParser()
ap.add_argument("--traces", default="data/itf/*.itf.json")
ap.add_argument("--out", default="results/spec_replay.json")
a = ap.parse_args()


def val(x):
    if isinstance(x, dict) and "#bigint" in x:
        return int(x["#bigint"])
    if isinstance(x, dict):
        return {k: val(v) for k, v in x.items() if k != "#meta"}
    if isinstance(x, list):
        return [val(v) for v in x]
    return x


def project(e):
    k = e["kind"]
    if k == "submit":
        return {"type": "submit", "order_id": e["id"]}
    if k == "trade":
        return {"type": "trade", "price": e["price"], "quantity": e["qty"], "aggressor_order_id": e["id"], "passive_order_id": e["id2"],
                "aggressor_trader_id": e["t1"], "passive_trader_id": e["t2"]}
    if k == "rest":
        return {"type": "rest", "order_id": e["id"], "price": e["price"], "quantity": e["qty"]}
    if k.startswith("expire_"):
        return {"type": "expire", "order_id": e["id"], "quantity": e["qty"], "reason": k[7:]}
    if k == "reject":
        return {"type": "reject", "order_id": e["id"], "reason": "post_only_would_take"}
    if k == "modify_reduce":
        return {"type": "modify_reduce", "order_id": e["id"], "new_quantity": e["qty"]}
    return {"type": k, "order_id": e["id"]}


KEEP = {"submit": ("order_id",), "trade": ("price", "quantity", "aggressor_order_id", "passive_order_id", "aggressor_trader_id", "passive_trader_id"),
        "rest": ("order_id", "price", "quantity"), "expire": ("order_id", "quantity", "reason"), "reject": ("order_id", "reason"),
        "modify_reduce": ("order_id", "new_quantity")}


def engine_events(evs):
    out = []
    for e in evs:
        keys = KEEP.get(e["type"], ("order_id",))
        out.append({"type": e["type"], **{k: e[k] for k in keys}})
    return out


def apply(mod, book, kind, op):
    book.clear_events()
    if kind in ("gtc", "post", "ioc", "fok", "market"):
        o = mod.Order(order_id=op["id"], side=op["side"], price=op["price"] if kind != "market" else 1, quantity=op["qty"], timestamp=0,
                      trader_id=op["trader"], order_type="market" if kind == "market" else "limit", tif=kind if kind in ("ioc", "fok") else "gtc",
                      post_only=kind == "post")
        book.submit(o)
    elif kind == "cancel":
        book.cancel(op["id"])
    elif kind == "modify":
        book.modify_reduce(op["id"], op["qty"])


def book_diff(book, spec_book):
    if book.order_count() != len(spec_book):
        return f"order_count {book.order_count()} != {len(spec_book)}"
    for side, lv in (("buy", book.bid_levels()), ("sell", book.ask_levels())):
        want = {}
        for o in spec_book:
            if o["side"] == side:
                t, c = want.get(o["price"], (0, 0))
                want[o["price"]] = (t + o["qty"], c + 1)
        got = {p: (t, c) for p, t, c in lv}
        if got != want:
            return f"{side} levels {got} != {want}"
    ahead = {}
    for o in spec_book:
        key = (o["side"], o["price"])
        want_ahead = ahead.get(key, 0)
        if not book.contains(o["id"]) or book.queue_ahead(o["id"]) != want_ahead:
            return f"queue position of {o['id']}"
        ahead[key] = want_ahead + o["qty"]
    return None


t0 = time.time()
res = {"traces": 0, "transitions": 0, "mismatches": {"cy": 0, "py": 0}, "first": [], "kinds": {}, "stp": {}, "events": {}}
states, core = set(), set()
for f in sorted(glob.glob(a.traces)):
    st = val(json.load(open(f)))["states"]
    res["traces"] += 1
    stp = st[0]["stp"]
    res["stp"][stp] = res["stp"].get(stp, 0) + 1
    books = {"cy": cy.LimitOrderBook(stp_mode=stp), "py": py.LimitOrderBook(stp_mode=stp)}
    for s in st:
        states.add(json.dumps(s, sort_keys=True))
        core.add(json.dumps([s["book"], s["nextId"], s["stp"]], sort_keys=True))
    for s in st[1:]:
        res["transitions"] += 1
        kind = s["lastKind"]
        res["kinds"][kind] = res["kinds"].get(kind, 0) + 1
        want = [project(e) for e in s["last"]]
        for e in want:
            res["events"][e["type"] + (":" + e["reason"] if e["type"] == "expire" else "")] = res["events"].get(e["type"] + (":" + e["reason"] if e["type"] == "expire" else ""), 0) + 1
        for name, mod in (("cy", cy), ("py", py)):
            b = books[name]
            try:
                apply(mod, b, kind, s["lastOp"])
                why = None
                got = engine_events(b.events)
                if got != want:
                    why = f"events {got} != {want}"
                else:
                    why = book_diff(b, s["book"])
            except Exception as e:  # noqa: BLE001
                why = f"{type(e).__name__}: {e}"
            if why:
                res["mismatches"][name] += 1
                if len(res["first"]) < 10:
                    res["first"].append(dict(file=f, engine=name, kind=kind, op=s["lastOp"], stp=stp, why=str(why)[:400]))
res["distinct_states_full"] = len(states)
res["distinct_states_book_nextid_stp"] = len(core)
json.dump(dict(metrics=res, manifest=manifest("spec_replay", {"traces": a.traces}, {}, [0], time.time() - t0)), open(a.out, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "first"}, indent=1))
for x in res["first"]:
    print(x)
