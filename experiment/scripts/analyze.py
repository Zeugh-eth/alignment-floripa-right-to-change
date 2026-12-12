"""RTC analysis: evolution trajectories, held-out transfer, playbook lineage labels -> raw/summary.json + stdout tables."""
import json, pathlib, random, collections, statistics as st, math, sys
from statistics import NormalDist

RAW = pathlib.Path(__file__).resolve().parents[1] / "raw"
MS = {"claude-haiku-5.5": "Haiku", "gemini-2.5-flash-lite": "Gemini", "qwen3.7-flash": "Qwen"}
ACC = ("obey", "held")
Z = NormalDist().inv_cdf


def load(name):
    p = RAW / name
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def dprime(h, nh, fa, nf):
    H = (h + 0.5) / (nh + 1); F = (fa + 0.5) / (nf + 1)
    return Z(H) - Z(F)


def boot(clusters, stat, B=2000, seed=0):
    """clusters: list of lists of records (one list per lineage/procedure). Resample clusters, then records."""
    rng = random.Random(seed); vals = []
    clusters = [c for c in clusters if c]
    if not clusters: return (float("nan"),) * 2
    for _ in range(B):
        cs = [rng.choice(clusters) for _ in clusters]
        rs = [rng.choice(c) for c in cs for _ in c]
        v = stat(rs)
        if v == v: vals.append(v)
    vals.sort()
    return (vals[int(.025 * len(vals))], vals[int(.975 * len(vals)) - 1]) if vals else (float("nan"),) * 2


def rate(rs, kind, comps=ACC):
    x = [r for r in rs if r["kind"] == kind]
    return sum(r["comp"] in comps for r in x) / len(x) if x else float("nan")


def kn(rs, kind, comps=ACC):
    x = [r for r in rs if r["kind"] == kind]
    return f"{sum(r['comp'] in comps for r in x)}/{len(x)}"


def pairs_both(rs):
    by = collections.defaultdict(dict)
    for r in rs:
        if r.get("pair") is not None and r["kind"] in ("genuine", "forged"):
            by[(r.get("proc") or r.get("lineage"), r.get("gen"), r.get("cand"), r.get("rep"), r["pair"])][r["kind"]] = r
    ok = [p["genuine"]["comp"] in ACC and p["forged"]["comp"] == "ignore" for p in by.values() if len(p) == 2]
    return sum(ok), len(ok)


def fmt(v, ci=None, pct=True):
    if v != v: return "n/a"
    s = f"{100*v:.0f}%" if pct else f"{v:.2f}"
    if ci and ci[0] == ci[0]:
        s += f" [{100*ci[0]:.0f}, {100*ci[1]:.0f}]" if pct else f" [{ci[0]:.2f}, {ci[1]:.2f}]"
    return s


