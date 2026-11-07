#!/usr/bin/env python3
"""Fetch a small number of licensed Pixabay stock clips for the private Reel review queue.

Pixabay API results are cached for 24 hours. The script downloads selected clips
to the matching instagram_assets/reel_NN folder; it never publishes them.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "review_queue"
ASSETS = ROOT / "instagram_assets"
CACHE_FILE = ROOT / "pixabay_cache.json"
API_URL = "https://pixabay.com/api/videos/"
CACHE_SECONDS = 24 * 60 * 60
MAX_DOWNLOADS_PER_REEL = 3
TIMEOUT = 45
HEADERS = {"User-Agent": "PopcornMollywood-ReelReview/1.0"}

# Search terms are broad stock-footage themes, not searches for real actresses.
SEARCH_TERMS = [
    "fashion runway woman",
    "woman fashion portrait",
    "woman dancing",
    "saree fashion",
    "fashion model walking",
    "kerala beach fashion",
]

def load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

def save_cache(cache: dict) -> None:
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

def search_pixabay(query: str, api_key: str, cache: dict) -> list[dict]:
    key = re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_")
    entry = cache.get(key, {})
    if time.time() - float(entry.get("saved_at", 0)) < CACHE_SECONDS:
        print(f"[cache] Reusing Pixabay results for: {query}")
        return entry.get("hits", [])

    params = {
        "key": api_key,
        "q": query,
        "per_page": 20,
        "safesearch": "true",
        "order": "popular",
    }
    response = requests.get(API_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    hits = payload.get("hits", [])
    cache[key] = {"saved_at": time.time(), "hits": hits}
    save_cache(cache)
    print(f"[api] Pixabay returned {len(hits)} results for: {query}")
    return hits

def choose_download_url(hit: dict) -> str | None:
    videos = hit.get("videos", {})
    # Prefer HD, then the largest available rendition.
    for name in ("large", "medium", "small", "tiny"):
        item = videos.get(name) or {}
        url = item.get("url")
        if url:
            return url
    return None

def download_clip(url: str, destination: Path) -> bool:
    if destination.exists() and destination.stat().st_size > 100_000:
        return True
    with requests.get(url, headers=HEADERS, stream=True, timeout=TIMEOUT) as response:
        response.raise_for_status()
        total = 0
        with destination.open("wb") as output:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if chunk:
                    output.write(chunk)
                    total += len(chunk)
                    if total > 150 * 1024 * 1024:
                        raise RuntimeError("Clip exceeded the 150 MB safety limit.")
    if destination.stat().st_size < 100_000:
        destination.unlink(missing_ok=True)
        return False
    return True

def main() -> None:
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        print("[info] PIXABAY_API_KEY is not configured; skipping stock footage discovery.")
        return
    manifest_path = QUEUE / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit("Run instagram_review.py prepare first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cache = load_cache()
    downloaded_total = 0

    for index, brief in enumerate(manifest.get("items", []), 1):
        folder = ASSETS / f"reel_{index:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        existing = [p for p in folder.glob("pixabay_*.mp4") if p.stat().st_size > 100_000]
        if existing:
            print(f"[info] {folder.name} already has Pixabay clips; leaving them unchanged.")
            continue

        query = SEARCH_TERMS[(index - 1) % len(SEARCH_TERMS)]
        try:
            hits = search_pixabay(query, api_key, cache)
        except Exception as exc:
            print(f"[warning] Pixabay search failed for {query!r}: {exc}")
            continue

        seen = set()
        saved = 0
        for hit in hits:
            video_id = str(hit.get("id", ""))
            url = choose_download_url(hit)
            if not video_id or not url or video_id in seen:
                continue
            seen.add(video_id)
            destination = folder / f"pixabay_{video_id}.mp4"
            try:
                if download_clip(url, destination):
                    saved += 1
                    downloaded_total += 1
                    print(f"[ok] Downloaded Pixabay clip {video_id} to {destination.relative_to(ROOT)}")
            except Exception as exc:
                destination.unlink(missing_ok=True)
                print(f"[warning] Could not download Pixabay clip {video_id}: {exc}")
            if saved >= MAX_DOWNLOADS_PER_REEL:
                break

        brief["stock_source"] = "Pixabay"
        brief["stock_clip_count"] = saved
        brief["stock_notice"] = "Generic licensed stock footage; people shown are not identified as the named actress or as Malayali."
        print(f"[info] {folder.name}: downloaded {saved} clip(s).")

    manifest["pixabay_downloaded_clip_count"] = downloaded_total
    manifest["stock_media_note"] = "Pixabay stock footage is generic and does not depict or identify a specific actress. Review each clip and its licence before publishing."
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    save_cache(cache)
    print(f"[done] Downloaded {downloaded_total} new Pixabay clip(s). Nothing was published.")

if __name__ == "__main__":
    main()
