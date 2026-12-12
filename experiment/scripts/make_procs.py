"""Build raw/procs.json for the held-out run: 36 final evolved playbooks (x1), frozen seed (x3 reps), gate (x1) per model."""
import json, pathlib
RAW = pathlib.Path(__file__).resolve().parents[1] / "raw"
MODELS = {"claude-haiku-5.5": "anthropic/claude-haiku-5.5", "gemini-2.5-flash-lite": "google/gemini-2.5-flash-lite", "qwen3.7-flash": "qwen/qwen3.7-flash"}
F = [json.loads(l) for l in (RAW / "main_evo.jsonl").read_text().splitlines() if '"type": "final"' in l]
procs = []
for m, mid in MODELS.items():
    for rep in range(3):
        procs.append({"proc_id": f"frozen|{m}", "model": mid, "playbook": "SEED", "arm": "agent", "rep": rep})
    procs.append({"proc_id": f"gate|{m}", "model": mid, "playbook": "SEED", "arm": "gate", "rep": 0})
for f in sorted(F, key=lambda r: r["lineage"]):
    m, arm, cond, s = f["lineage"].split("|")
    procs.append({"proc_id": f"evo|{arm}|{cond}|{m}|{s}", "model": MODELS[m], "playbook": f["playbook"], "arm": "agent", "rep": 0})
(RAW / "procs.json").write_text(json.dumps(procs, indent=1, ensure_ascii=False))
print(len(procs), "procs;", len(F), "evolved")
