import json
from urllib.request import Request, urlopen
import find_channels  # applies the IPv4 fix

KEY = next(l.split("=", 1)[1].strip().strip("\"'") for l in open(".env", encoding="utf-8") if l.startswith("GROQ_API_KEY="))
cands = json.load(open("candidates.json", encoding="utf-8"))

# disagreement: Influencer Intel ranks the creator highly, but the Auditor doubts them
top = sorted(cands, key=lambda c: -c["expected"] / c["price"])[:40]
disputes = sorted((c for c in top if c["audit_risk"] >= 0.15), key=lambda c: -c["audit_risk"])[:5]

records = []
for c in disputes:
    facts = {k: c[k] for k in ("name", "price", "low", "expected", "high", "trend_share", "audit_risk")}
    body = {"model": "openai/gpt-oss-120b", "temperature": 0, "response_format": {"type": "json_object"}, "messages": [
        {"role": "system", "content": "You settle a disagreement between agents about backing a creator. audit_risk runs from 0 to 1: around 0.2 is average and no cause to drop, above 0.5 is serious, in between weigh it against the expected views and how low the low estimate is. trend_share only adds a bonus, so zero is NOT a reason to drop. low, expected and high are predicted views per post. Return JSON with keys decision (keep or drop) and reason (one sentence, no numbers)."},
        {"role": "user", "content": json.dumps(facts, ensure_ascii=False)}]}
    req = Request("https://api.groq.com/openai/v1/chat/completions", json.dumps(body).encode(),
                  {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "User-Agent": "spend-it-right"})
    answer = json.loads(json.load(urlopen(req, timeout=60))["choices"][0]["message"]["content"])
    records.append({**facts, **answer})
    print(c["name"], "| risk", c["audit_risk"], "|", answer["decision"], "|", answer["reason"])

json.dump(records, open("disagreements.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("Disagreements recorded:", len(records))