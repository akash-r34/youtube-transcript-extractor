#!/usr/bin/env python3
"""
YouTube Channel Transcript Bulk Extractor
Extracts transcripts from every public video on a YouTube channel.
"""

import argparse
import csv
import glob
import os
import re
import sys
import time
from datetime import datetime, timezone

import yt_dlp
from youtube_transcript_api import (
    YouTubeTranscriptApi,
)
from youtube_transcript_api._errors import (
    AgeRestricted,
    CouldNotRetrieveTranscript,
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Extract transcripts from every public video on a YouTube channel."
    )
    parser.add_argument("channel_url", help="YouTube channel URL (any format)")
    parser.add_argument("--output-dir", default="./transcripts", help="Output directory (default: ./transcripts)")
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds between requests (default: 1.5)")
    parser.add_argument("--lang", default="en", help="Preferred transcript language code (default: en)")
    parser.add_argument("--overwrite", action="store_true", help="Re-download even if file already exists")
    return parser.parse_args()


def enumerate_videos(channel_url):
    ydl_opts = {
        "extract_flat": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
    }

    def _extract(url):
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info:
            return []
        entries = info.get("entries") or []
        # Flat playlists can nest one level: channel -> playlist tab -> entries
        if entries and entries[0] and entries[0].get("_type") == "playlist":
            nested = []
            for tab in entries:
                nested.extend(tab.get("entries") or [])
            entries = nested
        return [
            {"id": e["id"], "title": e.get("title") or e["id"]}
            for e in entries
            if e and e.get("id")
        ]

    videos = _extract(channel_url)
    if not videos:
        # Try the /videos tab explicitly
        alt_url = channel_url.rstrip("/") + "/videos"
        videos = _extract(alt_url)
    return videos


def sanitize_filename(title):
    # Remove filesystem-unsafe characters
    sanitized = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    # Collapse whitespace and strip leading/trailing spaces
    sanitized = re.sub(r"\s+", " ", sanitized).strip()
    # Truncate to 100 chars
    return sanitized[:100]


def already_extracted(output_dir, video_id):
    pattern = os.path.join(output_dir, f"*_{video_id}.txt")
    return bool(glob.glob(pattern))


_api = YouTubeTranscriptApi()


def fetch_transcript(video_id, preferred_lang):
    transcript_list = _api.list(video_id)

    # Try manual captions in preferred lang
    try:
        t = transcript_list.find_manually_created_transcript([preferred_lang])
        segments = t.fetch()
        return segments, t.language_code, False
    except NoTranscriptFound:
        pass

    # Try any manual caption
    manual = [t for t in transcript_list if not t.is_generated]
    if manual:
        t = manual[0]
        segments = t.fetch()
        return segments, t.language_code, False

    # Try auto-generated in preferred lang
    try:
        t = transcript_list.find_generated_transcript([preferred_lang])
        segments = t.fetch()
        return segments, t.language_code, True
    except NoTranscriptFound:
        pass

    # Try any auto-generated caption
    generated = [t for t in transcript_list if t.is_generated]
    if generated:
        t = generated[0]
        segments = t.fetch()
        return segments, t.language_code, True

    raise NoTranscriptFound(video_id, [preferred_lang], transcript_list)


def write_transcript_file(output_dir, video_id, title, lang, is_generated, segments):
    os.makedirs(output_dir, exist_ok=True)
    safe_title = sanitize_filename(title)
    filename = f"{safe_title}_{video_id}.txt"
    filepath = os.path.join(output_dir, filename)

    transcript_type = "auto-generated" if is_generated else "manual"
    timestamp = datetime.now(timezone.utc).isoformat()
    url = f"https://www.youtube.com/watch?v={video_id}"

    header = (
        f"Title:     {title}\n"
        f"URL:       {url}\n"
        f"Language:  {lang} ({transcript_type})\n"
        f"Extracted: {timestamp}\n"
        f"{'─' * 60}\n\n"
    )

    text = "\n".join(seg.text for seg in segments)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(header + text + "\n")

    return filename


