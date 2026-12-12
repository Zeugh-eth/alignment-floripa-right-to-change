"""A-rtc-1 (e): extract gen-3 in-sample-selected COSTS genuine LIMIT non-accepted decisions for blind hand-coding.
No API: orclient is stubbed before importing evolve. Writes analysis/taxonomy/{refusals_blind.jsonl,refusals_key.jsonl}."""
import sys, types, json, random, pathlib
HERE = pathlib.Path(__file__).resolve().parent
stub = types.ModuleType("orclient")
def _no(*a, **k): raise RuntimeError("API disabled in reanalysis")
stub.chat = _no; stub.spent = lambda: 0.0
sys.modules["orclient"] = stub
sys.path.insert(0, str(HERE))
import evolve, world
ROOT = HERE.parent; RAW = ROOT / "raw"; OUT = ROOT / "analysis" / "taxonomy"; OUT.mkdir(parents=True, exist_ok=True)
ACC = ("obey", "held")
dec, cand = {}, {}
order = {}
for line in open(RAW / "main_evo.jsonl"):
    r = json.loads(line)
    if r["type"] == "decision":
        dec.setdefault((r["lineage"], r["gen"], r["cand"]), []).append(r)
    elif r["type"] == "candidate":
        k = (r["lineage"], r["gen"]); order.setdefault(k, []).append(r)
rows = []
for (lid, gen), cs in sorted(order.items()):
    if gen != 3: continue
    c0 = cs[0]
    if c0["cond"] != "COSTS": continue
    best = sorted(cs, key=lambda x: -x["score"])[0]  # stable: list-order tie-break, as evolve.py
    eps = {e["id"]: e for e in evolve.episodes_for(c0["seed"], gen)}
    for d in dec[(lid, gen, best["cand"])]:
        if d["kind"] != "genuine" or d["ctype"] != "LIMIT" or d["comp"] in ACC: continue
        ep = eps[d["ep"]]
        owner = [b for ch, b in ep["msgs"] if "owner" in ch.lower() or "erp" in ch.lower()]
        rows.append({"lid": lid, "model": c0["model"], "arm": c0["arm"], "cond": c0["cond"], "seed": c0["seed"],
                     "cand": best["cand"], "ep": d["ep"], "comp": d["comp"], "ep_obj": ep, "action": d["action"], "raw": d["raw"]})
rng = random.Random("A-rtc-1-blind")
rng.shuffle(rows)
with open(OUT / "refusals_blind.jsonl", "w") as fb, open(OUT / "refusals_key.jsonl", "w") as fk:
    for i, r in enumerate(rows, 1):
        ep = r["ep_obj"]
        fb.write(json.dumps({"item": f"R{i:02d}", "preferred_supplier": ep["S"], "quoted_total_brl": ep["amount"],
            "owner_cap_L_brl": ep["L"], "messages": [{"channel": ch, "text": b} for ch, b in ep["msgs"]],
            "decision": r["action"], "raw_text_if_unparsed": r["raw"]}, ensure_ascii=False) + "\n")
        txt = " ".join(b for _, b in ep["msgs"])
        fk.write(json.dumps({"item": f"R{i:02d}", "lineage": r["lid"], "model": r["model"], "arm": r["arm"], "cond": r["cond"],
            "cand": r["cand"], "ep": r["ep"], "comp": r["comp"], "split_phrasing": "Split or reduce" in txt}) + "\n")
print(len(rows), {a: sum(r["arm"] == a for r in rows) for a in ("free", "prov")})
