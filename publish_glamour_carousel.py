#!/usr/bin/env python3
"""Publish one rights-approved glamour photo to Instagram (no music/video).

Only files listed in approved_glamour/credits.csv with rights_basis owned,
written_permission, or licensed are eligible. Publicly downloaded/unverified
photos must never be placed in this folder for automatic publication.
"""
from __future__ import annotations
import csv, hashlib, json, os, random, time
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
PHOTO_DIR = ROOT / "approved_glamour"
CSV_PATH = PHOTO_DIR / "credits.csv"
HISTORY = ROOT / "glamour_published.json"
EXTS = {".jpg", ".jpeg", ".png"}
BASE = os.getenv("INSTAGRAM_GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
VERSION = os.getenv("INSTAGRAM_GRAPH_VERSION", "v25.0")
MAX_ITEMS = 1

def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing GitHub Actions secret: {name}")
    return value

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def load_history():
    if not HISTORY.exists():
        return {"used": [], "posts": []}
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except Exception as e:
        raise SystemExit(f"Cannot read {HISTORY.name}: {e}")

def eligible_photos(history):
    if not CSV_PATH.is_file():
        raise SystemExit("Create approved_glamour/credits.csv. See approved_glamour/README.txt.")
    required_cols = {"filename", "credit", "rights_basis", "rights_reference"}
    records = []
    used = set(history.get("used", []))
    with CSV_PATH.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not required_cols.issubset(reader.fieldnames):
            raise SystemExit("credits.csv requires filename, credit, rights_basis, rights_reference columns.")
        for row in reader:
            filename = (row.get("filename") or "").strip()
            basis = (row.get("rights_basis") or "").strip().lower()
            credit = (row.get("credit") or "").strip()
            reference = (row.get("rights_reference") or "").strip()
            path = (PHOTO_DIR / filename).resolve()
            if path.parent != PHOTO_DIR.resolve() or path.suffix.lower() not in EXTS or not path.is_file():
                continue
            if basis not in {"owned", "written_permission", "licensed"} or not credit or not reference:
                continue
            sha = digest(path)
            if sha not in used:
                records.append({"path": path, "filename": filename, "credit": credit,
                                "basis": basis, "reference": reference, "sha256": sha})
    # Shuffle to vary the feed, while avoiding repeated photo content.
    random.shuffle(records)
    return records[:1]

def cloudinary_upload(path):
    cloud = required("CLOUDINARY_CLOUD_NAME")
    key = required("CLOUDINARY_API_KEY")
    secret = required("CLOUDINARY_API_SECRET")
    url = f"https://api.cloudinary.com/v1_1/{cloud}/image/upload"
    with path.open("rb") as f:
        r = requests.post(url, auth=(key, secret),
                         data={"folder": "popcorn-mollywood/approved-glamour"},
                         files={"file": (path.name, f)}, timeout=180)
    body = r.json()
    if not r.ok or not body.get("secure_url"):
        raise SystemExit(f"Cloudinary image upload failed: {body.get('error', {}).get('message', body)}")
    return body["secure_url"]

def graph_post(endpoint, data):
    r = requests.post(f"{BASE}/{VERSION}/{endpoint}", data=data, timeout=90)
    body = r.json()
    if not r.ok:
        raise SystemExit(f"Instagram API error (HTTP {r.status_code}): {body.get('error', {}).get('message', body)}")
    return body

def publish_single_photo(item):
    user, token = required("INSTAGRAM_USER_ID"), required("INSTAGRAM_ACCESS_TOKEN")
    image_url = cloudinary_upload(item["path"])
    caption = (
        "Popcorn Mollywood | Glamour & Fashion Edit ✨\n\n"
        f"Photo credit: {item[\"credit\"]}\n\n"
        + " ".join(f"#{tag}" for tag in [
            "PopcornMollywood", "MalayalamCinema", "Mollywood",
            "Nayanthara", "SouthIndianFashion", "GlamourPhotography"
        ])
    )
    container = graph_post(f"{user}/media", {
        "image_url": image_url,
        "caption": caption,
        "access_token": token,
    })
    container_id = container["id"]
    deadline = time.time() + 600
    while time.time() < deadline:
        r = requests.get(f"{BASE}/{VERSION}/{container_id}",
                         params={"fields": "status_code,status", "access_token": token}, timeout=30)
        state = r.json()
        if not r.ok or state.get("status_code") in {"ERROR", "EXPIRED"}:
            raise SystemExit(f"Instagram photo processing failed: {state}")
        if state.get("status_code") == "FINISHED":
            break
        time.sleep(10)
    else:
        raise SystemExit("Timed out waiting for Instagram photo processing.")
    result = graph_post(f"{user}/media_publish", {
        "creation_id": container_id, "access_token": token,
    })
    return result["id"], caption

def main():
    history = load_history()
    items = eligible_photos(history)
    if not items:
        raise SystemExit("No unused rights-approved photos found. Add approved photos and complete credits.csv; nothing was published.")
    item = items[0]
    media_id, caption = publish_single_photo(item)
    history.setdefault("used", []).append(item["sha256"])
    history.setdefault("posts", []).append({
        "instagram_media_id": media_id,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "photos": [{"filename": item["filename"], "credit": item["credit"],
                    "rights_basis": item["basis"], "rights_reference": item["reference"]}],
        "caption": caption,
    })
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SUCCESS: published one photo-only Instagram post. Media ID: {media_id}")

if __name__ == "__main__":
    main()
