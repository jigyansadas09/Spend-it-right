import csv, json, math, random,os
from datetime import date, datetime, timedelta, timezone
from statistics import median, pstdev
import numpy as np
import lightgbm as lgb
import trend, auditor

splits = json.load(open("splits.json"))
start = date.fromisoformat(splits["tune_start"])
full = dict(auditor.hist)
unseen = set(splits["unseen_creators"])
with open("data/channels_filtered.csv", encoding="utf-8", newline="") as f:
    info = {r["channel_id"]: r for r in csv.DictReader(f)}
subs = {c: int(r["subscriber_count"]) for c, r in info.items()}

def num(d):
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() / 86400

def price(c):
    s = subs[c]
    return 5000 if s < 10000 else 12000 if s < 50000 else 40000 if s < 250000 else 120000 if s < 1000000 else 300000

def features(h, D, ahead):
    vis = [p for p in h if p[0] <= D - 7]
    if len(vis) < 10:
        return None
    usual = median(p[1] for p in vis[-10:])
    lu = math.log(usual + 1)
    logs = [math.log(p[1] + 1) for p in vis[-30:]]
    before = [p[0] for p in h if p[0] < D]
    return usual, [lu, min(len(vis), 200), pstdev(logs), median(logs[-3:]) - lu, median(logs) - lu,
                   D - before[-1], sum(t >= D - 28 for t in before), ahead]

# plan-date model (no captions), trained only on posts before tuning
rng, X, y, cut = random.Random(42), [], [], num(start)
for c, h in full.items():
    if c in unseen:
        continue
    for p in h:
        if p[0] < cut:
            gap = rng.randint(0, 27)
            f = features(h, p[0] - gap, gap)
            if f:
                X.append(f[1])
                y.append(math.log((p[1] + 1) / (f[0] + 1)))
mean_model = lgb.train({"objective": "tweedie", "tweedie_variance_power": 1.3, "learning_rate": 0.03,
                        "num_leaves": 15, "min_data_in_leaf": 300, "seed": 42, "verbosity": -1},
                       lgb.Dataset(np.array(X), np.minimum(np.exp(np.array(y)), 20)), num_boost_round=400)
intel = {q: lgb.train({"objective": "quantile", "alpha": q, "learning_rate": 0.03, "num_leaves": 31,
                       "min_data_in_leaf": 100, "seed": 42, "verbosity": -1},
                      lgb.Dataset(np.array(X), np.array(y)), num_boost_round=500) for q in (0.1, 0.5, 0.9)}

# retrain the auditor on posts before tuning only
auditor.hist = {c: [p for p in h if p[0] < cut] for c, h in full.items()}
pool = sorted(c for c, h in auditor.hist.items() if len(h) >= 20 and c not in unseen)
auditor.cache = {c: auditor.feats(auditor.hist[c]) for c in pool}
AX, ay = [], []
for seed in range(300):
    chosen, kinds, fx, _ = auditor.draw(pool, seed)
    AX += fx
    ay += [int(c in kinds) for c in chosen]
audit = lgb.train({"objective": "binary", "learning_rate": 0.02, "num_leaves": 15,
                   "min_data_in_leaf": 100, "seed": 42, "verbosity": -1},
                  lgb.Dataset(np.array(AX), np.array(ay)), num_boost_round=400)
start = date.fromisoformat(splits[os.environ.get("SPLIT", "tune") + "_start"])
def eligible(d):
    D, out = num(d), []
    for c, h in full.items():
        vis = [p for p in h if p[0] <= D - 7]
        recent = [p for p in h if D - 28 <= p[0] < D]
        adult = sum(bool(p[2] & {"adult", "nsfw", "sexy", "gore"}) for p in vis[-30:])
        if len(vis) >= 20 and len(recent) >= 3 and adult <= 3:
            out.append(c)
    return out

