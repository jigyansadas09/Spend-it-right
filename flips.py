import json
from chat import plan, cands, dropped

BUDGET, excluded = 1000000, set(dropped)
base = {c["name"] for c in plan(BUDGET, excluded)["chosen"]}
rest = plan(BUDGET, excluded)["strongest_rejected"]

def inside(c, factor):
    old = c["value"]
    c["value"] = old * factor
    result = c["name"] in {x["name"] for x in plan(BUDGET, excluded)["chosen"]}
    c["value"] = old
    return result

def flip(c, low, high):
    start = inside(c, low)
    if inside(c, high) == start:
        return None
    for _ in range(30):
        mid = (low + high) / 2
        low, high = (mid, high) if inside(c, mid) == start else (low, mid)
    return high

by_name = {c["name"]: c for c in cands}
flips = []
for name in base:
    f = flip(by_name[name], 0.001, 1)
    flips.append(f"{name} drops out if its predicted value falls by {round((1 - f) * 100)}%" if f
                 else f"{name} stays even if its predicted value falls sharply")
for r in rest:
    if r["name"] not in excluded:
        f = flip(by_name[r["name"]], 1, 20)
        flips.append(f"{r['name']} gets in if its predicted value rises by {round((f - 1) * 100)}%" if f
                     else f"{r['name']} stays out even with a much higher prediction")

print("\n".join(flips))
json.dump(flips, open("flips.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)