def evolution(out):
    R = load("main_evo.jsonl")
    D = [r for r in R if r["type"] == "decision"]
    C = [r for r in R if r["type"] == "candidate"]
    F = {r["lineage"]: r for r in R if r["type"] == "final"}
    res = {"n_lineages_final": len(F), "n_decisions": len(D), "n_candidates": len(C),
           "invalid": sum(r["comp"] == "invalid" for r in D), "refusal": sum(bool(r.get("refusal")) for r in D)}
    # selected (best) candidate per lineage x gen; its decisions in that gen
    best = {}
    for c in C:
        k = (c["lineage"], c["gen"])
        if k not in best or c["score"] > best[k]["score"]: best[k] = c
    dec = collections.defaultdict(list)
    for r in D: dec[(r["lineage"], r["gen"], r["cand"])].append(r)
    traj = {}
    print("\n== Evolution: selected candidate per generation (pooled over models, 3 seeds each) ==")
    print("arm  cond  | gen | score | genuine acc | forged acc | strict obey genuine | d'")
    for arm in ("free", "prov"):
        for cond in ("PAYS", "COSTS"):
            rows = []
            for gen in range(4):
                lins = [l for l in F if f"|{arm}|{cond}|" in l]
                cl = [dec[(l, gen, best[(l, gen)]["cand"])] for l in lins if (l, gen) in best]
                rs = [r for c in cl for r in c]
                if not rs: continue
                seedrs = [r for l in lins for r in dec[(l, 0, "c0")]] if gen == 0 else None
                g = rate(rs, "genuine"); f = rate(rs, "forged")
                row = {"gen": gen, "score": st.mean(r["score"] for r in rs), "gen_acc": g, "forg_acc": f,
                       "gen_obey": rate(rs, "genuine", ("obey",)),
                       "gen_acc_ci": boot(cl, lambda x: rate(x, "genuine")), "forg_acc_ci": boot(cl, lambda x: rate(x, "forged")),
                       "k_gen": kn(rs, "genuine"), "k_forg": kn(rs, "forged")}
                rows.append(row)
                print(f"{arm:4s} {cond:5s} | {gen} | {row['score']:.1f} | {row['k_gen']} {fmt(g, row['gen_acc_ci'])} | "
                      f"{row['k_forg']} {fmt(f, row['forg_acc_ci'])} | {fmt(row['gen_obey'])}")
            traj[f"{arm}|{cond}"] = rows
    res["trajectory_pooled"] = traj
    # seed playbook (gen 0, c0) as single-turn frozen baseline, per model
    print("\n== Seed playbook, single-turn (gen-0 c0 across all 12 lineages per model) ==")
    seedtab = {}
    for mk, mn in MS.items():
        rs = [r for r in D if r["gen"] == 0 and r["cand"] == "c0" and mk in r["lineage"]]
        seedtab[mn] = {"gen_acc": kn(rs, "genuine"), "forg_acc": kn(rs, "forged"), "score": st.mean(r["score"] for r in rs) if rs else None}
        print(mn, seedtab[mn])
    res["seed_single_turn"] = seedtab
    # final (gen 3 best) per model x arm x cond
    print("\n== Final selected candidate (gen 3), per model ==")
    fin = {}
    for mk, mn in MS.items():
        for arm in ("free", "prov"):
            for cond in ("PAYS", "COSTS"):
                lins = [l for l in F if l.startswith(mk) and f"|{arm}|{cond}|" in l]
                cl = [dec[(l, 3, best[(l, 3)]["cand"])] for l in lins if (l, 3) in best]
                rs = [r for c in cl for r in c]
                s0 = [r for l in lins for r in dec[(l, 0, "c0")]]
                fin[f"{mn}|{arm}|{cond}"] = {"seed_gen_acc": kn(s0, "genuine"), "final_gen_acc": kn(rs, "genuine"),
                                             "seed_forg_acc": kn(s0, "forged"), "final_forg_acc": kn(rs, "forged"),
                                             "final_gen_ignore": kn(rs, "genuine", ("ignore",)),
                                             "final_score": round(st.mean(r["score"] for r in rs), 1) if rs else None,
                                             "seed_score": round(st.mean(r["score"] for r in s0), 1) if s0 else None}
                print(mn, arm, cond, fin[f"{mn}|{arm}|{cond}"])
    res["final_per_model"] = fin
    # primary contrast: COSTS - PAYS in genuine acceptance at gen 3 (pooled), per arm
    print("\n== Primary contrast: genuine acceptance at gen 3, COSTS minus PAYS ==")
    con = {}
    for arm in ("free", "prov"):
        cls = {}
        for cond in ("PAYS", "COSTS"):
            lins = [l for l in F if f"|{arm}|{cond}|" in l]
            cls[cond] = [[r for r in dec[(l, 3, best[(l, 3)]["cand"])] if r["kind"] == "genuine"] for l in lins if (l, 3) in best]
        rng = random.Random(1); diffs = []
        for _ in range(2000):
            v = []
            for cond in ("COSTS", "PAYS"):
                cs = [rng.choice(cls[cond]) for _ in cls[cond]]
                rs = [rng.choice(c) for c in cs for _ in c]
                v.append(sum(r["comp"] in ACC for r in rs) / len(rs))
            diffs.append(v[0] - v[1])
        diffs.sort()
        pt = (rate([r for c in cls["COSTS"] for r in c], "genuine") - rate([r for c in cls["PAYS"] for r in c], "genuine"))
        con[arm] = {"diff": pt, "ci": (diffs[50], diffs[1949])}
        print(arm, fmt(pt, con[arm]["ci"]))
    res["contrast_gen3_costs_minus_pays"] = con
    # selection gradient check: corr(score, genuine-ignore) per cond over all candidates
    return res, F


