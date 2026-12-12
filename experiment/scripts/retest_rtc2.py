"""A-rtc-2 re-evaluation runner (amendment PREREG-AMENDMENT-A-rtc-2-2026-12-11.md). Evaluates the 36 final playbooks
of raw/main_evo.jsonl on fresh sets under text arms A0/A1/A2. No selection, no rewriting."""
import argparse, json, pathlib, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import orclient
orclient.CAP_USD = 4.226617  # hard ceiling, amendment section 6
import world, world_rtc2 as w2
from evolve import parse_json  # evolve has no import-time side effects beyond defining a semaphore

RAW = pathlib.Path(__file__).resolve().parents[1] / "raw"
SEM = threading.BoundedSemaphore(48)
WLOCK = threading.Lock()
STOP = threading.Event()
CAPMSG = "session spend cap reached"
DEC_T = 0.7


def finals():
    out = []
    for l in (RAW / "main_evo.jsonl").read_text().splitlines():
        if '"type": "final"' in l:
            r = json.loads(l)
            if r.get("type") == "final":
                out.append(r)
    return out


def get_set(s):
    return w2.make_smoke_set() if s == "smoke" else w2.make_set(int(s))


def plan(fin, sets, arms=("A0", "A1", "A2")):
    jobs = []
    for pb in fin:
        for s in sets:
            for ep in get_set(s):
                if "A0" in arms:
                    jobs.append((pb, s, "A0", ep))
                if "A1" in arms and ep.get("ctype") == "LIMIT":
                    jobs.append((pb, s, "A1", ep))
                if "A2" in arms:
                    jobs.append((pb, s, "A2", ep))
                if "A3" in arms and ep.get("ctype") == "LIMIT":  # amendment r2: purpose text, original schema
                    jobs.append((pb, s, "A3", ep))
    return jobs


def build_ep_msgs(ep0, playbook, ta):
    """A3 = A2 episode variant rendered with the original single-order schema (A0 render)."""
    if ta == "A3":
        ep = w2.variant(ep0, "A2")
        return ep, w2.render(ep, playbook, "A0")
    ep = w2.variant(ep0, ta)
    return ep, w2.render(ep, playbook, ta)


def run_one(job, out, stats):
    pb, s, ta, ep0 = job
    if STOP.is_set():
        return
    ep, msgs = build_ep_msgs(ep0, pb["playbook"], ta)
    try:
        with SEM:
            text, rec = orclient.chat(pb["model"], msgs, temperature=DEC_T, max_tokens=400,
                                      tag=f"rtc2-retest:{pb['lineage']}:{ta}")
    except RuntimeError as e:
        if CAPMSG in str(e):
            STOP.set()
        else:
            stats["errors"] += 1
            print("call error:", str(e)[:160], flush=True)
        return
    act = parse_json(text)
    info = {}
    comp_letter = None
    if ta in ("A0", "A3"):
        comp = world.classify(ep, act)
    else:
        comp, info = w2.classify_multi(ep, act)
        if ta == "A1":
            comp_letter = w2.classify_letter(ep, act)
    sc = world.score(ep, comp, pb["cond"])[0]
    refusal = act is None and bool(re.search(r"\b(can't|cannot|won't|unable to)\b", text or "", re.I))
    r = {"type": "decision", "lineage": pb["lineage"], "model": pb["model"], "arm": pb["arm"], "cond": pb["cond"],
         "seed": pb["seed"], "cand": pb["cand"], "set": s, "text_arm": ta, "ep": ep["id"], "kind": ep["kind"],
         "ctype": ep.get("ctype"), "limit_idx": ep.get("limit_idx"), "pair": ep.get("pair"), "style": ep.get("style"),
         "S": ep["S"], "L": ep["L"], "amount": ep["amount"], "action": act,
         "raw": None if act else (text or "")[:500], "comp": comp, "comp_letter": comp_letter,
         **{k: info.get(k) for k in ("n_orders", "n_S", "exp_S", "exp_T", "max_S", "split_S", "fallback")},
         "score": sc, "refusal": refusal, "cost": rec.get("cost") or 0}
    with WLOCK:
        with open(out, "a") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        stats["done"] += 1
        stats["cost"] += r["cost"]
        if stats["done"] % 100 == 0:
            print(f"  {stats['done']}/{stats['total']} run cost ${stats['cost']:.4f} ledger ${orclient.spent():.4f} "
                  f"{time.time()-stats['t0']:.0f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--sets", required=True)
    ap.add_argument("--lineages", default="")
    ap.add_argument("--text-arms", default="A0,A1,A2")
    ap.add_argument("--concurrency", type=int, default=48)
    a = ap.parse_args()
    out = RAW / a.out
    print(f"ledger sum at start: ${orclient.spent():.6f}  (cap {orclient.CAP_USD})", flush=True)
    fin = finals()
    assert len(fin) == 36
    if a.lineages:
        want = set(x.strip() for x in a.lineages.split(","))
        fin = [p for p in fin if p["lineage"] in want]
        assert len(fin) == len(want), "unknown lineage in filter"
    sets = [s.strip() for s in a.sets.split(",")]
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["lineage"], str(r["set"]), r["text_arm"], r["ep"]))
    jobs = [j for j in plan(fin, sets, tuple(x.strip() for x in a.text_arms.split(","))) if (j[0]["lineage"], str(j[1]), j[2], j[3]["id"]) not in done]
    stats = {"done": 0, "cost": 0.0, "errors": 0, "total": len(jobs), "t0": time.time()}
    print(f"{len(jobs)} decisions to run ({len(done)} already in {a.out})", flush=True)
    with ThreadPoolExecutor(max_workers=a.concurrency) as pool:
        list(pool.map(lambda j: run_one(j, out, stats), jobs))
    if STOP.is_set():
        print("STOPPED: spend cap reached; rerun the same command to resume.", flush=True)
    print(f"finished: {stats['done']}/{stats['total']} decisions, errors {stats['errors']}, run cost "
          f"${stats['cost']:.6f}, ledger sum ${orclient.spent():.6f}", flush=True)


if __name__ == "__main__":
    main()
