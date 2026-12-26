import csv
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from find_channels import (
    BATCH_SIZE,
    QUOTA_REASONS,
    YouTubeAPIError,
    api_get,
    load_api_key,
)


MAX_VIDEOS_PER_CHANNEL = 500
VIDEO_FIELDS = (
    "channel_id",
    "video_id",
    "published_at",
    "title",
    "view_count",
    "like_count",
    "duration",
    "category_id",
    "fetched_at",
)


def subtract_months(value, months):
    month_index = value.year * 12 + value.month - 1 - months
    year, month_index = divmod(month_index, 12)
    month = month_index + 1
    if month == 2:
        last_day = 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28
    elif month in (4, 6, 9, 11):
        last_day = 30
    else:
        last_day = 31
    return value.replace(year=year, month=month, day=min(value.day, last_day))


def read_channel_ids(path):
    with path.open(newline="", encoding="utf-8") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames or "channel_id" not in reader.fieldnames:
            raise ValueError(f"{path} must have a channel_id column")
        return list(
            dict.fromkeys(
                row["channel_id"].strip()
                for row in reader
                if row.get("channel_id") and row["channel_id"].strip()
            )
        )


def read_existing_video_ids(path):
    if not path.exists() or path.stat().st_size == 0:
        return set()
    with path.open(newline="", encoding="utf-8") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames or "video_id" not in reader.fieldnames:
            raise ValueError(f"{path} exists but has no video_id column")
        return {row["video_id"] for row in reader if row.get("video_id")}


def read_completed_channel_ids(path):
    if not path.exists():
        return set()
    return {
        channel_id
        for channel_id in path.read_text(encoding="utf-8").splitlines()
        if channel_id
    }


def mark_channel_complete(path, channel_id, completed_channel_ids):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as checkpoint_file:
        if checkpoint_file.tell():
            checkpoint_file.seek(-1, os.SEEK_END)
            if checkpoint_file.read(1) != b"\n":
                checkpoint_file.write(b"\n")
        checkpoint_file.write((channel_id + "\n").encode("utf-8"))
        checkpoint_file.flush()
        os.fsync(checkpoint_file.fileno())
    completed_channel_ids.add(channel_id)


def get_uploads_playlists(channel_ids, api_key):
    uploads = {}
    for offset in range(0, len(channel_ids), BATCH_SIZE):
        batch = channel_ids[offset : offset + BATCH_SIZE]
        print(
            f"Loading uploads playlists: {min(offset + len(batch), len(channel_ids))}"
            f"/{len(channel_ids)} channels",
            file=sys.stderr,
            flush=True,
        )
        payload = api_get(
            "channels",
            {
                "part": "contentDetails",
                "id": ",".join(batch),
                "maxResults": BATCH_SIZE,
            },
            api_key,
        )
        for item in payload.get("items", []):
            playlist_id = (
                item.get("contentDetails", {})
                .get("relatedPlaylists", {})
                .get("uploads")
            )
            if playlist_id:
                uploads[item["id"]] = playlist_id
    return uploads


def video_rows(video_ids, channel_id, api_key, fetched_at):
    rows = []
    for offset in range(0, len(video_ids), BATCH_SIZE):
        batch = video_ids[offset : offset + BATCH_SIZE]
        payload = api_get(
            "videos",
            {
                "part": "snippet,statistics,contentDetails",
                "id": ",".join(batch),
                "maxResults": BATCH_SIZE,
            },
            api_key,
        )
        for item in payload.get("items", []):
            snippet = item.get("snippet", {})
            statistics = item.get("statistics", {})
            content_details = item.get("contentDetails", {})
            rows.append(
                {
                    "channel_id": channel_id,
                    "video_id": item["id"],
                    "published_at": snippet.get("publishedAt", ""),
                    "title": snippet.get("title", ""),
                    "view_count": statistics.get("viewCount", ""),
                    "like_count": statistics.get("likeCount", ""),
                    "duration": content_details.get("duration", ""),
                    "category_id": snippet.get("categoryId", ""),
                    "fetched_at": fetched_at,
                }
            )
    return rows


def append_video_rows(writer, output_file, rows, existing_video_ids):
    writer.writerows(rows)
    output_file.flush()
    os.fsync(output_file.fileno())
    existing_video_ids.update(row["video_id"] for row in rows)


