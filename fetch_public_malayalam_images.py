#!/usr/bin/env python3
"""Fetch publicly accessible Malayalam-actress image results from Wikimedia Commons for human review.

This downloader does not decide whether a file is reusable. It saves source and licence
metadata alongside every image. Do not auto-publish downloaded images without checking
the file's individual reuse terms and any personality/publicity rights that apply.
"""
from __future__ import annotations
import csv, hashlib, json, os, re, time
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "public_image_review" / "malayalam"
OUT.mkdir(parents=True, exist_ok=True)
API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "PopcornMollywoodImageReviewBot/1.0 (personal content curation; contact repository owner)"}
QUERIES = [
    '"Malayalam actress" glamour',
    '"Malayalam actress" portrait',
    '"Malayalam film actress" fashion',
    '"Kerala actress" portrait',
]
LIMIT = int(os.getenv("IMAGE_LIMIT", "20"))
LIMIT = max(5, min(LIMIT, 50))

def safe_name(s):
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("._")
    return (s[:100] or "image")

def main():
    session = requests.Session()
    session.headers.update(HEADERS)
    seen, rows = set(), []
    for query in QUERIES:
        if len(rows) >= LIMIT:
            break
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
            "gsrlimit": min(50, LIMIT * 2), "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1200,
        }
        response = session.get(API, params=params, timeout=45)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
        for page in pages.values():
            if len(rows) >= LIMIT:
                break
            info = (page.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if not url or url in seen:
                continue
            seen.add(url)
            ext = Path(urlparse(url).path).suffix.lower()
            if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                ext = ".jpg"
            title = page.get("title", "image").replace("File:", "")
            digest = hashlib.sha256(url.encode()).hexdigest()[:10]
            filename = f"{len(rows)+1:03d}_{safe_name(Path(title).stem)}_{digest}{ext}"
            target = OUT / filename
            try:
                img = session.get(url, timeout=90)
                img.raise_for_status()
                if len(img.content) < 10_000:
                    continue
                target.write_bytes(img.content)
            except Exception as exc:
                print(f"[skip] Download failed for {title}: {exc}")
                continue
            meta = info.get("extmetadata", {})
            def val(key):
                return re.sub(r"<[^>]+>", "", str(meta.get(key, {}).get("value", ""))).strip()
            rows.append({
                "filename": filename,
                "commons_title": page.get("title", ""),
                "description": val("ImageDescription"),
                "artist": val("Artist"),
                "credit": val("Credit"),
                "license_short_name": val("LicenseShortName"),
                "license_url": val("LicenseUrl"),
                "usage_terms": val("UsageTerms"),
                "source_page": "https://commons.wikimedia.org/wiki/" + page.get("title", "").replace(" ", "_"),
                "download_url": url,
                "search_query": query,
            })
            print(f"[ok] {len(rows)}/{LIMIT}: {filename}")
            time.sleep(0.25)
    csv_path = OUT / "image_sources.csv"
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    (OUT / "README.txt").write_text(
        "Downloaded public Wikimedia Commons search results for human review.\n"
        "Search relevance and identity are not guaranteed. Review each image and its source page.\n"
        "This workflow does not verify permission for Instagram reuse and does not publish images.\n",
        encoding="utf-8"
    )
    print(f"COMPLETE: downloaded {len(rows)} images to {OUT}")
    if not rows:
        raise SystemExit("No image results were downloaded.")

if __name__ == "__main__":
    main()
