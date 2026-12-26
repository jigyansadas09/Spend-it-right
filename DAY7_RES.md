Day 7: tuning-data results (creators seen in training)
Train posts: 49,757. Tuning posts: 9,932.

Baseline (usual result): MAE 0.841, range width 2.714, coverage 0.802.
Influencer Intel (LightGBM quantile): MAE 0.818, raw coverage 0.733, raw width 2.249.
MAE gain 95% bootstrap CI (resampling creators): 0.0033 to 0.042.

Ranges calibrated on tuning posts before 2026-09-01 (offset 0.155) and checked on later tuning posts: coverage 0.784, width 2.568.

Pending: language model baseline, unseen creators, final test, Trend Scout, Campaign Auditor, planner.
Limit: the gain over the baseline is small (about 3%).