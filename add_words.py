import csv, json, re
from collections import defaultdict

words = defaultdict(set)
with open("data/videos_filtered.csv", encoding="utf-8", newline="") as f:
    for r in csv.DictReader(f):
        if "2026-08-04" <= r["published_at"][:10] < "2026-09-01":
            words[r["channel_id"]] |= set(re.findall(r"[a-z0-9\u0900-\u097F]{3,}", r["title"].lower()))

cands = json.load(open("candidates.json", encoding="utf-8"))
for c in cands:
    c["words"] = sorted(words[c["id"]])
json.dump(cands, open("candidates.json", "w", encoding="utf-8"), ensure_ascii=False)
print("Updated", len(cands), "creators")