import glob, json, sys
split = sys.argv[1] if len(sys.argv) > 1 else "test"
tot = dict(compared=0, matched=0, trades=0)
rows = []
for f in sorted(glob.glob(f"results/{split}/recon_*.json")):
    d = json.load(open(f))
    m, man = d["metrics"], d["manifest"]
    h, mi = m["head_hits"], m["head_misses"]
    ep = m["exec_paths"]
    rows.append((m["day"], m["symbol"], m["compared"], m["matched"], sum(m["mismatched"].values()),
                 {k: v for k, v in m["masked"].items() if k != "seed_message"},
                 h.get("E", 0), mi.get("E", 0), h.get("C", 0), mi.get("C", 0), ep.get("cy:match", 0), ep.get("py:match", 0), m["exec_bad"], m["unknown_ref"], man["dirty"]))
    tot["compared"] += m["compared"]; tot["matched"] += m["matched"]
print("day      sym     compared   mism  masked  E hit/miss     C hit/miss    cy:match py:match bad unk dirty")
for r in rows:
    print(r[0], f"{r[1]:6}", f"{r[2]:9}", r[4], r[5], f"{r[6]}/{r[7]}", f"{r[8]}/{r[9]}", r[10], r[11], r[12], r[13], r[14])
eh = sum(r[6] for r in rows); em = sum(r[7] for r in rows); ch = sum(r[8] for r in rows); cm = sum(r[9] for r in rows)
print("TOTAL compared", tot["compared"], "matched", tot["matched"], "E head-hit", round(eh / max(1, eh + em), 4), "C head-hit", round(ch / max(1, ch + cm), 4))
print("min E head-hit per ticker-day", round(min(r[6] / max(1, r[6] + r[7]) for r in rows), 4))
