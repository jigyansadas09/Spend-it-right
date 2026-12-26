import csv, json, random, re
from collections import defaultdict
from datetime import datetime
from statistics import median
import math
import numpy as np
import lightgbm as lgb

splits = json.load(open("splits.json"))
hist = defaultdict(list)
with open("data/videos_filtered.csv", encoding="utf-8", newline="") as f:
    for r in csv.DictReader(f):
        day = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")).timestamp() / 86400
        words = set(re.findall(r"[a-z0-9\u0900-\u097F]{3,}", r["title"].lower()))
        hist[r["channel_id"]].append((day, int(r["view_count"]), words, r["category_id"]))
for h in hist.values():
    h.sort(key=lambda p: p[0])

def topic(h):
    return max("20 28".split(), key=lambda c: sum(p[3] == c for p in h))

def jump(h):
    best = 0
    for i in range(10, len(h) - 1):
        usual = median(p[1] for p in h[i - 10:i]) + 1
        best = max(best, min(h[i][1], h[i + 1][1]) / usual)
    return best

def feats(h):
    days = [p[0] for p in h]
    logs = [math.log(p[1] + 1) for p in h]
    med = median(logs)
    spread = median(abs(v - med) for v in logs) + 0.1
    windows, local, j = [], [(0, 0)], 0
    for i in range(len(h)):
        while j < len(h) and days[j] < days[i] + 14:
            j += 1
        if j - i >= 2:
            windows.append(median(logs[i:j]) - med)
            around = logs[max(0, i - 20):i] + logs[j:j + 20]
            if around:
                base = median(around)
                local.append((median(logs[i:j]) - base, float(np.percentile(logs[i:j], 20)) - base))
    spike = max(windows, default=0)
    extra = [max(a for a, _ in local), max(b for _, b in local)]
    extra += [v / spread for v in extra]
    gaps = sorted(b - a for a, b in zip(days, days[1:]))
    span = days[-1] - days[0] + 1
    old, new = h[:-5], h[-5:]
    vocab = set().union(*(p[2] for p in old))
    overlap = lambda ps: sum(len(p[2] & vocab) / max(len(p[2]), 1) for p in ps) / len(ps)
    usual_overlap = median(len(p[2] & set().union(*(q[2] for q in old if q is not p))) / max(len(p[2]), 1) for p in old[-30:])
    main = topic(old)
    return extra + [spike, spike / spread, math.log(jump(h) + 1),
            gaps[-1] / span, gaps[-1] / (median(gaps) + 0.1), gaps[-2] / span,
            overlap(new), overlap(new) - usual_overlap,
            sum(p[3] != main for p in new) / 5, sum(p[3] != main for p in old) / len(old),
            abs(median(logs[-5:]) - median(logs[:-5])), len(h)]
def alter(h, kind, donor, rng):
    if kind == "spike":
        starts = [i for i in range(len(h) - 1) if h[i + 1][0] - h[i][0] < 14]
        t = h[rng.choice(starts)][0] if starts else h[-2][0]
        return [(d, v * 5 if t <= d < t + 14 else v, w, c) for d, v, w, c in h]
    if kind == "gap":
        size = (h[-1][0] - h[0][0]) / 3
        t = rng.uniform(h[0][0], h[-1][0] - size)
        return [p for p in h if not t <= p[0] < t + size]
    return h[:-5] + [(p[0], *q[1:]) for p, q in zip(h[-5:], donor[-5:])]

ids = sorted(c for c in hist if c not in splits["unseen_creators"])
random.Random(42).shuffle(ids)
build, test = ids[:len(ids) // 2], ids[len(ids) // 2:]
cache = {c: feats(hist[c]) for c in ids}

def draw(pool, seed):
    rng = random.Random(seed)
    chosen = rng.sample(pool, 50)
    kinds = dict(zip(rng.sample(chosen, 10), ["spike"] * 3 + ["gap"] * 3 + ["swap"] * 4))
    X, hs = [], []
    for c in chosen:
        h = hist[c]
        if c in kinds:
            donor = rng.choice([d for d in pool if topic(hist[d]) != topic(h)])
            h = alter(h, kinds[c], hist[donor], rng)
            X.append(feats(h))
        else:
            X.append(cache[c])
        hs.append(h)
    return chosen, kinds, X, hs

X, y = [], []
for seed in range(300):
    chosen, kinds, fx, _ = draw(build, seed)
    X += fx
    y += [int(c in kinds) for c in chosen]
model = lgb.train({"objective": "binary", "learning_rate": 0.02, "num_leaves": 15,
                   "min_data_in_leaf": 100, "seed": 42, "verbosity": -1},
                  lgb.Dataset(np.array(X), np.array(y)), num_boost_round=400)
model.save_model("auditor.txt")

ours, base = defaultdict(int), defaultdict(int)
for seed in range(2000,2020):
    chosen, kinds, fx, hs = draw(test, seed)
    for scores, hits in ((model.predict(np.array(fx)), ours), ([jump(h) for h in hs], base)):
        for i in np.argsort(-np.array(scores))[:10]:
            if chosen[i] in kinds:
                hits[kinds[chosen[i]]] += 1

for name, hits in (("Auditor", ours), ("Jump rule", base)):
    print(name, "total:", sum(hits.values()) / 20, {k: v / 20 for k, v in hits.items()})