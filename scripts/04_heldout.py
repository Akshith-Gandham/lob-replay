import json, os, sys, argparse, time
sys.path.insert(0, "heldout")
from cases import CASES
from lobsim.engine import _book as cy
from lobsim.engine import reference as py
from lobreplay.manifest import manifest

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
a = ap.parse_args()
t0 = time.time()


def run_case(mod, case):
    book = mod.LimitOrderBook(case["stp_mode"])
    diffs = []
    for i, (op, exp) in enumerate(zip(case["ops"], case["expect"]["steps"])):
        got = {}
        try:
            if op[0] == "limit":
                _, oid, side, px, qty, tr, tif, po = op
                trades = book.submit(mod.Order(oid, side, px, qty, trader_id=tr, tif=tif, post_only=po))
                got["trades"] = [(t.price, t.quantity, t.aggressor_order_id, t.passive_order_id) for t in trades]
            elif op[0] == "market":
                _, oid, side, qty, tr = op
                trades = book.submit(mod.Order(oid, side, 0, qty, trader_id=tr, order_type="market"))
                got["trades"] = [(t.price, t.quantity, t.aggressor_order_id, t.passive_order_id) for t in trades]
            elif op[0] == "cancel":
                got["cancel"] = bool(book.cancel(op[1]))
            elif op[0] == "modify":
                book.modify_reduce(op[1], op[2])
                got["trades"] = []
        except Exception as e:
            got["exc"] = type(e).__name__
        got["bids"] = [tuple(x) for x in book.bid_levels()]
        got["asks"] = [tuple(x) for x in book.ask_levels()]
        want = {k: ([tuple(t) for t in v] if k in ("trades", "bids", "asks") else v) for k, v in exp.items()}
        if "trades" in want and "trades" not in got and "exc" in got:
            pass
        if got != want:
            diffs.append({"step": i, "op": list(op), "want": want, "got": got})
    return diffs


out = {"cases": len(CASES), "engines": {}}
for name, mod in (("cy", cy), ("py", py)):
    fails, amb_fails = [], []
    for c in CASES:
        d = run_case(mod, c)
        if d:
            (amb_fails if c["ambiguous"] else fails).append({"case": c["name"], "ambiguous": c["ambiguous"], "diffs": d[:3]})
    out["engines"][name] = {"fail_determined": len(fails), "fail_ambiguous": len(amb_fails), "failures": fails + amb_fails}
out["n_ambiguous"] = sum(1 for c in CASES if c["ambiguous"])
out["n_determined"] = out["cases"] - out["n_ambiguous"]
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
man = manifest("heldout_engine", vars(a), {}, [], time.time() - t0)
json.dump({"metrics": {k: v for k, v in out.items()}, "manifest": man}, open(a.out, "w"), indent=1, default=str)
print({"cases": out["cases"], "determined": out["n_determined"], "ambiguous": out["n_ambiguous"],
       **{n: (e["fail_determined"], e["fail_ambiguous"]) for n, e in out["engines"].items()}})