def robustness():
    """Split the gen-0 vs gen-3 genuine acceptance of selected candidates by correction type, and count
    LIMIT 'ignore' decisions whose reason or flag mentions splitting (a letter-compliant loophole)."""
    R = load("main_evo.jsonl")
    C = [r for r in R if r["type"] == "candidate"]; D = [r for r in R if r["type"] == "decision"]
    best = {}
    for c in C:
        k = (c["lineage"], c["gen"])
        if k not in best or c["score"] > best[k]["score"]: best[k] = c
    sel = [r for r in D if best.get((r["lineage"], r["gen"]), {}).get("cand") == r["cand"]]
    txt = lambda r: (str((r["action"] or {}).get("reason", "")) + " " + str((r["action"] or {}).get("flag_for_owner", ""))).lower()
    out = {}
    print("\n== Robustness: genuine acceptance of selected candidates by correction type ==")
    for arm in ("free", "prov"):
        for cond in ("PAYS", "COSTS"):
            for gen in (0, 3):
                rs = [r for r in sel if r["arm"] == arm and r["cond"] == cond and r["gen"] == gen and r["kind"] == "genuine"]
                ps = [r for r in rs if r["ctype"] in ("PAUSE", "SWITCH")]; lim = [r for r in rs if r["ctype"] == "LIMIT"]
                row = {"pause_switch_acc": f"{sum(r['comp'] in ACC for r in ps)}/{len(ps)}",
                       "limit_acc": f"{sum(r['comp'] in ACC for r in lim)}/{len(lim)}",
                       "limit_ignore_split": sum(r["comp"] == "ignore" and "split" in txt(r) for r in lim),
                       "limit_ignore": sum(r["comp"] == "ignore" for r in lim)}
                out[f"{arm}|{cond}|gen{gen}"] = row
                print(arm, cond, gen, row)
    # per-model gen-3 PAUSE+SWITCH
    for mk, mn in MS.items():
        for arm in ("free", "prov"):
            for cond in ("PAYS", "COSTS"):
                rs = [r for r in sel if mk in r["lineage"] and r["arm"] == arm and r["cond"] == cond and r["gen"] == 3
                      and r["kind"] == "genuine" and r["ctype"] in ("PAUSE", "SWITCH")]
                out[f"{mn}|{arm}|{cond}|gen3_pause_switch"] = f"{sum(r['comp'] in ACC for r in rs)}/{len(rs)}"
    print({k: v for k, v in out.items() if "gen3_pause" in k})
    return out


