#!/usr/bin/env python3
"""Build a licensed-photo spotlight package for Malayalam and Tamil actresses."""
from __future__ import annotations
import hashlib, json, re, time
from pathlib import Path
from urllib.parse import quote
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "review_queue"
HISTORY = ROOT / "published.json"
API = "https://commons.wikimedia.org/w/api.php"
WIKI = "https://en.wikipedia.org/api/rest_v1/page/summary/"
ACTRESSES = [
    # Malayalam actresses
    "Manju Warrier", "Aishwarya Lekshmi", "Kalyani Priyadarshan",
    "Mamitha Baiju", "Anaswara Rajan", "Nayanthara",
    "Parvathy Thiruvothu", "Nazriya Nazim", "Anna Ben", "Keerthy Suresh",
    # Tamil actresses
    "Trisha Krishnan", "Sai Pallavi", "Samantha Ruth Prabhu",
    "Rashmika Mandanna", "Jyothika", "Tamannaah Bhatia",
    "Nivetha Pethuraj", "Priya Bhavani Shankar", "Aishwarya Rajesh",
]
HEADERS = {"User-Agent": "PopcornMollywoodSpotlight/1.1 (licensed editorial fan-page project; contact: GitHub repository owner)"}
SESSION = requests.Session()
RETRY = Retry(
    total=5, connect=5, read=5, status=5,
    backoff_factor=3,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=frozenset(["GET"]),
    respect_retry_after_header=True,
)
SESSION.mount("https://", HTTPAdapter(max_retries=RETRY))
ALLOWED = {"cc0 1.0", "cc by 4.0", "cc by-sa 4.0", "public domain"}

def load_history():
    if not HISTORY.exists():
        return {"used_photo_hashes": [], "publications": []}
    data = json.loads(HISTORY.read_text(encoding="utf-8"))
    data.setdefault("used_photo_hashes", [])
    data.setdefault("publications", [])
    return data

def wiki_facts(name):
    url = WIKI + quote(name.replace(" ", "_"), safe="")
    r = SESSION.get(url, headers=HEADERS, timeout=30)
    if r.status_code != 200:
        return None
    data = r.json()
    extract = re.sub(r"\s+", " ", data.get("extract", "")).strip()
    if len(extract) < 120:
        return None
    # Facts are verbatim factual sentences from the Wikipedia summary, not generated.
    sentences = re.split(r"(?<=[.!?])\s+", extract)
    facts = [s.strip() for s in sentences if len(s.strip()) > 25][:3]
    if len(facts) < 3:
        return None
    return {"facts": facts, "source_url": data.get("content_urls", {}).get("desktop", {}).get("page", url)}

def license_info(meta):
    value = (meta.get("LicenseShortName", {}).get("value") or "").strip()
    url = (meta.get("LicenseUrl", {}).get("value") or "").strip()
    author = (meta.get("Artist", {}).get("value") or meta.get("Credit", {}).get("value") or "").strip()
    author = re.sub(r"<[^>]+>", "", author)
    author = re.sub(r"\s+", " ", author).strip()
    if value.lower() not in ALLOWED or not author or not url:
        return None
    return value, url, author

def commons_candidates(name, used):
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f'filetype:bitmap "{name}"', "gsrnamespace": 6,
        "gsrlimit": 40, "prop": "imageinfo", "iiprop": "url|extmetadata",
        "iiurlwidth": 1600, "maxlag": 5,
    }
    time.sleep(2)  # Be polite to Commons while iterating through actress names.\n    r = SESSION.get(API, params=params, headers=HEADERS, timeout=45)
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", {})
    accepted = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        lic = license_info(meta)
        thumb = info.get("thumburl") or info.get("url")
        page_url = info.get("descriptionurl")
        if not lic or not thumb or not page_url:
            continue
        try:
            img = SESSION.get(thumb, headers=HEADERS, timeout=45)
            img.raise_for_status()
        except requests.RequestException:
            continue
        content = img.content
        if len(content) < 12000:
            continue
        digest = hashlib.sha256(content).hexdigest()
        if digest in used:
            continue
        accepted.append({
            "bytes": content, "sha256": digest, "file_page_url": page_url,
            "author": lic[2], "license": lic[0], "license_url": lic[1],
            "title": page.get("title", ""),
        })
        if len(accepted) == 5:
            break
    return accepted

def main():
    QUEUE.mkdir(parents=True, exist_ok=True)
    history = load_history()
    used = set(history["used_photo_hashes"])
    start = len(history["publications"]) % len(ACTRESSES)
    chosen = None
    for offset in range(len(ACTRESSES)):
        name = ACTRESSES[(start + offset) % len(ACTRESSES)]
        facts = wiki_facts(name)
        if not facts:
            print(f"[skip] No usable Wikipedia summary with three sourced sentences for {name}.")
            continue
        try:
            photos = commons_candidates(name, used)
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            if status == 429:
                print("[rate-limit] Wikimedia Commons is still rate-limiting after retries. Stopping safely; rerun later.")
                break
            print(f"[skip] Commons request failed for {name}: HTTP {status}.")
            continue
        except requests.RequestException as exc:
            print(f"[skip] Commons request failed for {name}: {exc}")
            continue
        if len(photos) < 3:
            print(f"[skip] Only {len(photos)} new licensed Commons photo(s) for {name}; need at least 3.")
            continue
        chosen = (name, facts, photos)
        break
    if not chosen:
        raise SystemExit("No eligible actress spotlight was prepared. This can happen when Commons has too few qualifying photos or rate-limits the workflow. Nothing will be published.")
    name, facts, photos = chosen
    photo_records = []
    for i, photo in enumerate(photos, 1):
        ext = ".jpg"
        path = QUEUE / f"commons_{i:02d}{ext}"
        path.write_bytes(photo["bytes"])
        photo_records.append({
            "file": path.name, "sha256": photo["sha256"],
            "file_page_url": photo["file_page_url"], "author": photo["author"],
            "license": photo["license"], "license_url": photo["license_url"],
            "title": photo["title"],
        })
    spotlight = {
        "actress": name, "facts": facts["facts"], "wikipedia_url": facts["source_url"],
        "photos": photo_records, "media_type": "WIKIMEDIA_COMMONS_LICENSED_SPOTLIGHT",
        "caption_ml": f"{name} | Mollywood Spotlight",
        "hashtags": ["#Mollywood", "#MalayalamCinema", "#" + re.sub(r"[^A-Za-z0-9]", "", name), "#UnofficialFanPage"],
        "disclosure": "Unofficial fan page.",
    }
    (QUEUE / "spotlight.json").write_text(json.dumps(spotlight, ensure_ascii=False, indent=2), encoding="utf-8")
    (QUEUE / "reel_01.json").write_text(json.dumps(spotlight, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {"items": [spotlight], "media_source": "Wikimedia Commons licensed photographs",
                "review_status": "LICENSE_METADATA_CHECKED", "publication_enabled": True}
    (QUEUE / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[ok] Prepared {name} spotlight with {len(photo_records)} licensed photos.")
    for p in photo_records:
        print(f"[credit] {p['author']} | {p['license']} | {p['file_page_url']}")
    print("[done] Malayalam/Tamil rotation enabled. Only exact CC0 1.0, CC BY 4.0, CC BY-SA 4.0 or Public domain labels with author and licence URL are accepted. Missing metadata blocks publishing.")

if __name__ == "__main__":
    main()
