import argparse, time
import numpy as np
from lobreplay import itch

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--symbols", default="AAPL,MSFT,INTC,AMZN,GOOGL")
ap.add_argument("--max_mb", type=int, default=0)
a = ap.parse_args()
syms = set(a.symbols.split(","))
t0 = time.time()
loc = itch.directory(a.file, syms)
print("directory", loc, round(time.time() - t0, 1), "s", flush=True)
st = itch.ParseStats()
counts = {}
t0 = time.time()
n = 0
for b in itch.iter_events(a.file, set(loc.values()), st):
    for k in np.unique(b["kind"]):
        counts[chr(k)] = counts.get(chr(k), 0) + int((b["kind"] == k).sum())
    n += 1
    if a.max_mb and st.bytes_in > a.max_mb * 2**20:
        break
print("messages", st.messages, "rows", st.rows, "in", round(time.time() - t0, 1), "s", flush=True)
print(dict(sorted(counts.items())))
