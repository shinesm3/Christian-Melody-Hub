"""Automatically add new Kerala church records to cmh/kerala_churches.json when the unused list runs low.

  python cmh/church_catalogue_refill.py                  # keep at least 5 unused churches, add up to 10 per run
  python cmh/church_catalogue_refill.py --min-unused 8 --add 12
  python cmh/church_catalogue_refill.py --dry-run         # show what would be added

Source of churches: the English Wikipedia category tree "Churches in Kerala" (and "Cathedrals in Kerala").
For each article the script keeps:
  * only plain factual sentences from the article text (no legend / "believed" / "said to" sentences),
  * only photographs that exist on Wikimedia Commons, have an allowed licence (church_photo.allowed_license),
    are at least 1200 px, and are the article's lead image or carry the church's name in the file name,
so every record has real, exact-church, licensed photos. A church with fewer than 5 usable facts or no usable
photo is skipped. Records are marked "auto": true and "approved": true; set "approved": false to block one.
Never fails the daily run by itself (the workflow runs it with continue-on-error).
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import church_photo as cp  # noqa: E402

BANK = HERE / "kerala_churches.json"
STATE = HERE / "kerala_church_state.json"
WIKI_API = "https://en.wikipedia.org/w/api.php"
ROOT_CATEGORIES = ["Category:Churches in Kerala", "Category:Cathedrals in Kerala"]
MAX_DEPTH = 3
MAX_CANDIDATES_CHECKED = 400      # the whole category (about 220 pages); a lower cap re-checked the same A-R pages daily

CHURCH_TITLE = re.compile(r"\b(church|basilica|cathedral|chapel|[a-z]*pally|[a-z]*palli)\b", re.I)
BAD_TITLE = re.compile(r"\b(eparchy|archeparchy|exarchate|metropolitan archbishop|churches|pentecostalism|seminary|temple|mosque|masjid|school|college|hospital|university|seminary|diocese|archdiocese|"
                       r"list of|cemetery|monastery|convent|ashram|institute|bank|hotel|church of south india|"
                       r"church of england|association|society|synod|congregation)\b", re.I)
LEGEND = re.compile(r"\b(legend|legends|believed|said to|reportedly|allegedly|according to tradition|traditionally|"
                    r"myth|miracle|miraculous|apostle|st\. thomas the apostle|folklore|rumou?r|claimed)\b", re.I)
BAD_IMAGE = re.compile(r"(logo|flag|map|icon|symbol|seal|coat[_ ]of|emblem|signature|commons-|wikidata|"
                       r"question[_ ]book|ambox|stub|portrait|bishop|priest|cardinal|poster|banner)", re.I)
GENERIC_WORDS = {"church", "chapel", "saint", "basilica", "cathedral", "kerala", "kochi", "cochin", "india", "the",
                 "mary", "marys", "jacobite", "orthodox", "syrian", "catholic", "forane", "malankara", "malabar",
                 "christ", "king", "holy", "lady", "our", "and", "jpg", "jpeg", "png", "file"}


def get_json(url, **params):
    return cp._get(url, params=params).json()


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower().replace("'", "")).strip("-")
    return s[:70].strip("-")


def name_key(text):
    return re.sub(r"[^a-z0-9]", "", re.sub(r",.*$", "", re.sub(r"\(.*?\)", "", text.lower())))


_NOISE = {"church", "of", "the", "saint", "st", "mar", "basilica", "cathedral", "chapel", "and", "our", "lady", "forane", "parish"}


def token_key(text):
    """Order-free name tokens, so 'Church of Saint Francis' and 'St. Francis Church' match."""
    t = re.sub(r",.*$", "", re.sub(r"\(.*?\)", "", text.lower()))
    t = t.replace("saint", "st")
    return frozenset(w for w in re.findall(r"[a-z]+", t) if w not in _NOISE)


def town_words(text):
    """Town words after the comma of a title: 'St. Antony's Church, Kodanad' -> {'kodanad'}."""
    after = re.sub(r"\(.*?\)", "", text).partition(",")[2].lower()
    return {w for w in re.findall(r"[a-z]{3,}", after)} - {"kerala", "india", "district"}


def already_listed(title, churches):
    """True when this article is a church we already have. Same name in a DIFFERENT town is a different church."""
    url = ("https://en.wikipedia.org/wiki/" + title.replace(" ", "_")).lower()
    tokens, town = token_key(title), town_words(title)
    for c in churches:
        for src in c.get("sources", []):
            if src.get("url", "").lower() == url:
                return True
        names = [c["name"]] + [x["title"].replace("Wikipedia - ", "") for x in c.get("sources", []) if x.get("title", "").startswith("Wikipedia - ")]
        if not any(name_key(title) == name_key(n) or (tokens and tokens == token_key(n)) for n in names):
            continue
        other = set().union(*(town_words(n) for n in names))
        if not c.get("auto"):
            other |= town_words("," + c.get("location", ""))
        if not town or not other or town & other:
            return True
    return False