def hot_topics(d):
    TX, ty, w = [], [], date(2026, 2, 1)
    while w + trend.week(4) <= d:
        for t in trend.eligible(w):
            TX.append(trend.feats(t, w))
            ty.append(math.log(trend.growth(t, w)))
        w += trend.week(1)
    m = lgb.train({"objective": "huber", "learning_rate": 0.02, "num_leaves": 15,
                   "min_data_in_leaf": 100, "seed": 42, "verbosity": -1},
                  lgb.Dataset(np.array(TX), np.array(ty)), num_boost_round=300)
    names = trend.eligible(d)
    pred = m.predict(np.array([trend.feats(t, d) for t in names]))
    return [names[i] for i in np.argsort(-pred)[:10]]

def candidates(d, use_intel=True, use_trend=True, use_audit=True):
    D = num(d)
    hot = set(hot_topics(d)) if use_trend else set()
    out = []
    for c in eligible(d):
        h = full[c]
        usual, x = features(h, D, 14)
        lo, mid, hi = sorted(float(intel[q].predict(np.array([x]))[0]) for q in intel) if use_intel else (0, 0, 0)
        lo, hi = (lo - 0.155, hi + 0.155) if use_intel else (-1.317, 1.397)
        low, exp, high = (max(0, (usual + 1) * math.exp(v) - 1) for v in (lo, mid, hi))
        recent = [p for p in h if D - 28 <= p[0] < D]
        share = sum(bool(p[2] & hot) for p in recent) / len(recent)
        risk = float(audit.predict(np.array([auditor.feats([p for p in h if p[0] <= D - 7])]))[0]) if use_audit else 0
        mean = usual * float(mean_model.predict(np.array([x]))[0]) if use_intel else exp
        value = (0.75 * mean + 0.25 * low) * (1 + 0.2 * share) * (1 - risk)
        out.append({"id": c, "name": info[c]["title"], "price": price(c), "low": round(low), "expected": round(exp),
                    "high": round(high), "trend_share": round(share, 2), "audit_risk": round(risk, 2), "value": value})
    return out

def allowed(c, bought, spent, budget):
    n = bought.get(c, 0)
    mega = sum(subs[k] >= 1000000 for k in bought)
    return (n < 3 and spent + price(c) <= budget and (n + 1) * price(c) <= 0.35 * budget
            and not (n == 0 and subs[c] >= 1000000 and mega >= 2))

def plan(cands, budget=1000000):
    options = sorted(((x["value"] * f / x["price"], x["id"], k) for x in cands
                      for k, f in enumerate((1, 0.9, 0.8))), reverse=True)
    bought, spent = {}, 0
    for _, c, k in options:
        if bought.get(c, 0) == k and allowed(c, bought, spent, budget):
            bought[c] = k + 1
            spent += price(c)
    return bought

def most_followed(d, budget=1000000):
    order = sorted(eligible(d), key=lambda c: -subs[c])
    bought, spent = {}, 0
    for _ in range(3):
        for c in order:
            if bought.get(c, 0) == _ and allowed(c, bought, spent, budget):
                bought[c] = _ + 1
                spent += price(c)
    return bought

def earned(bought, d):
    D = num(d)
    return sum(sum([p[1] for p in full[c] if D <= p[0] < D + 28][:n]) for c, n in bought.items())

totals = {"ours": 0, "most followed": 0, "planner only": 0}
for k in range(5):
    d = start + timedelta(weeks=k)
    cands = candidates(d)
    plans = {"ours": plan(cands), "most followed": most_followed(d),
             "planner only": plan(candidates(d, False, False, False))}
    for name, p in plans.items():
        totals[name] += earned(p, d)
    print(d, {name: earned(p, d) for name, p in plans.items()})

chosen = [dict(x, posts=plans["ours"][x["id"]]) for x in cands if x["id"] in plans["ours"]]
json.dump(chosen, open("plan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("Creators in last plan:", len(chosen))
print("TOTAL:", totals)
for name, flags in {"no intel": (False, True, True), "no trend": (True, False, True),
                    "no audit": (True, True, False)}.items():
    total = 0
    for k in range(5):
        d = start + timedelta(weeks=k)
        total += earned(plan(candidates(d, *flags)), d)
    print(name, total)
    json.dump(cands, open("candidates.json", "w", encoding="utf-8"), ensure_ascii=False)