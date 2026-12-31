import math,os
from datetime import timedelta
from statistics import median
import numpy as np
import lightgbm as lgb
from model import features, history, times, build_rows

SHRINK = 0.5  # for unseen creators, chosen on held-out training creators
booster = lgb.Booster(model_file="intel_q50.txt")
rows = [r for r in build_rows() if r["split"] == os.environ.get("SPLIT", "tune") and r["unseen"]]
y = np.array([r["target"] for r in rows])
full = SHRINK * booster.predict(np.array([features(r) for r in rows]))

three = []
for r in rows:
    c = r["channel_id"]
    saved = history[c], times[c], r["usual"]
    visible = [p for p in history[c] if p[0] <= r["time"] - timedelta(days=7)][-3:]
    history[c], times[c] = visible, [t for t, _ in visible]
    usual3 = median(v for _, v in visible)
    r["usual"] = usual3
    pred = SHRINK * booster.predict(np.array([features(r)]))[0]
    history[c], times[c], r["usual"] = saved
    three.append(pred + math.log((usual3 + 1) / (r["usual"] + 1)))

print("Unseen posts:", len(rows))
print("Usual:", round(float(np.abs(y).mean()), 4))
print("Model, all earlier posts:", round(float(np.abs(full - y).mean()), 4))
print("Model, three posts only:", round(float(np.abs(np.array(three) - y).mean()), 4))