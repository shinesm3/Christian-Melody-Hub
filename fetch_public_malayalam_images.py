#!/usr/bin/env python3
"""Collect public Malayalam actress gallery images for private human review.

This is a discovery/review tool, not a rights-clearance tool. It does not bypass
logins, paywalls, CAPTCHAs, robots restrictions, or hotlink protections. Every
saved image is marked NOT_VERIFIED_FOR_REUSE in the CSV. Do not auto-publish.
"""
from __future__ import annotations
import csv, hashlib, os, re, time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "public_image_review" / "malayalam"
OUT.mkdir(parents=True, exist_ok=True)
LIMIT = max(10, min(int(os.getenv("IMAGE_LIMIT", "100")), 100))
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; PopcornMollywoodReviewBot/1.0; +https://github.com/shinesm3/popcorn-mollywood)"}
SOURCES = [
    ("Kollywood Zone", "https://www.kollywoodzone.com/boxoffice/category/malayalam-actress/"),
    ("Filmibeat Malayalam", "https://www.filmibeat.com/photos/malayalam-actress-photos.html"),
    ("Manorama Online", "https://www.manoramaonline.com/movies/movie-news/2025/10/31/saniya-iyappan-glamorous-photos.html"),
    ("Onmanorama", "https://www.onmanorama.com/entertainment/entertainment-news/2023/06/19/meera-jasmine-actress-glamorous-photos-social-media.amp.html"),
]
KEYWORDS = re.compile(r"(actress|malayalam|kerala|glam|photo|photoshoot|fashion|saniya|meera|sam yuktha|sam y uktha|malavika|honey rose|anupama|nazriya|swasika|aishwarya|mamitha|anarkali|nikhila)", re.I)
SKIP = re.compile(r"(logo|icon|sprite|avatar|placeholder|banner-ad|advertisement)", re.I)
session = requests.Session()
session.headers.update(HEADERS)

def get(url):
    try:
        r = session.get(url, timeout=25)
        if r.status_code in (401, 403, 429):
            print(f"[blocked] {r.status_code} {url}")
            return None
        r.raise_for_status()
        return r
    except Exception as e:
        print(f"[skip] {url}: {e}")
        return None

def candidates_from_page(source, page_url, html):
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for img in soup.find_all("img"):
        alt = img.get("alt", "")
        src = (img.get("data-src") or img.get("data-lazy-src") or img.get("src") or "").strip()
        srcset = img.get("data-srcset") or img.get("srcset")
        if srcset:
            entries = [x.strip().split()[0] for x in srcset.split(",") if x.strip()]
            if entries:
                src = entries[-1]
        if not src or src.startswith("data:") or SKIP.search(src + " " + alt):
            continue
        full = urljoin(page_url, src)
        if urlparse(full).scheme not in ("http", "https"):
            continue
        # Ignore tiny tracking pixels when dimensions are declared.
        try:
            w, h = int(img.get("width", 0)), int(img.get("height", 0))
            if (w and w < 240) or (h and h < 240):
                continue
        except ValueError:
            pass
        context = " ".join([alt, img.get("title", ""), page_url])
        if not KEYWORDS.search(context):
            continue
        found.append((source, page_url, full, alt))
    return found

def main():
    seen = set()
    rows = []
    for source, page_url in SOURCES:
        if len(rows) >= LIMIT:
            break
        resp = get(page_url)
        if not resp:
            continue
        candidates = candidates_from_page(source, resp.url, resp.text)
        # Also inspect linked gallery/article pages from the same source domain.
        soup = BeautifulSoup(resp.text, "html.parser")
        base_host = urlparse(resp.url).netloc
        links = []
        for a in soup.find_all("a", href=True):
            href = urljoin(resp.url, a["href"])
            if urlparse(href).netloc == base_host and KEYWORDS.search(a.get_text(" ", strip=True) + " " + href):
                if href not in links and href != resp.url:
                    links.append(href)
        for link in links[:12]:
            if len(candidates) >= LIMIT * 3:
                break
            time.sleep(1)
            linked = get(link)
            if linked:
                candidates.extend(candidates_from_page(source, linked.url, linked.text))
        for src_name, source_page, image_url, alt in candidates:
            if len(rows) >= LIMIT:
                break
            if image_url in seen:
                continue
            seen.add(image_url)
            ext = Path(urlparse(image_url).path).suffix.lower()
            if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                ext = ".jpg"
            digest = hashlib.sha256(image_url.encode()).hexdigest()[:10]
            filename = f"{len(rows)+1:03d}_{src_name.lower().replace(' ','_')}_{digest}{ext}"
            img = get(image_url)
            if not img or not img.headers.get("Content-Type", "").lower().startswith("image/"):
                continue
            if len(img.content) < 12_000:
                continue
            (OUT / filename).write_bytes(img.content)
            rows.append({
                "filename": filename,
                "source_name": src_name,
                "source_page": source_page,
                "image_url": image_url,
                "alt_text": alt,
                "rights_status": "NOT_VERIFIED_FOR_REUSE",
                "review_note": "Publicly accessible image only; obtain permission/check licence and personality rights before reposting.",
            })
            print(f"[saved] {len(rows)}/{LIMIT} {filename}")
            time.sleep(1)
    csv_path = OUT / "image_sources.csv"
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    (OUT / "README.txt").write_text(
        "Images gathered from public gallery/article pages for private review only.\n"
        "This tool does not verify copyright, licence, consent, or personality/publicity rights.\n"
        "Do not repost or publish unless you have confirmed permission or a suitable licence.\n"
        "The tool does not bypass logins, paywalls, CAPTCHAs, robots restrictions, or hotlink protections.\n",
        encoding="utf-8"
    )
    print(f"COMPLETE: {len(rows)} images saved. Requested limit: {LIMIT}.")
    if not rows:
        raise SystemExit("No images were collected. Some sites may block automated requests.")

if __name__ == "__main__":
    main()