def unused_count(bank, state):
    used = set(state.get("uploaded_church_ids", []))
    n = 0
    for c in bank["churches"]:
        if c["id"] in used or c.get("approved", True) is False:
            continue
        if c.get("photos") or cp.saved_photos(c):
            n += 1
    return n


def category_pages(root):
    """Breadth-first walk of a category tree; yields (page title, category name it was found in)."""
    seen_cats, queue, out, seen_pages = set(), [(root, 0)], [], set()
    while queue:
        cat, depth = queue.pop(0)
        if cat in seen_cats:
            continue
        seen_cats.add(cat)
        cont = {}
        while True:
            data = get_json(WIKI_API, action="query", format="json", list="categorymembers", cmtitle=cat,
                            cmlimit=500, cmtype="page|subcat", **cont)
            for m in data.get("query", {}).get("categorymembers", []):
                if m["ns"] == 14 and depth < MAX_DEPTH:
                    queue.append((m["title"], depth + 1))
                elif m["ns"] == 0 and m["title"] not in seen_pages:
                    seen_pages.add(m["title"])
                    out.append((m["title"], cat))
            if "continue" in data:
                cont = data["continue"]
            else:
                break
    return out


def place_from_category(cat):
    m = re.match(r"Category:Churches in (.+?)(?: district)?$", cat)
    return m.group(1).strip() if m else "Kerala"


def clean_facts(extract, limit=10):
    text = re.sub(r"\[\d+\]|\[citation needed\]", "", extract or "")
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", re.sub(r"\s+", " ", text))
    facts, seen = [], set()
    for s in sentences:
        s = s.strip()
        if s in seen:
            continue
        seen.add(s)
        if not (40 <= len(s) <= 320) or LEGEND.search(s) or re.search(r"[^\x00-\u024f\u2010-\u2027\u20b9]", s):
            continue
        facts.append(s)
        if len(facts) >= limit:
            break
    return facts


def title_tokens(title):
    words = re.findall(r"[a-z]{4,}", re.sub(r"\(.*?\)", "", title.lower()))
    return [w for w in words if w not in GENERIC_WORDS]


COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
SKIP_SUBCAT = re.compile(r"(interior|inside|altar|statue|painting|grave|cemetery|tomb|procession|feast|people|"
                         r"festival|perunnal|school|college|convent|logo|map)", re.I)


def commons_category(page):
    """The church's own Commons category, from its Wikidata item (P373). None when there is none."""
    qid = (page.get("pageprops") or {}).get("wikibase_item")
    if not qid:
        return None
    try:
        data = get_json(WIKIDATA_API, action="wbgetclaims", format="json", entity=qid, property="P373")
        for claim in data.get("claims", {}).get("P373", []):
            value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
            if isinstance(value, str) and value.strip():
                return value.strip()
    except Exception as exc:
        print(f"  Wikidata lookup failed for {qid}: {exc}", flush=True)
    return None


def category_files(category, limit=150):
    """Photo files in a Commons category and in its building-related subcategories (one level down)."""
    files, subcats = [], []
    cont = {}
    while len(files) < limit:
        data = get_json(COMMONS_API, action="query", format="json", list="categorymembers",
                        cmtitle="Category:" + category, cmtype="file|subcat", cmlimit=200, **cont)
        for m in data.get("query", {}).get("categorymembers", []):
            if m.get("ns") == 6:
                files.append(m["title"])
            elif m.get("ns") == 14 and not SKIP_SUBCAT.search(m["title"]):
                subcats.append(m["title"])
        if "continue" not in data:
            break
        cont = data["continue"]
    for sub in subcats[:3]:
        if len(files) >= limit:
            break
        data = get_json(COMMONS_API, action="query", format="json", list="categorymembers",
                        cmtitle=sub, cmtype="file", cmlimit=100)
        files += [m["title"] for m in data.get("query", {}).get("categorymembers", []) if m.get("ns") == 6]
    return files[:limit]


