#!/usr/bin/env python3
"""Collect public Malayalam/Tamil music trend metadata; never fetch audio."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
FEED = "https://rss.applemarketingtools.com/api/v2/in/music/most-played/100/songs.json"
ARTIST_HINTS = {
    "Malayalam": ("sushin shyam", "jakes bejoy", "rex vijayan", "bijibal", "gopi sundar", "shaan rahman", "hesham", "m. jayachandran", "vishnu vijay"),
    "Tamil": ("anirudh", "sai abhyankkar", "a.r. rahman", "hiphop tamizha", "d. imman", "ilaiyaraaja", "yuvan shankar raja", "santhosh narayanan", "g v prakash"),
}

def classify(track):
    genres = " ".join(g.get("name", "") if isinstance(g, dict) else str(g) for g in track.get("genres", [])).lower()
    text = (track.get("name", "") + " " + track.get("artistName", "")).lower()
    for language in ("Malayalam", "Tamil"):
        if language.lower() in genres or any(hint in text for hint in ARTIST_HINTS[language]):
            return language
    return None

def main():
    now = datetime.now(timezone.utc)
    data = {"generated_at": now.isoformat(), "region": "India", "source": "Apple Music RSS public chart",
            "source_url": FEED, "rights_notice": "Metadata and links only. No audio is downloaded or embedded. Check Instagram in-app music availability and usage rights before selecting a commercial track.",
            "items": [], "status": "OK"}
    try:
        response = requests.get(FEED, timeout=25, headers={"User-Agent": "PopcornMollywoodTrendResearch/1.0"})
        response.raise_for_status()
        tracks = response.json().get("feed", {}).get("results", [])
        for rank, track in enumerate(tracks, 1):
            language = classify(track)
            if language:
                data["items"].append({"rank_in_india_top_100": rank, "language": language,
                    "title": track.get("name", ""), "artist": track.get("artistName", ""),
                    "album": track.get("collectionName", ""), "track_url": track.get("url", ""),
                    "trend_source": "Apple Music India Top 100",
                    "selection_status": "CHECK_IN_INSTAGRAM_MUSIC_LIBRARY",
                    "usage_status": "NOT_LICENSE_VERIFIED"})
    except Exception as exc:
        data["status"] = "SOURCE_UNAVAILABLE"
        data["error"] = str(exc)
    if not data["items"] and data["status"] == "OK":
        data["status"] = "NO_LANGUAGE_MATCHES"
    (ROOT / "music_trends.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    daily = ROOT / "daily_scripts" / now.astimezone().strftime("%Y-%m-%d")
    daily.mkdir(parents=True, exist_ok=True)
    (daily / "music_trends.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Music trend scan: {data['status']} | {len(data['items'])} language-matched tracks")

if __name__ == "__main__":
    main()
