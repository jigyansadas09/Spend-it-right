import numpy as np
import lightgbm as lgb
from model import features, build_rows

rows = [r for r in build_rows() if not r["unseen"] and r["split"] in ("train", "tune")]
ids = sorted({r["channel_id"] for r in rows})
np.random.default_rng(7).shuffle(ids)
fold = {c: i % 5 for i, c in enumerate(ids)}
X = np.array([features(r) for r in rows])
y = np.array([r["target"] for r in rows])
f = np.array([fold[r["channel_id"]] for r in rows])
train = np.array([r["split"] == "train" for r in rows])

variants = {"current": ([], 31, 100), "regularised": ([], 7, 1000), "no size features": ([0, 1], 15, 500)}
for name, (drop, leaves, leaf_min) in variants.items():
    cols = [i for i in range(X.shape[1]) if i not in drop]
    pred = np.zeros(len(y))
    for k in range(5):
        m = lgb.train({"objective": "quantile", "alpha": 0.5, "learning_rate": 0.03, "num_leaves": leaves,
                       "min_data_in_leaf": leaf_min, "seed": 42, "verbosity": -1},
                      lgb.Dataset(X[train & (f != k)][:, cols], y[train & (f != k)]), num_boost_round=600)
        part = ~train & (f == k)
        pred[part] = m.predict(X[part][:, cols])
    for a in (1.0, 0.75, 0.5):
        print(name, "shrink", a, "MAE:", round(float(np.abs(a * pred[~train] - y[~train]).mean()), 4))
print("usual:", round(float(np.abs(y[~train]).mean()), 4))