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
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f'filetype:bitmap "{name}"', "gsrnamespace": 6,
        "gsrlimit": 40, "prop": "imageinfo", "iiprop": "url|extmetadata",
        "iiurlwidth": 1600, "maxlag": 5,
    }
    cache = load_cache()
    cache_key = name.casefold()
    cached = cache.get(cache_key)
    if cached:
        print(f"[cache] Using Commons search metadata for {name}.")
        pages = cached.get("pages", {})
    else:
        r = polite_get(API, params=params)
        if r is None:
            raise requests.HTTPError("Wikimedia Commons remained rate-limited after five attempts.")
        pages = r.json().get("query", {}).get("pages", {})
        cache[cache_key] = {"cached_at": time.time(), "pages": pages}
        save_cache(cache)

    accepted = []
    # Never treat the uploader/photographer's name as proof that the image
    # depicts the actress. Match the subject only against the file title and
    # descriptive metadata; author/credit fields are deliberately excluded.
    subject_terms = [part.casefold() for part in re.findall(r"[A-Za-z]+", name) if len(part) > 2]
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        lic = license_info(meta)
        thumb = info.get("thumburl") or info.get("url")
        page_url = info.get("descriptionurl")
        title_text = page.get("title", "")
        description = re.sub(r"<[^>]+>", " ", (meta.get("ImageDescription", {}).get("value") or ""))
        object_name = re.sub(r"<[^>]+>", " ", (meta.get("ObjectName", {}).get("value") or ""))
        subject_text = " ".join((title_text, description, object_name)).casefold()
        # Require the full first + last name, or the full public name phrase,
        # in subject metadata. A photographer named Jyothika must not qualify
        # a photo whose subject is an unrelated child named Elesha.
        normalized_subject = re.sub(r"[^a-z0-9]+", " ", subject_text).strip()
        normalized_name = re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()
        if not lic or not thumb or not page_url or normalized_name not in normalized_subject:
            continue
        try:
            img = polite_get(thumb)
            if img is None:
                continue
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
            "title": title_text,
        })
        if len(accepted) >= MIN_PHOTOS:
            break
    return accepted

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
