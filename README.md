# Spend It Right
Creator budget planner for a budget gaming headset brief (EnCode, Live2.ai).

## Setup
```
pip install lightgbm numpy fastapi uvicorn
```
Create `.env` with `YOUTUBE_API_KEY` and `GROQ_API_KEY`.

## Data (not shared, because of YouTube API terms)
```
python find_channels.py
python fetch_videos.py
```
A fresh download can differ from ours, so numbers may vary.

## Reproduce tuning results
```
python reproduce.py
```

## Run the app
```
python settle.py
python flips.py
python -m uvicorn api:app
```

## Results on tuning data (final test not yet run)
| Part | Ours | Baselines |
|---|---|---|
| Influencer Intel MAE, seen creators | 0.818 | usual 0.841 |
| Influencer Intel MAE, unseen creators | 0.790 | usual 0.803 |
| Trend Scout, hits in top 10 | 5.4 | last month 1.8, random 2 |
| Campaign Auditor, caught of 10 | 7.3 | jump rule 2.1 |
| Planner, total views (millions) | 134.0 | most followed 76.4, planner only 143.7 |

Planner with an agent removed (millions): no Intel 119.2, no Trend 134.0, no Auditor 131.8.

## Limits
- The planner does not yet beat the planner-only baseline; Trend Scout changed nothing.
- The auditor rarely catches view spikes.
- The 0.5 shrink for unseen creators was added after seeing the first unseen result (value chosen on held-out training creators). With three earlier posts the error is 0.864.
- Past posts suggest what may work; they do not prove what will.

## Declared tools
YouTube Data API v3, LightGBM, NumPy, FastAPI, gpt-oss-120b on Groq, Claude, GitHub Copilot.