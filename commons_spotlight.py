#!/usr/bin/env python3
"""Build a licensed-photo spotlight package for Malayalam and Tamil actresses."""
from __future__ import annotations
import hashlib, json, re, time
from pathlib import Path
from urllib.parse import quote
import requests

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
HEADERS = {
    "User-Agent": "PopcornMollywoodBot/1.1 (https://github.com/shinesm3/popcorn-mollywood)"
}
CACHE = ROOT / "commons_search_cache.json"
ROTATION = ROOT / "actress_rotation.json"
CACHE_TTL = 24 * 60 * 60
MIN_PHOTOS = 1
MAX_ACTRESSES_PER_RUN = 10

def polite_get(url, **kwargs):
    """GET with an identifying User-Agent, bounded 429 retries and pacing."""
    for attempt in range(5):
        try:
            response = requests.get(url, headers=HEADERS, timeout=45, **kwargs)
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(min(2 ** attempt, 30))
            continue
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            try:
                wait = int(retry_after)
            except (TypeError, ValueError):
                wait = 10 * (attempt + 1)
            time.sleep(min(max(wait, 1), 60))
            continue
        response.raise_for_status()
        time.sleep(1.5)
        return response
    return None

def load_cache():
    if not CACHE.exists():
        return {}
    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))
        now = time.time()
        return {key: item for key, item in data.items()
                if now - float(item.get("cached_at", 0)) < CACHE_TTL}
    except (OSError, ValueError, TypeError):
        return {}

def save_cache(cache):
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

ALLOWED = {"cc0 1.0", "cc by 4.0", "cc by-sa 4.0", "public domain"}

def load_history():
    if not HISTORY.exists():
        return {"used_photo_hashes": [], "publications": []}
    data = json.loads(HISTORY.read_text(encoding="utf-8"))
    data.setdefault("used_photo_hashes", [])
    data.setdefault("publications", [])
    return data

