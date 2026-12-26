Data note: Spend It Right (budget gaming headset brief)

Source: YouTube Data API v3 (public data only, no scraping).
Licence/terms: YouTube API Services Terms and Developer Policies; not an open licence, so raw data is not redistributed. The repo will include download scripts and saved predictions.
Collected: 24-25 December 2026.
Coverage: up to 15 months before collection, maximum 500 videos per channel.
Size: 382 channels, 88,470 videos, all five price bands.
Filters: at least 40 videos spanning 12+ months, at least 60% in Gaming or Science & Technology, visible subscriber count.

Result measure: views.
Splits: training before 2026-08-04; tuning 2026-08-04 to 2026-09-28; final test 2026-09-29 to 2026-11-23.
Random seed: 42. Unseen creators: 38 (see splits.json).
Leakage rule: results were collected once, so we may use final views of earlier posts published at least 7 days before the prediction date. Later follower counts are used only for the rate card and most-followed baseline.

Known gaps: channels found by search queries (selection bias); skew towards 1M+ channels (139 of 382); the 500-video cap excludes some very frequent uploaders; view and subscriber counts are single snapshots; Shorts and long videos are mixed; topic filter relies on YouTube categories.
Open question: is this use, including model training, acceptable under YouTube's API policies (30-day storage limit, derived metrics)?
AI tools used: GitHub Copilot, Claude.