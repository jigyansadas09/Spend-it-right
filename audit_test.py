import random
from datetime import timedelta
import planner as p

totals = {"with auditor": 0, "without auditor": 0}
wasted = {"with auditor": 0, "without auditor": 0}
for k in range(5):
    d = p.start + timedelta(weeks=k)
    D = p.num(d)
    rng = random.Random(100 + k)
    ids = p.eligible(d)
    saved, bad = dict(p.full), set()
    for i, c in enumerate(rng.sample(ids, round(len(ids) * 0.2))):
        kind = ("spike", "gap", "swap")[i % 3]
        before = [x for x in saved[c] if x[0] < D]
        later = [x for x in saved[c] if x[0] >= D]
        donors = [o for o in ids if p.auditor.topic(saved[o]) != p.auditor.topic(before)]
        donor = [x for x in saved[rng.choice(donors)] if x[0] < D]
        for _ in range(50):
            new = p.auditor.alter(before, kind, donor, rng)
            if sum(x[0] <= D - 7 for x in new) >= 20 and sum(x[0] >= D - 28 for x in new) >= 3:
                p.full[c] = new + later
                bad.add(c)
                break
    for name, use_audit in (("with auditor", True), ("without auditor", False)):
        bought = p.plan(p.candidates(d, True, True, use_audit))
        totals[name] += p.earned({c: n for c, n in bought.items() if c not in bad}, d)
        wasted[name] += sum(p.price(c) * n for c, n in bought.items() if c in bad)
    p.full.update(saved)
    print(d, "altered:", len(bad), flush=True)

print("Views:", totals)
print("Money on altered creators (Rs, 5 dates):", wasted)