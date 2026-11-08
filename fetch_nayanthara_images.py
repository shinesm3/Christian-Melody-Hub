#!/usr/bin/env python3
"""Collect Nayanthara gallery images for human review.

This workflow discovers and downloads publicly accessible image files only.
It does not bypass logins, paywalls, CAPTCHAs, robots restrictions, hotlink
protections, or other access controls. Public visibility is not reuse permission.
Nothing collected here is automatically published to Instagram.
"""
from __future__ import annotations
import csv, hashlib, os, re, time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "public_image_review" / "nayanthara"
OUT.mkdir(parents=True, exist_ok=True)
LIMIT = max(10, min(int(os.getenv("IMAGE_LIMIT", "100")), 100))
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; PopcornMollywoodReviewBot/1.0; +https://github.com/shinesm3/popcorn-mollywood)"}
SOURCES = [
    ("Kollywood Zone", "https://www.kollywoodzone.com/boxoffice/nayanthara/"),
    ("Filmibeat", "https://www.filmibeat.com/celebs/nayantara-nayanthara/photos.html"),
    ("Behindwoods Malayalam", "https://www.behindwoods.com/malayalam-actress/nayanthara/nayanthara-photos-pictures-stills-339.html"),
    ("Times of India", "https://photogallery.indiatimes.com/celebs/tamil/nayanthara/portfoliolist/25056242.cms"),
    ("Nowrunning", "https://www.nowrunning.com/celebrity/68/nayanthara/gallery.htm"),
]
KEYWORDS = re.compile(r"(nayanthara|nayantara|nayan|lady.superstar)", re.I)
SKIP = re.compile(r"(logo|icon|sprite|avatar|placeholder|banner-ad|advertisement|tracking)", re.I)
session = requests.Session()
session.headers.update(HEADERS)

def get(url):
    try:
        r = session.get(url, timeout=25)
        if r.status_code in (401, 403, 429):
            print(f"[blocked] HTTP {r.status_code}: {url}")
            return None
        r.raise_for_status()
        return r
    except Exception as e:
        print(f"[skip] {url}: {e}")
        return None

def image_candidates(source, page_url, html):
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for img in soup.find_all("img"):
        alt = img.get("alt", "")
        src = (img.get("data-src") or img.get("data-lazy-src") or
               img.get("data-original") or img.get("src") or "").strip()
        srcset = img.get("data-srcset") or img.get("srcset")
        if srcset:
            options = [x.strip().split()[0] for x in srcset.split(",") if x.strip()]
            if options:
                src = options[-1]
        if not src or src.startswith("data:") or SKIP.search(src + " " + alt):
            continue
        full = urljoin(page_url, src)
        if urlparse(full).scheme not in ("http", "https"):
            continue
        try:
            width, height = int(img.get("width", 0)), int(img.get("height", 0))
            if (width and width < 220) or (height and height < 220):
                continue
        except ValueError:
            pass
        # Source pages are Nayanthara-specific; retain images with relevant alt/title,
        # or images embedded in the known Nayanthara gallery pages.
        context = " ".join([alt, img.get("title", ""), page_url])
        if KEYWORDS.search(context):
            found.append((source, page_url, full, alt))
    return found

def main():
    seen, rows = set(), []
    for source, start_url in SOURCES:
        if len(rows) >= LIMIT:
            break
        response = get(start_url)
        if not response:
            continue
        soup = BeautifulSoup(response.text, "html.parser")
        candidates = image_candidates(source, response.url, response.text)
        host = urlparse(response.url).netloc
        links = []
        for a in soup.find_all("a", href=True):
            href = urljoin(response.url, a["href"])
            context = a.get_text(" ", strip=True) + " " + href
            if urlparse(href).netloc == host and KEYWORDS.search(context):
                if href != response.url and href not in links:
                    links.append(href)
        # Follow only same-site Nayanthara-labelled gallery links.
        for link in links[:20]:
            if len(candidates) >= LIMIT * 3:
                break
            time.sleep(1)
            page = get(link)
            if page:
                candidates.extend(image_candidates(source, page.url, page.text))
        for src_name, source_page, image_url, alt in candidates:
            if len(rows) >= LIMIT:
                break
            if image_url in seen:
                continue
            seen.add(image_url)
            ext = Path(urlparse(image_url).path).suffix.lower()
            if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                ext = ".jpg"
            key = hashlib.sha256(image_url.encode()).hexdigest()[:10]
            filename = f"{len(rows)+1:03d}_{src_name.lower().replace(' ','_')}_{key}{ext}"
            img = get(image_url)
            if not img or not img.headers.get("Content-Type", "").lower().startswith("image/"):
                continue
            if len(img.content) < 10_000:
                continue
            (OUT / filename).write_bytes(img.content)
            rows.append({
                "filename": filename,
                "actress": "Nayanthara",
                "source_name": src_name,
                "source_page": source_page,
                "image_url": image_url,
                "alt_text": alt,
                "rights_status": "NOT_VERIFIED_FOR_REUSE",
                "review_note": "For review only. Confirm permission/licence and applicable image/personality rights before reposting.",
            })
            print(f"[saved] {len(rows)}/{LIMIT}: {filename}")
            time.sleep(0.8)
    if rows:
        with (OUT / "image_sources.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (OUT / "README.txt").write_text(
        "Nayanthara gallery images gathered for private review only.\n"
        "Search results may include duplicates, low-resolution files, or irrelevant images.\n"
        "This workflow does not verify copyright, licensing, consent, or publicity rights.\n"
        "Do not repost unless you have confirmed permission or a suitable licence.\n"
        "No images are automatically published to Instagram.\n",
        encoding="utf-8"
    )
    print(f"COMPLETE: {len(rows)} image files collected; target was {LIMIT}.")
    if not rows:
        raise SystemExit("No images collected. Sites may block automated requests or use dynamic galleries.")

if __name__ == "__main__":
    main()