def batch_info(names):
    """Size, type and licence for up to 50 Commons files per request: {title: {width, height, mime, license}}."""
    out = {}
    for i in range(0, len(names), 50):
        chunk = names[i:i + 50]
        data = get_json(COMMONS_API, action="query", format="json", titles="|".join(chunk), prop="imageinfo",
                        iiprop="size|mime|extmetadata", iiextmetadatafilter="LicenseShortName")
        query = data.get("query", {})
        renamed = {n["to"]: n["from"] for n in query.get("normalized", [])}
        for pg in query.get("pages", {}).values():
            if not pg.get("imageinfo"):
                continue
            info = pg["imageinfo"][0]
            title = renamed.get(pg["title"], pg["title"])
            out[title] = {"width": info.get("width", 0), "height": info.get("height", 0),
                          "mime": info.get("mime", ""),
                          "license": info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")}
    return out


def usable_photo_name(name):
    low = name.lower()
    return low.endswith((".jpg", ".jpeg", ".png")) and not BAD_IMAGE.search(low) and not cp.NOT_BUILDING_NAME.search(name)


def pick_photos(page, title, want=4):
    """Commons photos for this article.

    First the article's lead image and its images whose file name carries the church's own name; then, when that
    gives too few licence-allowed photos, the files in the church's own Commons category (linked from its
    Wikidata item), so a church whose article only shows a share-alike photo can still get an allowed one.
    Every file must be a JPEG/PNG, at least MIN_LONG_SIDE px, with an allowed licence (cp.allowed_license).
    """
    tokens = title_tokens(title)
    names = []
    lead = page.get("pageimage")
    if lead:
        names.append("File:" + lead.replace("_", " "))
    for im in page.get("images", []):
        t = im["title"]
        if t in names or not usable_photo_name(t):
            continue
        if tokens and any(tok in t.lower() for tok in tokens):
            names.append(t)
    names = names[:14]

    def check(candidates):
        good = []
        try:
            infos = batch_info(candidates)
        except Exception as exc:
            print(f"  Commons lookup failed: {exc}", flush=True)
            return good
        for name in candidates:
            info = infos.get(name)
            if not info or info["mime"] not in ("image/jpeg", "image/png"):
                continue
            if max(info["width"], info["height"]) < cp.MIN_LONG_SIDE or not cp.allowed_license(info["license"]):
                continue
            good.append({"commons": name})
            if len(good) >= want:
                break
        return good

    good = check(names) if names else []
    if len(good) >= 2:
        return good
    category = commons_category(page)
    if not category:
        return good
    try:
        extra = [f for f in category_files(category) if usable_photo_name(f) and f not in names]
    except Exception as exc:
        print(f"  Commons category {category} failed: {exc}", flush=True)
        return good
    # File names that carry the church's own name first; the category itself already means "this church".
    extra.sort(key=lambda f: 0 if tokens and any(tok in f.lower() for tok in tokens) else 1)
    more = check(extra[:100])
    if more:
        print(f"  {len(more)} allowed photo(s) found in Commons category '{category}'", flush=True)
    seen = {g["commons"] for g in good}
    good += [m for m in more if m["commons"] not in seen]
    return good[:want]


def build_record(title, cat, page, churches):
    full = re.sub(r"\s*\(.*?\)\s*$", "", title).strip()      # name with its town
    name = re.sub(r",.*$", "", full).strip()
    rid = slug(full)
    if not rid or any(c["id"] == rid for c in churches) or already_listed(title, churches):
        return None, "already in the list"
    if not CHURCH_TITLE.search(title):
        return None, "not a single church article"
    if BAD_TITLE.search(title) or not re.search(r"church|basilica|cathedral|chapel|pally", title + " " + (page.get("extract") or "")[:300], re.I):
        return None, "not a single church article"
    extract = page.get("extract") or ""
    if len(extract) < 700:
        return None, "article too short"
    facts = clean_facts(extract)
    if len(facts) < 5:
        return None, f"only {len(facts)} usable facts"
    church_words = re.compile(r"church|basilica|cathedral|chapel|parish|palli|diocese|altar|feast", re.I)
    if sum(1 for f in facts if church_words.search(f)) < 4 or not church_words.search(facts[0]):
        return None, "facts are not about the church itself"
    photos = pick_photos(page, name)
    if not photos:
        return None, "no licensed exact-church photo"
    district = place_from_category(cat)
    town = full.partition(",")[2].strip()
    return {
        "id": rid, "approved": True, "auto": True,
        "name": full, "location": town or district, "district": district,
        "tradition": "Kerala Christian heritage",
        "episode_angle": f"The history of {name}",
        "verified_facts": facts,
        "caution": "Collected automatically from Wikipedia. Use only the facts listed above; do not add dates, legends, "
                   "miracles, quotations or details that are not listed, and do not call it the oldest or biggest church.",
        "sources": [{"title": f"Wikipedia - {title}", "url": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")}],
        "photos": photos,
    }, "ok"


def fetch_page(title):
    data = get_json(WIKI_API, action="query", format="json", titles=title, prop="extracts|images|pageimages|pageprops",
                    explaintext=1, exsectionformat="plain", imlimit=60, piprop="name", ppprop="wikibase_item",
                    redirects=1)
    return next(iter(data["query"]["pages"].values()))


def wikipedia_title(church):
    for src in church.get("sources", []):
        url = src.get("url", "")
        if url.startswith("https://en.wikipedia.org/wiki/"):
            from urllib.parse import unquote
            return unquote(url.rsplit("/wiki/", 1)[1]).replace("_", " ")
    return None


def rescue_photos(bank, state, limit=10):
    """Give churches that have good facts but no allowed photo a second chance with their Commons category.

    Covers unused churches with no photo listed, and churches blocked earlier because every listed photo had a
    licence that is not allowed. Facts and other fields are left as they are. Returns the number rescued.
    """
    used = set(state.get("uploaded_church_ids", []))
    rescued = tried = 0
    for c in bank["churches"]:
        if tried >= limit:
            break
        if c["id"] in used or cp.saved_photos(c):
            continue
        blocked_for_photo = c.get("approved") is False and c.get("blocked_reason", "").startswith("No licensed photo usable")
        photoless = c.get("approved", True) is not False and not c.get("photos")
        if not (blocked_for_photo or photoless):
            continue
        title = wikipedia_title(c)
        if not title:
            continue
        tried += 1
        try:
            photos = pick_photos(fetch_page(title), re.sub(r",.*$", "", c["name"]))
        except Exception as exc:
            print(f"rescue {c['id']}: {exc}", flush=True)
            continue
        old = {p.get("commons") for p in c.get("photos", [])}
        new = [p for p in photos if p["commons"] not in old] if blocked_for_photo else photos
        if not new:
            print(f"rescue {c['id']}: no allowed photo found", flush=True)
            continue
        c["photos"] = new + [p for p in c.get("photos", []) if p.get("commons") not in {n["commons"] for n in new}]
        if blocked_for_photo:
            c["approved"] = True
            c.pop("blocked_reason", None)
        rescued += 1
        print(f"RESCUE {c['id']} | {len(new)} allowed photo(s)", flush=True)
    return rescued


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-unused", type=int, default=5)
    ap.add_argument("--add", type=int, default=10)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    bank = json.loads(BANK.read_text(encoding="utf-8"))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    unblocked = 0
    if cp.allowed_license("CC BY-SA 4.0"):       # share-alike photos were allowed later: give those churches back
        for c in bank["churches"]:
            why = c.get("blocked_reason", "")
            if c.get("approved") is False and why.startswith("No licensed photo usable") and "CC BY-SA" in why:
                c["approved"] = True
                c.pop("blocked_reason")
                unblocked += 1
                print(f"Unblocked (share-alike photos are allowed now): {c['id']}", flush=True)
        if unblocked and not args.dry_run:
            BANK.write_text(json.dumps(bank, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    have = unused_count(bank, state)
    print(f"Unused churches with photos: {have} (minimum wanted: {args.min_unused})", flush=True)
    if have >= args.min_unused:
        print("List is healthy; nothing to add.")
        return
    if rescue_photos(bank, state):
        if not args.dry_run:
            BANK.write_text(json.dumps(bank, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        have = unused_count(bank, state)
        print(f"Unused churches with photos after the photo rescue: {have}", flush=True)
        if have >= args.min_unused:
            print("List is healthy after the photo rescue; nothing more to add.")
            return

    candidates, seen = [], set()
    for root in ROOT_CATEGORIES:
        try:
            for title, cat in category_pages(root):
                if title not in seen:
                    seen.add(title)
                    candidates.append((title, cat))
        except Exception as exc:
            print(f"category {root} failed: {exc}", flush=True)
    print(f"{len(candidates)} candidate articles found.", flush=True)

    added, checked = [], 0
    for title, cat in sorted(candidates):
        if len(added) >= args.add or checked >= MAX_CANDIDATES_CHECKED:
            break
        if already_listed(title, bank["churches"] + added):
            continue
        checked += 1
        try:
            record, why = build_record(title, cat, fetch_page(title), bank["churches"] + added)
        except Exception as exc:
            print(f"skip {title}: {exc}", flush=True)
            continue
        if record is None:
            print(f"skip {title}: {why}", flush=True)
            continue
        print(f"ADD  {record['id']} | {len(record['verified_facts'])} facts | {len(record['photos'])} photo(s)", flush=True)
        added.append(record)

    if not added:
        print("No new churches qualified in this run.")
        return
    if args.dry_run:
        print(f"DRY RUN: would add {len(added)} church(es).")
        return
    bank["churches"].extend(added)
    BANK.write_text(json.dumps(bank, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Added {len(added)} church(es). Unused now: {unused_count(bank, state)}", flush=True)


if __name__ == "__main__":
    main()