def run_with_retry(fn, *args, max_attempts=3, **kwargs):
    delay = 2
    for attempt in range(1, max_attempts + 1):
        try:
            return fn(*args, **kwargs)
        except (RequestBlocked, IpBlocked):
            if attempt == max_attempts:
                raise
            print(f"  Rate limited / blocked. Backing off {delay}s...")
            time.sleep(delay)
            delay *= 2


def print_summary(total, saved, skipped_counts):
    print("\n" + "=" * 60)
    print(f"Summary")
    print(f"  Total videos found : {total}")
    print(f"  Transcripts saved  : {saved}")
    skipped_total = sum(skipped_counts.values())
    if skipped_total:
        print(f"  Skipped            : {skipped_total}")
        for reason, count in sorted(skipped_counts.items()):
            print(f"    {reason:<22}: {count}")
    print("=" * 60)


def main():
    args = parse_args()

    print(f"Enumerating videos from: {args.channel_url}")
    videos = enumerate_videos(args.channel_url)
    if not videos:
        print("No videos found. Check the channel URL and try again.", file=sys.stderr)
        sys.exit(1)

    total = len(videos)
    print(f"Found {total} videos.\n")

    os.makedirs(args.output_dir, exist_ok=True)
    log_path = os.path.join(args.output_dir, "transcript_log.csv")
    log_exists = os.path.isfile(log_path)

    saved = 0
    skipped_counts: dict[str, int] = {}

    def record_skip(reason):
        skipped_counts[reason] = skipped_counts.get(reason, 0) + 1

    try:
        with open(log_path, "a", newline="", encoding="utf-8") as log_file:
            writer = csv.DictWriter(log_file, fieldnames=["video_id", "title", "status", "reason", "filename"])
            if not log_exists:
                writer.writeheader()

            for idx, video in enumerate(videos, start=1):
                vid_id = video["id"]
                title = video["title"]
                prefix = f"[{idx}/{total}]"

                if not args.overwrite and already_extracted(args.output_dir, vid_id):
                    print(f"{prefix} Skipped (already exists): \"{title}\" ({vid_id})")
                    record_skip("already_exists")
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": "already_exists", "filename": ""})
                    continue

                try:
                    segments, lang, is_generated = run_with_retry(
                        fetch_transcript, vid_id, args.lang
                    )
                    filename = write_transcript_file(
                        args.output_dir, vid_id, title, lang, is_generated, segments
                    )
                    saved += 1
                    print(f"{prefix} Saved: \"{title}\" ({vid_id}) [{lang}]")
                    writer.writerow({"video_id": vid_id, "title": title, "status": "saved", "reason": "", "filename": filename})

                except TranscriptsDisabled:
                    reason = "disabled"
                    print(f"{prefix} Skipped (transcripts disabled): \"{title}\" ({vid_id})")
                    record_skip(reason)
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": reason, "filename": ""})

                except NoTranscriptFound:
                    reason = "no_transcript"
                    print(f"{prefix} Skipped (no transcript): \"{title}\" ({vid_id})")
                    record_skip(reason)
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": reason, "filename": ""})

                except AgeRestricted:
                    reason = "age_restricted"
                    print(f"{prefix} Skipped (age restricted): \"{title}\" ({vid_id})")
                    record_skip(reason)
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": reason, "filename": ""})

                except VideoUnavailable:
                    reason = "unavailable"
                    print(f"{prefix} Skipped (video unavailable): \"{title}\" ({vid_id})")
                    record_skip(reason)
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": reason, "filename": ""})

                except CouldNotRetrieveTranscript as e:
                    reason = f"error: {type(e).__name__}"
                    print(f"{prefix} Skipped ({reason}): \"{title}\" ({vid_id})")
                    record_skip(reason)
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": reason, "filename": ""})

                except Exception as e:
                    reason = f"error: {type(e).__name__}"
                    print(f"{prefix} Skipped ({reason}): \"{title}\" ({vid_id})")
                    record_skip(reason)
                    writer.writerow({"video_id": vid_id, "title": title, "status": "skipped", "reason": reason, "filename": ""})

                log_file.flush()
                time.sleep(args.delay)

    except KeyboardInterrupt:
        print("\nInterrupted by user.")

    print_summary(total, saved, skipped_counts)
    print(f"\nLog written to: {log_path}")


if __name__ == "__main__":
    main()
