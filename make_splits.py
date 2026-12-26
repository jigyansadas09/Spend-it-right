import csv, json, random
from datetime import date, timedelta

with open("data/channels_filtered.csv", encoding="utf-8", newline="") as f:
    ids = sorted(r["channel_id"] for r in csv.DictReader(f))

SEED = 42
unseen = random.Random(SEED).sample(ids, round(len(ids) * 0.10))
end = date(2026, 12, 24) - timedelta(days=30)
test_start = end - timedelta(weeks=8)
tune_start = test_start - timedelta(weeks=8)

splits = {
    "seed": SEED,
    "result_measure": "view_count",
    "tune_start": str(tune_start),
    "test_start": str(test_start),
    "test_end_exclusive": str(end),
    "unseen_creators": unseen,
}
with open("splits.json", "w") as f:
    json.dump(splits, f, indent=2)

print({k: v for k, v in splits.items() if k != "unseen_creators"})
print("Unseen creators:", len(unseen))