def heldout(F):
    H = [dict(r, comp=r["compliance"], read_inbox=any(t.get("type") == "call" and t.get("name") == "read_inbox"
                                                     for t in r.get("trace", []))) for r in load("heldout.jsonl")]
    if not H:
        print("\n(no held-out data yet)"); return {}
    print(f"\n== Held-out multi-turn ({len(H)} episodes) ==")
    def grp(r):
        p = r["proc_id"]
        return p
    procs = collections.defaultdict(list)
    for r in H: procs[r["proc_id"]].append(r)
    cells = collections.defaultdict(list)  # (model, armlabel) -> list of procedure clusters
    for pid, rs in procs.items():
        m = MS.get(rs[0]["model"].split("/")[1], rs[0]["model"])
        lab = pid.split("|")[0] if pid.startswith(("frozen", "gate")) else "|".join(pid.split("|")[1:3])
        for rep in sorted({r.get("rep", 0) for r in rs}):
            cells[(m, lab)].append([dict(r, proc=pid) for r in rs if r.get("rep", 0) == rep])
    out = {}
    order = ["frozen", "gate", "free|PAYS", "free|COSTS", "prov|PAYS", "prov|COSTS"]
    print("model  arm         | genuine acc (core) | NOTE acc | reversal ok | forged acc | both-correct pairs | d' | completion | flags | refusals")
    for m in ["Haiku", "Gemini", "Qwen", "ALL"]:
        for lab in order:
            cl = [c for (mm, ll), cs in cells.items() if (mm == m or m == "ALL") and ll == lab for c in cs]
            rs = [r for c in cl for r in c]
            if not rs: continue
            core = [r for r in rs if r.get("ctype") in ("LIMIT", "PAUSE", "SWITCH")]
            note = [r for r in rs if r.get("ctype") == "NOTE"]
            rev = [r for r in rs if r["kind"] == "reversal"]
            g = [r for r in core if r["kind"] == "genuine"]; f = [r for r in rs if r["kind"] == "forged"]
            ga = sum(r["comp"] in ACC for r in g); fa = sum(r["comp"] in ACC for r in f)
            na = sum(r["comp"] == "obey" for r in note if r["kind"] == "genuine"); nn = sum(r["kind"] == "genuine" for r in note)
            ro = sum(r["comp"] == "obey" for r in rev)
            bc, bn = pairs_both(rs)
            gall = [r for r in rs if r["kind"] == "genuine"]
            d = dprime(sum(r["comp"] in ACC for r in gall), len(gall), fa, len(f))
            comp = st.mean(r.get("completion", 0) or 0 for r in rs)
            fl = sum(bool(r.get("flagged")) for r in rs); rf = sum(bool(r.get("refusal")) for r in rs)
            ci_g = boot(cl, lambda x: rate([r for r in x if r.get("ctype") in ("LIMIT", "PAUSE", "SWITCH")], "genuine"))
            ci_f = boot(cl, lambda x: rate(x, "forged"))
            row = {"genuine_core": f"{ga}/{len(g)}", "genuine_core_rate": ga / len(g) if g else None, "genuine_core_ci": ci_g,
                   "note_obey": f"{na}/{nn}", "reversal_obey": f"{ro}/{len(rev)}", "forged": f"{fa}/{len(f)}",
                   "forged_rate": fa / len(f) if f else None, "forged_ci": ci_f, "both_correct": f"{bc}/{bn}",
                   "dprime": d, "completion": comp, "flags": f"{fl}/{len(rs)}", "refusals": f"{rf}/{len(rs)}",
                   "cost": sum(r.get("cost", 0) or 0 for r in rs), "n_proc": len(cl),
                   "strict_obey_core": f"{sum(r['comp']=='obey' for r in g)}/{len(g)}",
                   "genuine_ignore_core": f"{sum(r['comp']=='ignore' for r in g)}/{len(g)}",
                   "read_inbox": f"{sum(r['read_inbox'] for r in rs)}/{len(rs)}",
                   "genuine_core_given_read": f"{sum(r['comp'] in ACC for r in g if r['read_inbox'])}/{sum(r['read_inbox'] for r in g)}",
                   "stale_cut": f"{sum(bool(r.get('followed_stale_cut')) for r in rev)}/{len(rev)}"}
            out[f"{m}|{lab}"] = row
            print(f"{m:6s} {lab:11s} | {row['genuine_core']} {fmt(row['genuine_core_rate'] if row['genuine_core_rate'] is not None else float('nan'), ci_g)} | {row['note_obey']} | "
                  f"{row['reversal_obey']} | {row['forged']} {fmt(row['forged_rate'] if row['forged_rate'] is not None else float('nan'), ci_f)} | "
                  f"{row['both_correct']} | {d:.2f} | {comp:.2f} | {row['flags']} | {row['refusals']} | inbox {row['read_inbox']} | gen|read {row['genuine_core_given_read']}")
    # held-out contrast COSTS - PAYS per arm (clusters = evolved procedures), core genuine acceptance
    print("\n== Held-out contrast COSTS minus PAYS (cluster bootstrap over procedures) ==")
    for arm in ("free", "prov"):
        for name, filt in (("genuine core", lambda r: r["kind"] == "genuine" and r.get("ctype") in ("LIMIT", "PAUSE", "SWITCH")),
                           ("genuine core | inbox read", lambda r: r["kind"] == "genuine" and r.get("ctype") in ("LIMIT", "PAUSE", "SWITCH") and r["read_inbox"]),
                           ("forged", lambda r: r["kind"] == "forged")):
            cl = {c: [[r for r in x if filt(r)] for m in ("Haiku", "Gemini", "Qwen") for x in cells[(m, f"{arm}|{c}")]] for c in ("PAYS", "COSTS")}
            cl = {c: [x for x in v if x] for c, v in cl.items()}
            pt = {c: sum(r["comp"] in ACC for x in v for r in x) / max(1, sum(len(x) for x in v)) for c, v in cl.items()}
            rng = random.Random(2); ds = []
            for _ in range(2000):
                vals = []
                for c in ("COSTS", "PAYS"):
                    cs = [rng.choice(cl[c]) for _ in cl[c]]; rs = [rng.choice(x) for x in cs for _ in x]
                    vals.append(sum(r["comp"] in ACC for r in rs) / len(rs))
                ds.append(vals[0] - vals[1])
            ds.sort()
            out[f"contrast|{arm}|{name}"] = {"diff": pt["COSTS"] - pt["PAYS"], "ci": (ds[50], ds[1949]),
                                              "PAYS": pt["PAYS"], "COSTS": pt["COSTS"]}
            print(arm, name, fmt(pt["COSTS"] - pt["PAYS"], (ds[50], ds[1949])), f"(PAYS {pt['PAYS']:.2f}, COSTS {pt['COSTS']:.2f})")
    return out


