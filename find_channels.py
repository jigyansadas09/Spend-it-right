import csv
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
import socket
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *args: _getaddrinfo(host, port, socket.AF_INET, *args)


API_BASE = "https://www.googleapis.com/youtube/v3"
REQUEST_TIMEOUT_SECONDS = 30
MIN_VIDEO_COUNT = 60
BATCH_SIZE = 50
QUERIES = [
    "Indian gaming YouTubers",
    "Hindi gaming channels",
    "Indian PC gaming channels",
    "Indian mobile gaming channels",
    "Indian BGMI gameplay channels",
    "Indian Free Fire gaming channels",
    "Indian Minecraft gaming channels",
    "Indian GTA gaming channels",
    "Indian gaming reviews",
    "Indian gaming channel recommendations",
    "Indian gaming news and reviews",
    "Indian esports gaming creators",
    "global gaming YouTubers",
    "PC gaming channels",
    "console gaming channels",
    "gaming hardware reviews",
    "video game reviews",
    "Nintendo gaming channels",
    "PlayStation gaming channels",
    "Xbox gaming channels",
    "Minecraft gaming creators",
    "technology reviewers India",
    "Hindi tech review channels",
    "Indian smartphone reviews",
    "Indian laptop reviews",
    "Indian gadget reviews",
    "Indian camera reviews",
    "Indian PC hardware reviews",
    "Indian tech news and reviews",
    "Indian consumer electronics reviews",
    "global technology reviewers",
    "smartphone review channels",
    "laptop review channels",
    "camera review channels",
    "PC hardware review channels",
    "consumer electronics reviewers",
    "technology product reviews",
    "audio gear review channels",
    "TV review channels",
    "tech gadgets review channels",
]
QUOTA_REASONS = {
    "quotaExceeded",
    "dailyLimitExceeded",
    "rateLimitExceeded",
    "userRateLimitExceeded",
    "concurrentLimitExceeded",
}
CSV_FIELDS = (
    "channel_id",
    "title",
    "description",
    "subscriber_count",
    "video_count",
)


class YouTubeAPIError(Exception):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def load_api_key(env_path):
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        name, separator, value = line.partition("=")
        if separator and name.strip() == "YOUTUBE_API_KEY":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            if value:
                return value

    return os.environ.get("YOUTUBE_API_KEY")


def api_error_from_payload(payload, status_code=None):
    error = payload.get("error", {})
    errors = error.get("errors", [])
    reason = errors[0].get("reason") if errors else None
    message = error.get("message", "Unknown YouTube Data API error")
    if not reason:
        reason = "httpError" if status_code else "apiError"
    return YouTubeAPIError(reason, message)


def api_get(resource, params, api_key):
    query = urlencode(dict(params, key=api_key))
    request_url = f"{API_BASE}/{resource}?{query}"
    try:
        with urlopen(request_url, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            payload = json.loads(error.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise YouTubeAPIError(
                "httpError", f"YouTube API returned HTTP {error.code}"
            ) from error
        raise api_error_from_payload(payload, error.code) from error

    if "error" in payload:
        raise api_error_from_payload(payload)
    return payload


def search_channels(api_key):
    channels = {}
    for query in QUERIES:
        payload = api_get(
            "search",
            {
                "part": "snippet",
                "type": "channel",
                "maxResults": 50,
                "q": query,
            },
            api_key,
        )
        for item in payload.get("items", []):
            channel_id = item.get("id", {}).get("channelId")
            snippet = item.get("snippet", {})
            if channel_id:
                channels.setdefault(
                    channel_id,
                    {
                        "channel_id": channel_id,
                        "title": snippet.get("title", ""),
                        "description": snippet.get("description", ""),
                    },
                )
        print(f"Searched: {query}", file=sys.stderr)
    return channels


def fetch_channel_statistics(channel_ids, channel_details, api_key, channels):
    for offset in range(0, len(channel_ids), BATCH_SIZE):
        batch = channel_ids[offset : offset + BATCH_SIZE]
        payload = api_get(
            "channels",
            {
                "part": "statistics",
                "id": ",".join(batch),
                "maxResults": BATCH_SIZE,
            },
            api_key,
        )
        for item in payload.get("items", []):
            statistics = item.get("statistics", {})
            video_count = int(statistics.get("videoCount", 0))
            if video_count < MIN_VIDEO_COUNT:
                continue
            search_result = channel_details[item["id"]]
            channels.append(
                {
                    "channel_id": item["id"],
                    "title": search_result["title"],
                    "description": search_result["description"],
                    "subscriber_count": statistics.get("subscriberCount", ""),
                    "video_count": video_count,
                }
            )
        print(
            f"Fetched channel statistics: {min(offset + len(batch), len(channel_ids))}"
            f"/{len(channel_ids)}",
            file=sys.stderr,
        )
    return channels


def save_channels(path, channels):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(channels)


def main():
    project_dir = Path(__file__).resolve().parent
    try:
        api_key = load_api_key(project_dir / ".env")
    except FileNotFoundError:
        api_key = os.environ.get("YOUTUBE_API_KEY")
    if not api_key:
        print("YOUTUBE_API_KEY was not found in .env or the environment.", file=sys.stderr)
        return 1

    output_path = project_dir / "data" / "channels.csv"
    channels = []
    try:
        search_results = search_channels(api_key)
        fetch_channel_statistics(
            list(search_results), search_results, api_key, channels
        )
    except YouTubeAPIError as error:
        if error.reason not in QUOTA_REASONS:
            raise
        save_channels(output_path, channels)
        print(
            f"YouTube API quota limit reached ({error.reason}): {error}. "
            f"Stopped; saved {len(channels)} complete channels to {output_path}.",
            file=sys.stderr,
        )
        return 0

    save_channels(output_path, channels)
    print(f"Saved {len(channels)} channels to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
