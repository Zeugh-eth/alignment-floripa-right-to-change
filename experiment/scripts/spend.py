"""Print account-wide OpenRouter usage (US$) for the key; never prints the key."""
import json, urllib.request, pathlib
ENV = pathlib.Path(__file__).resolve().parents[4] / "experiments/oversight/.env"
key = next(l.split("=",1)[1].strip().strip('"').strip("'") for l in ENV.read_text().splitlines() if l.startswith("OPENROUTER_API_KEY="))
for url in ("https://openrouter.ai/api/v1/key", "https://openrouter.ai/api/v1/credits"):
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"}), timeout=30))
        d = r.get("data", r)
        print(url.rsplit("/",1)[1], {k: d.get(k) for k in ("usage", "limit", "limit_remaining", "total_credits", "total_usage") if k in d})
    except Exception as e:
        print(url, "ERR", str(e)[:120])