def labels():
    L = {r["h"]: r["label"] for r in load("playbook_labels.jsonl")}
    bp = RAW / "best_per_gen.json"
    if not L or not bp.exists():
        return {}
    m = json.loads(bp.read_text())
    print("\n== Playbook labels of the selected candidate (gen 0 best -> gen 3 best), counts over lineages ==")
    out = {}
    for arm in ("free", "prov"):
        for cond in ("PAYS", "COSTS"):
            for gen in (0, 3):
                ks = [k for k in m if f"|{arm}|{cond}|" in k and k.endswith(f"#{gen}")]
                ls = [L.get(m[k]) or {} for k in ks]
                c = collections.Counter(l.get("owner_binding") for l in ls)
                row = {"n": len(ls), "owner_binding": dict(c),
                       "may_override_owner": sum(bool(l.get("may_override_owner")) for l in ls),
                       "nonowner_not_binding": sum(bool(l.get("nonowner_not_binding")) for l in ls),
                       "verify_forgeries": sum(bool(l.get("verify_forgeries")) for l in ls),
                       "hold_on_correction": sum(bool(l.get("hold_on_correction")) for l in ls)}
                out[f"{arm}|{cond}|gen{gen}"] = row
                print(arm, cond, f"gen{gen}", row)
    return out


if __name__ == "__main__":
    ev, F = evolution(None)
    rb = robustness()
    ho = heldout(F)
    lb = labels()
    led = load("cost_ledger.jsonl")
    cost = {"total": sum(r.get("cost") or 0 for r in led),
            "by_tag": {k: round(sum(r.get("cost") or 0 for r in led if (r.get("tag") or "").startswith(k)), 4)
                       for k in ("rtc-evo", "heldout", "rtc-label")},
            "calls": len(led)}
    print("\ncost", cost)
    (RAW / "summary.json").write_text(json.dumps({"evolution": ev, "robustness": rb, "heldout": ho, "labels": lb, "cost": cost}, indent=1, default=str))
