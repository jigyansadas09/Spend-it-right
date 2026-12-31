import csv, json, os
import numpy as np
import lightgbm as lgb
from model import features, build_rows

SPLIT = os.environ.get("SPLIT", "tune")
rows = [r for r in build_rows() if r["split"] == SPLIT]
X = np.array([features(r) for r in rows])
y = np.array([r["target"] for r in rows])
unseen = np.array([r["unseen"] for r in rows])
q = {a: lgb.Booster(model_file=f"intel_q{a}.txt").predict(X) for a in (10, 50, 90)}
mid = np.where(unseen, 0.5 * q[50], q[50])
low, high = q[10] - 0.155, q[90] + 0.155

def ci(gain, idx):
    groups = {}
    for i, g in zip(idx, gain):
        groups.setdefault(rows[i]["channel_id"], []).append(g)
    s = np.array([(sum(v), len(v)) for v in groups.values()])
    rng = np.random.default_rng(42)
    boot = [np.divide(*s[rng.integers(0, len(s), len(s))].sum(axis=0)) for _ in range(1000)]
    return np.percentile(boot, [2.5, 97.5]).round(4).tolist()

done = json.load(open(f"llm_baseline_{SPLIT}.json", encoding="utf-8"))
for name, mask in (("seen", ~unseen), ("unseen", unseen)):
    i = np.where(mask)[0]
    err = np.abs(mid[i] - y[i])
    print(name, "posts:", len(i), "| model:", round(float(err.mean()), 4), "| usual:", round(float(np.abs(y[i]).mean()), 4),
          "| gain CI:", ci(np.abs(y[i]) - err, i))
    j = [k for k in i if rows[k]["video_id"] in done]
    lm = np.array([done[rows[k]["video_id"]]["pred"] for k in j])
    e_lm, e_us = np.abs(lm - y[j]), np.abs(mid[j] - y[j])
    print(name, "on LLM posts:", len(j), "| model:", round(float(e_us.mean()), 4), "| LLM:", round(float(e_lm.mean()), 4),
          "| gain CI:", ci(e_lm - e_us, j))
print("Coverage:", round(float(((y >= low) & (y <= high)).mean()), 3), "width:", round(float((high - low).mean()), 3),
      "| baseline coverage:", round(float(((y >= -1.317) & (y <= 1.397)).mean()), 3), "width: 2.714")

with open(f"final_predictions_{SPLIT}.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["video_id", "unseen", "actual", "predicted", "low", "high"])
    w.writerows(zip([r["video_id"] for r in rows], unseen, y, mid, low, high))