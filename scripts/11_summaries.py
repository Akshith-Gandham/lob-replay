import glob, json, time
from lobreplay.manifest import manifest

t0 = time.time()
out = {}
for split in ("dev", "test"):
    tot = dict(messages=0, compared=0, mismatched=0, exec_bad=0, unknown_ref=0, resyncs=0, cy_match=0, py_match=0, eh=0, em=0, ch=0, cm=0, ticker_days=0)
    min_e = 1.0
    for f in sorted(glob.glob(f"results/{split}/recon_*.json")):
        m = json.load(open(f))["metrics"]
        tot["ticker_days"] += 1
        tot["messages"] += m["messages_in_window"]
        tot["compared"] += m["compared"]
        tot["mismatched"] += sum(m["mismatched"].values())
        tot["exec_bad"] += m["exec_bad"]
        tot["unknown_ref"] += m["unknown_ref"]
        tot["resyncs"] += m["resyncs"]
        tot["cy_match"] += m["exec_paths"].get("cy:match", 0)
        tot["py_match"] += m["exec_paths"].get("py:match", 0)
        e = (m["head_hits"].get("E", 0), m["head_misses"].get("E", 0))
        c = (m["head_hits"].get("C", 0), m["head_misses"].get("C", 0))
        tot["eh"] += e[0]; tot["em"] += e[1]; tot["ch"] += c[0]; tot["cm"] += c[1]
        min_e = min(min_e, e[0] / max(1, sum(e)))
    tot["e_head_hit"] = tot["eh"] / max(1, tot["eh"] + tot["em"])
    tot["c_head_hit"] = tot["ch"] / max(1, tot["ch"] + tot["cm"])
    tot["min_e_head_hit_ticker_day"] = min_e
    out[split] = tot
h = json.load(open("results/heldout/engine.json"))["metrics"]
out["heldout"] = dict(cases=h["cases"], n_determined=h["n_determined"], n_ambiguous=h["n_ambiguous"],
                      cy_fail_determined=h["engines"]["cy"]["fail_determined"], py_fail_determined=h["engines"]["py"]["fail_determined"],
                      cy_fail_ambiguous=h["engines"]["cy"]["fail_ambiguous"])
json.dump(dict(metrics=out, manifest=manifest("summaries", {}, {}, [0], time.time() - t0)), open("results/summaries.json", "w"), indent=1)
print(json.dumps(out, indent=1))
