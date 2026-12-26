import csv, re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median, pstdev
import math
import numpy as np
import lightgbm as lgb
from baseline import build_rows

history = defaultdict(list)
with open("data/videos_filtered.csv", encoding="utf-8", newline="") as f:
    for r in csv.DictReader(f):
        t = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
        history[r["channel_id"]].append((t, int(r["view_count"])))
for h in history.values():
    h.sort()
times = {c: [t for t, _ in h] for c, h in history.items()}

def seconds(d):
    units = {"D": 86400, "H": 3600, "M": 60, "S": 1}
    return sum(int(n) * units[u] for n, u in re.findall(r"(\d+)([DHMS])", d))

def features(r):
    c, t = r["channel_id"], r["time"]
    ts = times[c]
    n = bisect_right(ts, t - timedelta(days=7))
    logs = [math.log(v + 1) for _, v in history[c][max(0, n - 30):n]]
    usual = math.log(r["usual"] + 1)
    before = bisect_left(ts, t)
    title = r["title"]
    return [
        usual, n, pstdev(logs),
        median(logs[-3:]) - usual, median(logs) - usual,
        (t - ts[before - 1]).total_seconds() / 86400,
        before - bisect_left(ts, t - timedelta(days=28)),
        seconds(r["duration"]), int(r["category_id"]), t.hour, t.weekday(),
        len(title), title.count("!"), title.count("?"), title.count("#"),
        sum(ch.isdigit() for ch in title),
        sum(ch.isupper() for ch in title) / max(len(title), 1),
    ]

rows = build_rows()
train = [r for r in rows if r["split"] == "train" and not r["unseen"]]
tune = [r for r in rows if r["split"] == "tune" and not r["unseen"]]
X, y = np.array([features(r) for r in train]), np.array([r["target"] for r in train])
Xt, yt = np.array([features(r) for r in tune]), np.array([r["target"] for r in tune])

preds = {}
for q in (0.1, 0.5, 0.9):
    m = lgb.train(
        {"objective": "quantile", "alpha": q, "learning_rate": 0.03,
         "num_leaves": 31, "min_data_in_leaf": 100, "seed": 42, "verbosity": -1},
        lgb.Dataset(X, y), num_boost_round=600)
    preds[q] = m.predict(Xt)
    m.save_model(f"intel_q{int(q * 100)}.txt")

print("Model MAE:", round(float(np.mean(np.abs(preds[0.5] - yt))), 4), "| baseline:", round(float(np.mean(np.abs(yt))), 4))
print("Coverage:", round(float(np.mean((yt >= preds[0.1]) & (yt <= preds[0.9]))), 3))
print("Average range width:", round(float(np.mean(preds[0.9] - preds[0.1])), 3))
# calibrate on the first half of tuning, check on the second half
days = np.array([r["published_at"][:10] for r in tune])
cal, ev = days < "2026-09-01", days >= "2026-09-01"
miss = np.maximum(preds[0.1] - yt, yt - preds[0.9])
offset = float(np.quantile(miss[cal], 0.8))
low, high = preds[0.1] - offset, preds[0.9] + offset
print("Offset:", round(offset, 3))
print("Calibrated coverage:", round(float(np.mean((yt[ev] >= low[ev]) & (yt[ev] <= high[ev]))), 3))
print("Calibrated width:", round(float(np.mean(high[ev] - low[ev])), 3))

gain = np.abs(yt) - np.abs(preds[0.5] - yt)
groups = defaultdict(list)
for r, g in zip(tune, gain):
    groups[r["channel_id"]].append(g)
sums = np.array([(sum(v), len(v)) for v in groups.values()])
rng = np.random.default_rng(42)
boot = []
for _ in range(1000):
    s = sums[rng.integers(0, len(sums), len(sums))].sum(axis=0)
    boot.append(s[0] / s[1])
print("MAE gain 95% CI:", np.percentile(boot, [2.5, 97.5]).round(4))