def wiki_facts(name):
    """Resolve a Wikipedia page by search title, then use its summary."""
    search_url = "https://en.wikipedia.org/w/api.php"
    response = polite_get(search_url, params={
        "action": "query", "list": "search", "srsearch": name,
        "srlimit": 5, "format": "json",
    })
    if response is None:
        return None
    hits = response.json().get("query", {}).get("search", [])
    if not hits:
        return None
    # Prefer the closest title match; API search ranks the best title first.
    title = hits[0].get("title")
    if not title:
        return None
    url = WIKI + quote(title.replace(" ", "_"), safe="")
    summary = polite_get(url)
    if summary is None:
        return None
    data = summary.json()
    extract = re.sub(r"\s+", " ", data.get("extract", "")).strip()
    sentences = re.split(r"(?<=[.!?])\s+", extract)
    facts = [sentence.strip() for sentence in sentences if len(sentence.strip()) > 25][:3]
    if len(facts) < 2:
        return None
    return {
        "facts": facts,
        "source_url": data.get("content_urls", {}).get("desktop", {}).get("page", url),
    }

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
    """Use only the subject's Wikipedia lead image and own Commons category."""
    wiki = polite_get("https://en.wikipedia.org/w/api.php", params={
        "action": "query", "prop": "pageimages", "piprop": "name",
        "titles": name, "redirects": 1, "format": "json",
    })
    if wiki is None:
        return []
    lead = next(iter(wiki.json().get("query", {}).get("pages", {}).values()), {}).get("pageimage")

    category = polite_get(API, params={
        "action": "query", "list": "categorymembers",
        "cmtitle": f"Category:{name}", "cmtype": "file",
        "cmlimit": 30, "format": "json",
    })
    if category is None:
        return []
    titles = [f"File:{lead}"] if lead else []
    titles.extend(item["title"] for item in category.json().get("query", {}).get("categorymembers", []))
    titles = list(dict.fromkeys(titles))[:40]
    if not titles:
        print(f"[skip] No Wikipedia lead image or files in Category:{name}.")
        return []

    response = polite_get(API, params={
        "action": "query", "format": "json", "titles": "|".join(titles),
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1600,
    })
    if response is None:
        return []

    accepted = []
    seen_titles = set()
    seen_hashes = set()

    def normalized_photo_title(title):
        title = re.sub(r"\.(jpg|jpeg|png)$", "", title.rsplit(":", 1)[-1], flags=re.I)
        title = title.replace("_", " ").casefold()
        title = re.sub(r"\s*\(?\s*(cropped|crop|edit|edited)\s*\)?", "", title)
        return re.sub(r"[^a-z0-9]+", " ", title).strip()

    for page in response.json().get("query", {}).get("pages", {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        lic = license_info(meta)
        image_url = info.get("thumburl") or info.get("url")
        original_url = info.get("url", "")
        page_url = info.get("descriptionurl", "")
        if not lic or not image_url or not original_url or not page_url:
            continue
        if not original_url.lower().split("?", 1)[0].endswith((".jpg", ".jpeg", ".png")):
            continue
        title_key = normalized_photo_title(page.get("title", ""))
        if not title_key or title_key in seen_titles:
            continue
        try:
            image = polite_get(image_url)
            if image is None or len(image.content) < 12000:
                continue
        except requests.RequestException:
            continue
        digest = hashlib.sha256(image.content).hexdigest()
        if digest in used or digest in seen_hashes:
            continue
        seen_titles.add(title_key)
        seen_hashes.add(digest)
        accepted.append({
            "bytes": image.content, "sha256": digest, "file_page_url": page_url,
            "author": lic[2], "license": lic[0], "license_url": lic[1],
            "title": page.get("title", ""),
        })
    return accepted[:3]

def main():
    QUEUE.mkdir(parents=True, exist_ok=True)
    history = load_history()
    used = set(history["used_photo_hashes"])
    try:
        rotation = json.loads(ROTATION.read_text(encoding="utf-8"))
        start = int(rotation.get("next_index", 0)) % len(ACTRESSES)
    except (OSError, ValueError, TypeError):
        start = len(history["publications"]) % len(ACTRESSES)
    chosen = None
    tried = 0
    for offset in range(len(ACTRESSES)):
        if tried >= MAX_ACTRESSES_PER_RUN:
            break
        name = ACTRESSES[(start + offset) % len(ACTRESSES)]
        tried += 1
        ROTATION.write_text(json.dumps({"next_index": (start + tried) % len(ACTRESSES)}, indent=2), encoding="utf-8")
        try:
            facts = wiki_facts(name)
            if not facts:
                print(f"[skip] No usable Wikipedia summary for {name}.")
                continue
            photos = commons_candidates(name, used)
            if len(photos) < MIN_PHOTOS:
                print(f"[skip] Only {len(photos)} new licensed Commons photo(s) for {name}; need {MIN_PHOTOS}.")
                continue
            chosen = (name, facts, photos)
            break
        except requests.RequestException as exc:
            print(f"[skip] {name}: {exc}")
            if isinstance(exc, requests.HTTPError) and exc.response is not None and exc.response.status_code == 429:
                print("[rate-limit] Stopping this run; cached results and retry pacing will help on the next run.")
                break
            continue
    if not chosen:
        print(f"No actress qualified after checking {tried} name(s); nothing will be published.")
        manifest = {"items": [], "media_source": "Wikimedia Commons licensed photographs",
                    "review_status": "NO_ELIGIBLE_SPOTLIGHT", "publication_enabled": False}
        (QUEUE / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        (QUEUE / "no_eligible_spotlight.txt").write_text(
            "No actress had at least one new photo with accepted licence and author metadata. No Reel was created.\\n",
            encoding="utf-8")
        return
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
    print("[done] Malayalam/Tamil rotation enabled. One or more photos and at least two sourced facts are required. Only accepted licences with author and licence URL are used.")

if __name__ == "__main__":
    main()
