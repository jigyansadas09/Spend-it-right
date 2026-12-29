from datetime import timedelta
import numpy as np
import lightgbm as lgb
import planner as p

ratio = np.minimum(np.exp(np.array(p.y)), 20)
mean_model = lgb.train({"objective": "tweedie", "tweedie_variance_power": 1.3, "learning_rate": 0.03,
                        "num_leaves": 15, "min_data_in_leaf": 300, "seed": 42, "verbosity": -1},
                       lgb.Dataset(np.array(p.X), ratio), num_boost_round=400)

total_old, total_new, wins = 0, 0, 0
for k in range(5):
    d = p.start + timedelta(weeks=k)
    cands = p.candidates(d)
    old = p.earned(p.plan(cands), d)
    for c in cands:
        usual, x = p.features(p.full[c["id"]], p.num(d), 14)
        mean = usual * float(mean_model.predict(np.array([x]))[0])
        c["value"] = (0.75 * mean + 0.25 * c["low"]) * (1 + 0.2 * c["trend_share"]) * (1 - c["audit_risk"])
    new = p.earned(p.plan(cands), d)
    total_old += old
    total_new += new
    wins += new > old
    print(d, "old:", old, "new:", new, flush=True)

print("TOTAL old:", total_old, "new:", total_new, "| dates won:", wins, "of 5")