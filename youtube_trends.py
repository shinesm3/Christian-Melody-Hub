#!/usr/bin/env python3
"""Discover recent/popular public YouTube topics for original Reel inspiration.

Only public metadata is retrieved through the official YouTube Data API.
No YouTube video/audio is downloaded or copied into Instagram Reels.
"""
from __future__ import annotations
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "trend_discovery.json"
QUERIES = [
    "Malayalam fashion glamour",
    "Malayalam dance viral",
    "Kerala fashion trending",
    "Malayalam entertainment trending",
]

def main() -> None:
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise SystemExit("Missing YOUTUBE_API_KEY GitHub Actions secret.")
    published_after = (datetime.now(timezone.utc) - timedelta(days=21)).isoformat(timespec="seconds").replace("+00:00", "Z")
    found = {}
    for query in QUERIES:
        response = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "key": key, "part": "snippet", "type": "video",
                "q": query, "regionCode": "IN", "relevanceLanguage": "ml",
                "order": "viewCount", "publishedAfter": published_after,
                "maxResults": 20, "safeSearch": "moderate",
            },
            timeout=30,
        )
        response.raise_for_status()
        for item in response.json().get("items", []):
            vid = item.get("id", {}).get("videoId")
            snippet = item.get("snippet", {})
            if not vid:
                continue
            found[vid] = {
                "video_id": vid,
                "title": snippet.get("title", ""),
                "channel_title": snippet.get("channelTitle", ""),
                "published_at": snippet.get("publishedAt", ""),
                "description": (snippet.get("description", "") or "")[:700],
                "youtube_url": f"https://www.youtube.com/watch?v={vid}",
                "discovery_queries": sorted(set(found.get(vid, {}).get("discovery_queries", []) + [query])),
                "use": "INSPIRATION_ONLY_NO_REUPLOAD",
            }
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window_days": 21,
        "region": "IN",
        "items": list(found.values()),
        "notice": "Public YouTube metadata only. This report is for trend research and original concept inspiration. Do not download, repost, or transform source footage without explicit rights and permission.",
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(found)} trending public-video references to {OUT.name}.")

if __name__ == "__main__":
    main()
