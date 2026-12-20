"""Exact-church photographs for the Kerala Church Stories series.

Every church record lists real Commons photographs or permitted local photos.
Commons licences are checked (CC0, public domain, CC BY; CC BY-SA only when
ALLOW_SHAREALIKE=1). Saved photos are preferred so GitHub runs do not depend
on Wikimedia availability. No drawing fallback.
"""
import html
import json
import os
import re
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

W, H = 1080, 1920
HERE = Path(__file__).resolve().parent
LOCAL_DIR = HERE / "church_photos"
CACHE = Path(os.getenv("CHURCH_PHOTO_CACHE", HERE.parent / "work_kerala_church" / "photos"))
API = "https://commons.wikimedia.org/w/api.php"
UA = os.getenv("CMH_USER_AGENT", "ChristianMelodyHub-ChurchStories/1.0 (https://www.youtube.com/@ChristianMelodyHubMusic; church history videos) python-requests")
MIN_LONG_SIDE = 1200


def allowed_license(name, allow_sa=None):
    if allow_sa is None:
        allow_sa = os.getenv("ALLOW_SHAREALIKE", "0") == "1"
    s = (name or "").strip().lower().replace("_", " ")
    if not s:
        return False
    if s in ("cc0", "cc0 1.0", "public domain", "pd", "no restrictions") or s.startswith(("cc0", "pd ", "public domain")):
        return True
    if s.startswith("cc by"):
        if re.search(r"\b(nc|nd)\b|-nc|-nd", s):
            return False
        if "sa" in re.split(r"[\s\-]+", s):
            return allow_sa
        return True
    return False


