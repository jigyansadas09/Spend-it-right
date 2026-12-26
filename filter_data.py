import csv
from collections import Counter, defaultdict
from datetime import datetime

videos = defaultdict(dict)
with open("data/videos.csv", encoding="utf-8", newline="") as f:
    reader = csv.DictReader(f)
    video_fields = reader.fieldnames
    for r in reader:
        if r["view_count"] and r["published_at"]:
            videos[r["channel_id"]][r["video_id"]] = r

with open("data/channels.csv", encoding="utf-8", newline="") as f:
    reader = csv.DictReader(f)
    channel_fields = reader.fieldnames
    channels = list(reader)

kept, reasons, bands = [], Counter(), Counter()
for c in channels:
    rows = list(videos.get(c["channel_id"], {}).values())
    if len(rows) < 40:
        reasons["under 40 videos"] += 1
        continue
    dates = [datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")) for r in rows]
    if (max(dates) - min(dates)).days < 365:
        reasons["under 12 months"] += 1
        continue
    if sum(r["category_id"] in ("20", "28") for r in rows) / len(rows) < 0.6:
        reasons["off topic"] += 1
        continue
    if not c["subscriber_count"]:
        reasons["hidden subscribers"] += 1
        continue
    s = int(c["subscriber_count"])
    band = "<10k" if s < 10_000 else "10k-50k" if s < 50_000 else "50k-250k" if s < 250_000 else "250k-1M" if s < 1_000_000 else "1M+"
    bands[band] += 1
    kept.append(c)

with open("data/channels_filtered.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=channel_fields)
    w.writeheader()
    w.writerows(kept)

with open("data/videos_filtered.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=video_fields)
    w.writeheader()
    for c in kept:
        w.writerows(videos[c["channel_id"]].values())

print("Kept channels:", len(kept))
print("Kept videos:", sum(len(videos[c["channel_id"]]) for c in kept))
print("Removed:", dict(reasons))
print("Price bands:", dict(bands))