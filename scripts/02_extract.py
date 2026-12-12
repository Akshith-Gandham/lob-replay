import argparse, json, os, time
import numpy as np
from lobreplay import itch

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--symbols", default="AAPL,MSFT,INTC,AMZN,GOOGL")
a = ap.parse_args()
day = os.path.basename(a.file).split(".")[0]
os.makedirs(a.out, exist_ok=True)
syms = set(a.symbols.split(","))
loc = itch.directory(a.file, syms)
missing = sorted(syms - set(loc))
st = itch.ParseStats()
t0 = time.time()
parts = list(itch.iter_events(a.file, set(loc.values()), st))
ev = np.concatenate(parts)
np.save(os.path.join(a.out, f"{day}.npy"), ev)
meta = {"day": day, "locates": loc, "missing": missing, "messages": st.messages, "rows": st.rows,
        "bytes_gz": st.bytes_in, "wall_s": round(time.time() - t0, 1)}
json.dump(meta, open(os.path.join(a.out, f"{day}.json"), "w"), indent=1)
print(meta, flush=True)
