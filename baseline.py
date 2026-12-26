import csv, json, math
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median, quantiles

def build_rows():
    splits = json.load(open("splits.json"))
    by_channel = defaultdict(list)
    with open("data/videos_filtered.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            r["time"] = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
            by_channel[r["channel_id"]].append(r)

    rows = []
    for cid, posts in by_channel.items():
        posts.sort(key=lambda r: r["time"])
        times = [r["time"] for r in posts]
        for r in posts:
            n = bisect_right(times, r["time"] - timedelta(days=7))
            if n < 10:
                continue
            usual = median(int(p["view_count"]) for p in posts[n - 10:n])
            day = r["published_at"][:10]
            if day >= splits["test_end_exclusive"]:
                continue
            split = "train" if day < splits["tune_start"] else "tune" if day < splits["test_start"] else "test"
            r["usual"] = usual
            r["target"] = math.log((int(r["view_count"]) + 1) / (usual + 1))
            r["split"] = split
            r["unseen"] = cid in splits["unseen_creators"]
            rows.append(r)
    return rows

if __name__ == "__main__":
    rows = build_rows()
    train = [r["target"] for r in rows if r["split"] == "train" and not r["unseen"]]
    tune = [r["target"] for r in rows if r["split"] == "tune" and not r["unseen"]]
    cuts = quantiles(train, n=10)
    low, high = cuts[0], cuts[-1]
    print("Train posts:", len(train), "Tune posts:", len(tune))
    print("Usual-result baseline MAE:", round(sum(abs(t) for t in tune) / len(tune), 4))
    print("Baseline range:", round(low, 3), "to", round(high, 3))
    print("Coverage:", round(sum(low <= t <= high for t in tune) / len(tune), 3))