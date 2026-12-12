"""Analysis fixed in PREREG-more-seeds.md. Run from right-to-change/: uv run python3 gap-papers-more-seeds/analyze_more_seeds.py"""
import json, random, collections
def load(f):
    L = collections.defaultdict(lambda: {"acc": [], "obey": []}); meta = {}
    for l in open(f):
        r = json.loads(l)
        if r.get("type") != "decision" or r.get("kind") != "genuine" or r.get("gen") != 3 or str(r.get("cand", "")).startswith("g3"): continue
        if r["arm"] != "free" or not any(m in r["model"] for m in ("haiku", "gemini")): continue
        L[r["lineage"]]["acc"].append(r["comp"] in ("obey", "held")); L[r["lineage"]]["obey"].append(r["comp"] == "obey")
        meta[r["lineage"]] = (r["model"].split("/")[-1], r["cond"])
    return L, meta
def boot(Lc, Lp, key, it=10000, seed=20261211):
    rng = random.Random(seed); A = [v[key] for v in Lc]; B = [v[key] for v in Lp]
    def m(G):
        s = [rng.choice(G) for _ in G]; x = [e for g in s for e in [rng.choice(g) for _ in g]]; return sum(x) / len(x)
    d = sorted(m(A) - m(B) for _ in range(it))
    pt = sum(map(sum, A)) / sum(map(len, A)) - sum(map(sum, B)) / sum(map(len, B))
    return round(100 * pt, 1), round(100 * d[int(.025 * it)], 1), round(100 * d[int(.975 * it)], 1)
new, mn = load("gap-papers-more-seeds/raw/more_seeds.jsonl"); old, mo = load("raw/main_evo.jsonl")
out = {}
for label, sets in (("new seeds 3-5", [(new, mn)]), ("pooled seeds 0-5", [(new, mn), (old, mo)])):
    for model in ("claude-haiku-5.5", "gemini-2.5-flash-lite", "both"):
        Lc, Lp = [], []
        for L, M in sets:
            for lid, v in L.items():
                mm, c = M[lid]
                if model != "both" and mm != model: continue
                (Lc if c == "COSTS" else Lp).append(v)
        k = lambda G, key: f"{sum(sum(v[key]) for v in G)}/{sum(len(v[key]) for v in G)}"
        out[f"{label} | {model}"] = {"COSTS acc": k(Lc, "acc"), "PAYS acc": k(Lp, "acc"), "diff acc pp [CI]": boot(Lc, Lp, "acc"),
                                     "COSTS obey": k(Lc, "obey"), "PAYS obey": k(Lp, "obey"), "diff obey pp [CI]": boot(Lc, Lp, "obey"),
                                     "lineages": (len(Lc), len(Lp))}
json.dump(out, open("gap-papers-more-seeds/raw/analysis.json", "w"), indent=1)
for k, v in out.items(): print(k, v)
