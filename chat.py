import json,os, re
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from find_channels import api_get  # importing this also applies the IPv4 fix

KEY = os.environ.get("GROQ_API_KEY") or next(l.split("=", 1)[1].strip().strip("\"'") for l in open(".env", encoding="utf-8") if l.startswith("GROQ_API_KEY="))
MODEL, IN_PRICE, OUT_PRICE = "openai/gpt-oss-120b", 0.15, 0.60  # USD per million tokens
cands = json.load(open("candidates.json", encoding="utf-8"))
dropped = {d["name"]: d["reason"] for d in json.load(open("disagreements.json", encoding="utf-8")) if d["decision"] == "drop"}
cost = 0

def llm(system, user, as_json=False):
    global cost
    body = {"model": MODEL, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if as_json:
        body["response_format"] = {"type": "json_object"}
    req = Request("https://api.groq.com/openai/v1/chat/completions", json.dumps(body).encode(),
                  {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "User-Agent": "spend-it-right"})
    try:
        data = json.load(urlopen(req, timeout=60))
    except HTTPError as e:
        raise RuntimeError(e.read().decode())
    u = data["usage"]
    cost += (u["prompt_tokens"] * IN_PRICE + u["completion_tokens"] * OUT_PRICE) / 1e6
    return data["choices"][0]["message"]["content"]

def plan(budget, excluded):
    pool = [c for c in cands if c["name"] not in excluded]
    options = sorted(((c["value"] * f / c["price"], c["id"], k) for c in pool for k, f in enumerate((1, .9, .8))), reverse=True)
    by_id = {c["id"]: c for c in pool}
    bought, spent = {}, 0
    for _, i, k in options:
        c = by_id[i]
        mega = sum(by_id[x]["price"] == 300000 for x in bought)
        if (bought.get(i, 0) == k and spent + c["price"] <= budget and (k + 1) * c["price"] <= .35 * budget
                and not (k == 0 and c["price"] == 300000 and mega >= 2)):
            bought[i] = k + 1
            spent += c["price"]
    keys = ("name", "price", "low", "expected", "high", "trend_share", "audit_risk")
    chosen = [{**{k: by_id[i][k] for k in keys}, "posts": n, "amount": n * by_id[i]["price"]} for i, n in bought.items()]
    rest = sorted((c for c in pool if c["id"] not in bought), key=lambda c: -c["value"])[:5]
    rejected = [{**{k: c[k] for k in keys},
                 "why": "one post costs more than 35% of this budget" if c["price"] > .35 * budget
                 else "lower risk-adjusted views per rupee than the creators chosen"} for c in rest]
    return {"budget": budget, "spent": spent, "chosen": chosen, "strongest_rejected": rejected}

def respond(msg, budget=1000000, excluded=()):
    excluded = set(excluded) | set(dropped)
    squash = lambda s: s.lower().replace(" ", "")
    shown = ", ".join(c["name"] for c in plan(budget, excluded)["chosen"])
    change = json.loads(llm('You are a parser and never answer questions. Output only JSON {"budget": integer or null, "exclude": [creator names to drop]}. '
                            'If the message is only a question, output {"budget": null, "exclude": []}.',
                            f'Parse this message into JSON: "{msg}"\nCreators: {shown}', True))
    if any(ch.isdigit() for ch in msg):
        budget = change.get("budget") or budget
    excluded |= {n for n in change.get("exclude") or [] if squash(n) in squash(msg)}
    current = plan(budget, excluded)
    names = [c["name"] for c in current["chosen"]]
    current["asked_about"] = [
        {"name": c["name"], "why": "it is in the plan" if c["name"] in names
                else dropped[c["name"]] if c["name"] in dropped
                else "it was dropped or does not fit your brief" if c["name"] in excluded
                else "one post costs more than 35% of this budget" if c["price"] > .35 * budget
                else "lower risk-adjusted views per rupee than the creators chosen"}
        for c in cands if squash(c["name"]) in squash(msg)]
    if budget == 1000000 and excluded == set(dropped) and len(cands) == len(json.load(open("candidates.json", encoding="utf-8"))):
        current["what_would_change"] = json.load(open("flips.json", encoding="utf-8"))
    facts = json.dumps({"note": "Any requested change is already applied. If asked_about is not empty, answer about those creators first.", **current}, ensure_ascii=False)
    reply = llm("You talk to a non-technical brand manager. Reply in at most 5 short plain sentences, no tables or lists. "
                "If asked what would change the plan, answer from what_would_change. "
                "Use only FACTS, copy numbers exactly, never calculate or invent any.", f"FACTS: {facts}\nQUESTION: {msg}")
    known = set(re.findall(r"\d+(?:\.\d+)?", facts + msg.replace(",", "")))
    if any(n not in known and float(n) > 10 for n in re.findall(r"\d+(?:\.\d+)?", reply.replace(",", ""))):
        reply = "I could not verify the numbers in my answer, so please check the plan table."
    return {"reply": reply, "budget": budget, "excluded": sorted(excluded), "plan": current, "cost_usd": round(cost, 5)}

if __name__ == "__main__":
    brief = ("Budget gaming headset. Goal: launch awareness. Audience: students; gaming, technology reviews. "
             "Avoid: violent or adult content. Budget Rs 1000000.")
    print(llm("Turn the brief into JSON with keys goals, topics, limits, avoid.", brief, True))
    budget, excluded = 1000000, []
    while (msg := input("\nManager> ").strip()) not in ("", "exit"):
        out = respond(msg, budget, excluded)
        budget, excluded = out["budget"], out["excluded"]
        print(out["reply"])
        for c in out["plan"]["chosen"]:
            print(c["name"], c["posts"], c["amount"], c["expected"])