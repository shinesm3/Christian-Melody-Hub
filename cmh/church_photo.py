"""Exact-church photographs for the Kerala Church Stories series.

Commons photos are licence-checked (CC0, public domain, CC BY; CC BY-SA only
when ALLOW_SHAREALIKE=1). Local photos require a credit. No drawing fallback.
"""
import html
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
UA = os.getenv("CMH_USER_AGENT", "ChristianMelodyHub-ChurchStories/1.0")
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


def _get(url, **kwargs):
    for attempt in range(4):
        response = requests.get(url, headers={"User-Agent": UA}, timeout=60, **kwargs)
        if response.status_code in (429, 500, 502, 503, 504):
            time.sleep(3 * (attempt + 1))
            continue
        response.raise_for_status()
        return response
    response.raise_for_status()
    return response


def commons_info(title):
    params = {"action": "query", "format": "json", "titles": title, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 2400}
    data = _get(API, params=params).json()
    page = next(iter(data["query"]["pages"].values()))
    if "imageinfo" not in page:
        raise RuntimeError(f"Commons file not found: {title}")
    info = page["imageinfo"][0]
    meta = info.get("extmetadata", {})
    return {"title": title, "page": info.get("descriptionurl", ""),
            "url": info.get("thumburl") or info["url"], "width": info["width"],
            "height": info["height"], "mime": info.get("mime", ""),
            "license": meta.get("LicenseShortName", {}).get("value", ""),
            "author": strip_html(meta.get("Artist", {}).get("value", "")) or "Unknown author"}


def resolve_photos(church, want=4):
    CACHE.mkdir(parents=True, exist_ok=True)
    folder = CACHE / church["id"]
    folder.mkdir(parents=True, exist_ok=True)
    photos, problems = [], []
    for n, entry in enumerate(church.get("photos", [])):
        try:
            if "commons" in entry:
                info = commons_info(entry["commons"])
                if info["mime"] not in ("image/jpeg", "image/png"):
                    raise RuntimeError(f"not a JPEG/PNG ({info['mime']})")
                if max(info["width"], info["height"]) < MIN_LONG_SIDE:
                    raise RuntimeError(f"too small ({info['width']}x{info['height']})")
                if not allowed_license(info["license"]):
                    raise RuntimeError(f"licence not allowed: {info['license'] or 'unknown'}")
                dest = folder / f"photo_{n}.jpg"
                if not dest.exists():
                    dest.write_bytes(_get(info["url"]).content)
                credit = f"{info['author']} / {info['license']} / Wikimedia Commons"
                photos.append({"path": dest, "credit": credit, "source": info["page"],
                               "license": info["license"], "author": info["author"], "file": info["title"]})
            elif "local" in entry:
                path = LOCAL_DIR / entry["local"]
                if not path.is_file():
                    raise RuntimeError(f"local photo missing: {path}")
                if not entry.get("credit"):
                    raise RuntimeError("local photo needs a 'credit' (owner or permission)")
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
    return photos


def frame_9x16(src, out, credit=None, credit_font=None):
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    bg = ImageOps.fit(img, (W, H), method=Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(34))
    bg = Image.eval(bg, lambda value: int(value * 0.5))
    fg = ImageOps.contain(img, (W - 60, int(H * 0.64)), method=Image.Resampling.LANCZOS)
    x = (W - fg.width) // 2
    y = 230 + (int(H * 0.64) - fg.height) // 2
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
