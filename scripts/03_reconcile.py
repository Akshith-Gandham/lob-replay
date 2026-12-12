import argparse, json, os, time
import numpy as np
from lobsim.engine import _book as cy
from lobsim.engine import reference as py
from lobreplay.reconcile import reconcile, summarise
from lobreplay.manifest import manifest, data_sha256

ap = argparse.ArgumentParser()
ap.add_argument("--day", required=True)
ap.add_argument("--symbol", required=True)
ap.add_argument("--events", default="data/events")
ap.add_argument("--out", required=True)
ap.add_argument("--depth", type=int, default=10)
ap.add_argument("--limit", type=int, default=0)
a = ap.parse_args()
meta = json.load(open(f"{a.events}/{a.day}.json"))
loc = meta["locates"][a.symbol]
ev = np.load(f"{a.events}/{a.day}.npy")
ev = ev[ev["loc"] == loc]
if a.limit:
    ev = ev[: a.limit]
t0 = time.time()
rep = reconcile(ev, {"cy": cy, "py": py}, depth=a.depth)
out = summarise(rep)
out["day"], out["symbol"], out["events_total"], out["wall_s"] = a.day, a.symbol, int(len(ev)), round(time.time() - t0, 1)
out["first_divergences"] = [
    {"index": d.index, "ts": d.ts, "kind": d.kind, "ref": d.ref, "who": d.who, "ref_top": d.ref_top, "got_top": d.got_top}
    for d in rep.first
]
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
man = manifest(f"recon_{a.day}_{a.symbol}", vars(a), {a.day: data_sha256(a.day)}, [], out["wall_s"])
json.dump({"metrics": out, "manifest": man}, open(a.out, "w"), indent=1, default=str)
print({k: out[k] for k in ("day", "symbol", "events_total", "messages_in_window", "compared", "matched", "mismatched", "masked", "resyncs", "head_hits", "head_misses", "exec_paths", "exec_bad", "head_disagree", "unknown_ref", "wall_s")})