def strip_html(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def _get(url, attempts=5, **kwargs):
    response = None
    for attempt in range(attempts):
        response = requests.get(url, headers={"User-Agent": UA}, timeout=90, **kwargs)
        if response.status_code in (429, 500, 502, 503, 504):
            wait = 10 * (attempt + 1)
            try:
                wait = min(120, max(wait, int(response.headers.get("Retry-After", 0))))
            except (ValueError, AttributeError):
                pass
            print(f"Wikimedia busy (HTTP {response.status_code}); waiting {wait}s (attempt {attempt + 1}/{attempts})", flush=True)
            time.sleep(wait)
            continue
        response.raise_for_status()
        return response
    response.raise_for_status()
    return response


def commons_info(title, width=1920):
    params = {"action": "query", "format": "json", "titles": title, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": width}
    data = _get(API, params=params).json()
    page = next(iter(data["query"]["pages"].values()))
    if "imageinfo" not in page:
        raise RuntimeError(f"Commons file not found: {title}")
    info = page["imageinfo"][0]
    meta = info.get("extmetadata", {})
    return {"title": title, "page": info.get("descriptionurl", ""),
            "url": info.get("thumburl") or info["url"], "original_url": info["url"],
            "width": info["width"], "height": info["height"], "mime": info.get("mime", ""),
            "license": meta.get("LicenseShortName", {}).get("value", ""),
            "author": strip_html(meta.get("Artist", {}).get("value", "")) or "Unknown author"}

NOT_BUILDING_NAME = re.compile(r"(graveyard|cemetery|tomb|grotto|plaque|inscription|board|notice|signboard|statue|"
                               r"painting|altar|interior|inside|ceiling|window|logo|map|portrait|procession|feast)", re.I)


def looks_like_church_building(path):
    """Ask Gemini (vision) whether the photo shows the church building. True when unsure or no key."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return True
    import base64
    try:
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        img.thumbnail((768, 768))
        from io import BytesIO
        buf = BytesIO()
        img.save(buf, "JPEG", quality=85)
        data = base64.b64encode(buf.getvalue()).decode()
        question = ("Does this photo mainly show the outside of a church building (facade, towers or the whole "
                    "church)? Answer only YES or NO. Plaques, text boards, graves, statues, interiors, people "
                    "and paintings are NO.")
        for model in os.getenv("GEMINI_MODELS", "gemini-2.5-flash,gemini-3.5-flash-lite").split(","):
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model.strip()}:generateContent",
                              params={"key": key}, timeout=60,
                              json={"contents": [{"parts": [{"text": question},
                                                            {"inline_data": {"mime_type": "image/jpeg", "data": data}}]}],
                                    "generationConfig": {"temperature": 0}})
            if r.ok:
                answer = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip().upper()
                print(f"Photo check {Path(path).name}: {answer[:10]}", flush=True)
                return not answer.startswith("NO")
    except Exception as exc:
        print(f"Photo check skipped ({exc})", flush=True)
    return True


def saved_photos(church):
    folder = LOCAL_DIR / church["id"]
    sidecar = folder / "credits.json"
    if not sidecar.is_file():
        return []
    items = json.loads(sidecar.read_text(encoding="utf-8"))
    photos = []
    for item in items:
        path = folder / item["file_name"]
        if path.is_file():
            photos.append({"path": path, "credit": item["credit"], "source": item["source"],
                           "license": item["license"], "author": item["author"], "file": item["file"]})
    return photos


STANDARD_WIDTHS = (1920, 1280, 960)


def download_commons(title, dest):
    from urllib.parse import quote
    errors = []
    base = commons_info(title, STANDARD_WIDTHS[0])
    for width in [w for w in STANDARD_WIDTHS if w < base["width"]]:
        try:
            info = commons_info(title, width)
            dest.write_bytes(_get(info["url"], attempts=3).content)
            return info
        except Exception as exc:
            errors.append(f"{width}px thumbnail: {exc}")
    name = title.split(":", 1)[-1].replace(" ", "_")
    for url in (f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(name)}?width=1280",
                f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(name)}"):
        try:
            dest.write_bytes(_get(url, attempts=3).content)
            return base
        except Exception as exc:
            errors.append(f"FilePath: {exc}")
    try:
        dest.write_bytes(_get(base["original_url"], attempts=2).content)
        return base
    except Exception as exc:
        errors.append(f"original: {exc}")
    raise RuntimeError("download refused: " + " | ".join(errors))


def save_to_repo(church, photos):
    import shutil
    folder = LOCAL_DIR / church["id"]
    folder.mkdir(parents=True, exist_ok=True)
    items = []
    for n, p in enumerate(photos, 1):
        name = f"photo_{n}.jpg"
        if Path(p["path"]).resolve() != (folder / name).resolve():
            shutil.copyfile(p["path"], folder / name)
        items.append({"file_name": name, "file": p["file"], "author": p["author"],
                      "license": p["license"], "source": p["source"], "credit": p["credit"]})
    (folder / "credits.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(items)} photo(s) in cmh/church_photos/{church['id']}", flush=True)


def resolve_photos(church, want=4, save=True):
    saved = saved_photos(church)
    if saved:
        print(f"Using {len(saved)} saved photo(s) from cmh/church_photos/{church['id']}", flush=True)
        return saved[:want]
    CACHE.mkdir(parents=True, exist_ok=True)
    folder = CACHE / church["id"]
    folder.mkdir(parents=True, exist_ok=True)
    photos, problems = [], []
    for n, entry in enumerate(church.get("photos", [])):
        try:
            if "commons" in entry:
                if NOT_BUILDING_NAME.search(entry["commons"]):
                    raise RuntimeError("file name suggests it is not the church building")
                info = commons_info(entry["commons"])
                if info["mime"] not in ("image/jpeg", "image/png"):
                    raise RuntimeError(f"not a JPEG/PNG ({info['mime']})")
                if max(info["width"], info["height"]) < MIN_LONG_SIDE:
                    raise RuntimeError(f"too small ({info['width']}x{info['height']})")
                if not allowed_license(info["license"]):
                    raise RuntimeError(f"licence not allowed: {info['license'] or 'unknown'}")
                dest = folder / f"photo_{n}.jpg"
                if not dest.exists():
                    download_commons(entry["commons"], dest)
                if not looks_like_church_building(dest):
                    dest.unlink(missing_ok=True)
                    raise RuntimeError("photo check: not the church building (plaque, interior, grave, etc.)")
                photos.append({"path": dest, "credit": f"{info['author']} / {info['license']} / Wikimedia Commons",
                               "source": info["page"], "license": info["license"],
                               "author": info["author"], "file": info["title"]})
            elif "local" in entry:
                path = LOCAL_DIR / entry["local"]
                if not path.is_file() or not entry.get("credit"):
                    raise RuntimeError("local photo missing or credit not provided")
                photos.append({"path": path, "credit": entry["credit"], "source": "local file",
                               "license": "permission", "author": entry["credit"], "file": entry["local"]})
        except Exception as exc:
            problems.append(f"{entry}: {exc}")
        if len(photos) >= want:
            break
    if not photos:
        raise RuntimeError("No usable real photo for " + church["name"] + ". Problems: " +
                           " | ".join(problems or ["no photos listed"]))
    for problem in problems:
        print("photo skipped ->", problem, flush=True)
    if save and any("commons" in e for e in church.get("photos", [])):
        save_to_repo(church, photos)
    return photos

def frame_9x16(src, out, credit=None, credit_font=None):
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    bg = ImageOps.fit(img, (W, H), method=Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(34))
    bg = Image.eval(bg, lambda value: int(value * 0.5))
    fg = ImageOps.contain(img, (W - 60, int(H * 0.64)), method=Image.Resampling.LANCZOS)
    x, y = (W - fg.width) // 2, 230 + (int(H * 0.64) - fg.height) // 2
    shadow = Image.new("RGBA", (fg.width + 60, fg.height + 60), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle((30, 30, fg.width + 30, fg.height + 30), fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    canvas = bg.convert("RGBA")
    canvas.alpha_composite(shadow, (x - 30, y - 22))
    canvas.paste(fg, (x, y))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((x - 3, y - 3, x + fg.width + 2, y + fg.height + 2),
                   outline=(255, 236, 170, 255), width=3)
    if credit and credit_font is not None:
        text = "Photo: " + credit
        while draw.textlength(text, font=credit_font) > W - 80 and len(text) > 12:
            text = text[:-2]
        draw.text((40, min(H - 100, y + fg.height + 14)), text,
                  font=credit_font, fill=(235, 235, 235, 255))
    canvas.convert("RGB").save(out, "PNG", optimize=True)


def make_scene(church, index, out_path, photos=None, credit_font=None):
    photos = photos or resolve_photos(church)
    photo = photos[(index - 1) % len(photos)]
    frame_9x16(photo["path"], out_path, photo["credit"], credit_font)
    return {"provider": "Real photograph", "attribution": photo["credit"],
            "source": photo["source"], "license": photo["license"], "file": photo["file"]}