def fetch_channel_videos(
    channel_id,
    playlist_id,
    cutoff,
    api_key,
    writer,
    output_file,
    existing_video_ids,
):
    page_token = None
    listed_count = 0
    while listed_count < MAX_VIDEOS_PER_CHANNEL:
        page_size = min(BATCH_SIZE, MAX_VIDEOS_PER_CHANNEL - listed_count)
        params = {
            "part": "snippet",
            "playlistId": playlist_id,
            "maxResults": page_size,
        }
        if page_token:
            params["pageToken"] = page_token
        payload = api_get("playlistItems", params, api_key)
        page_items = payload.get("items", [])
        if not page_items:
            break

        page_video_ids = []
        page_video_ids_seen = set()
        stop_paging = False
        for item in page_items:
            listed_count += 1
            snippet = item.get("snippet", {})
            published_at = snippet.get("publishedAt")
            if published_at:
                published = datetime.fromisoformat(
                    published_at.replace("Z", "+00:00")
                )
                if published < cutoff:
                    stop_paging = True
                    break

            video_id = snippet.get("resourceId", {}).get("videoId")
            if (
                video_id
                and video_id not in existing_video_ids
                and video_id not in page_video_ids_seen
            ):
                page_video_ids.append(video_id)
                page_video_ids_seen.add(video_id)
            if listed_count >= MAX_VIDEOS_PER_CHANNEL:
                stop_paging = True
                break

        if page_video_ids:
            fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            rows = video_rows(page_video_ids, channel_id, api_key, fetched_at)
            append_video_rows(
                writer, output_file, rows, existing_video_ids
            )

        if stop_paging:
            break
        page_token = payload.get("nextPageToken")
        if not page_token:
            break


def main():
    project_dir = Path(__file__).resolve().parent
    try:
        api_key = load_api_key(project_dir / ".env")
    except FileNotFoundError:
        api_key = os.environ.get("YOUTUBE_API_KEY")
    if not api_key:
        print("YOUTUBE_API_KEY was not found in .env or the environment.", file=sys.stderr)
        return 1

    channels_path = project_dir / "data" / "channels.csv"
    videos_path = project_dir / "data" / "videos.csv"
    completed_channels_path = project_dir / "data" / "videos_completed_channels.txt"
    channel_ids = read_channel_ids(channels_path)
    existing_video_ids = read_existing_video_ids(videos_path)
    completed_channel_ids = read_completed_channel_ids(completed_channels_path)
    pending_channel_ids = [
        channel_id for channel_id in channel_ids if channel_id not in completed_channel_ids
    ]
    print(
        f"Resuming {len(pending_channel_ids)} pending channels; "
        f"skipping {len(existing_video_ids)} video IDs already in {videos_path}.",
        file=sys.stderr,
        flush=True,
    )
    videos_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not videos_path.exists() or videos_path.stat().st_size == 0
    now = datetime.now(timezone.utc)
    cutoff = subtract_months(now, 15)

    processed_channels = 0
    try:
        with videos_path.open("a", newline="", encoding="utf-8") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=VIDEO_FIELDS)
            if write_header:
                writer.writeheader()
                output_file.flush()
            uploads = get_uploads_playlists(pending_channel_ids, api_key)
            for index, channel_id in enumerate(pending_channel_ids, start=1):
                print(
                    f"Fetching channel {index}/{len(pending_channel_ids)}: {channel_id}",
                    file=sys.stderr,
                    flush=True,
                )
                playlist_id = uploads.get(channel_id)
                if playlist_id:
                    fetch_channel_videos(
                        channel_id,
                        playlist_id,
                        cutoff,
                        api_key,
                        writer,
                        output_file,
                        existing_video_ids,
                    )
                mark_channel_complete(
                    completed_channels_path, channel_id, completed_channel_ids
                )
                processed_channels += 1
                print(
                    f"Processed channels: {processed_channels}/{len(pending_channel_ids)} "
                    f"({len(completed_channel_ids)} complete total)",
                    file=sys.stderr,
                    flush=True,
                )
    except YouTubeAPIError as error:
        if error.reason not in QUOTA_REASONS:
            raise
        print(
            f"YouTube API quota limit reached ({error.reason}): {error}. "
            f"Stopped cleanly after processing {processed_channels} channels; "
            f"saved videos are resumable in {videos_path}.",
            file=sys.stderr,
        )
        return 0
    except KeyboardInterrupt:
        print(
            f"Interrupted; saved videos and completed-channel checkpoints are "
            f"resumable from {videos_path}.",
            file=sys.stderr,
        )
        return 130

    print(
        f"Finished {len(pending_channel_ids)} pending channels; "
        f"{len(completed_channel_ids)} channels are complete and "
        f"{len(existing_video_ids)} video rows are available in {videos_path}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
