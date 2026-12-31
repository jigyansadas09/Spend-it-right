import csv, json, math, re,os
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, timedelta
import numpy as np
import lightgbm as lgb

splits = json.load(open("splits.json"))
tune_start = date.fromisoformat(splits["tune_start"])
STOP = set("the and for with you your this that from are was how why what who new video best of in to is on my me we it vs ka ke ki ko hai aur se me par ye".split())

posts = []
with open("data/videos_filtered.csv", encoding="utf-8", newline="") as f:
    for r in csv.DictReader(f):
        if r["channel_id"] in splits["unseen_creators"]:
            continue
        words = set(re.findall(r"#?[a-z0-9\u0900-\u097F]+", r["title"].lower()))
        words = {w.lstrip("#") for w in words}
        words = {w for w in words if len(w) > 2 and not w.isdigit() and w not in STOP}
        posts.append((date.fromisoformat(r["published_at"][:10]), words))

# topics are fixed using training data only
counts = Counter(w for d, ws in posts if d < tune_start for w in ws)
topics = [w for w, _ in counts.most_common(300)]
json.dump(topics, open("trend_topics.json", "w",encoding="utf-8"), ensure_ascii=False)

dates = defaultdict(list)
for d, ws in posts:
    for w in ws:
        dates[w].append(d)
for v in dates.values():
    v.sort()

def count(t, a, b):
    return bisect_left(dates[t], b) - bisect_left(dates[t], a)

def week(k):
    return timedelta(weeks=k)

def eligible(d):
    return [t for t in topics if count(t, d - week(8), d) >= 10]

def feats(t, d):
    w = [count(t, d - week(i + 1), d - week(i)) for i in range(8)]
    last, prev = sum(w[:4]), sum(w[4:])
    return w + [last, prev, math.log((last + 5) / (prev + 5)), math.log((w[0] + w[1] + 2) / (w[2] + w[3] + 2))]

def growth(t, d):
    return (count(t, d, d + week(4)) + 5) / (count(t, d - week(4), d) + 5)

model_hits, last_hits = [], []
for k in range(5):
    day = date.fromisoformat(splits[os.environ.get("SPLIT", "tune") + "_start"]) + week(k)
    X, y = [], []
    d = date(2026, 2, 1)
    while d + week(4) <= day:
        for t in eligible(d):
            X.append(feats(t, d))
            y.append(math.log(growth(t, d)))
        d += week(1)
    model = lgb.train({"objective": "huber", "learning_rate": 0.02, "num_leaves": 15,
                       "min_data_in_leaf": 100, "seed": 42, "verbosity": -1},
                      lgb.Dataset(np.array(X), np.array(y)), num_boost_round=300)
    names = eligible(day)
    actual = sorted(names, key=lambda t: growth(t, day), reverse=True)
    fastest = set(actual[:round(len(names) * 0.2)])
    pred = model.predict(np.array([feats(t, day) for t in names]))
    top_model = [names[i] for i in np.argsort(-pred)[:10]]
    top_last = sorted(names, key=lambda t: feats(t, day)[10], reverse=True)[:10]
    model_hits.append(len(fastest & set(top_model)))
    last_hits.append(len(fastest & set(top_last)))
    print(day, "topics:", len(names), "model:", model_hits[-1], "last month:", last_hits[-1])

print("Average model:", np.mean(model_hits), "| last month:", np.mean(last_hits), "| random: 2")