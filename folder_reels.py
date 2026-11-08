#!/usr/bin/env python3
"""Create a vertical Reel from user-supplied, rights-cleared photos and optionally publish it."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
PHOTOS_DIR = ROOT / "photos"
CREDITS_CSV = PHOTOS_DIR / "credits.csv"
WORK = ROOT / "folder_reel_work"
OUTPUT = ROOT / "out.mp4"
CAPTION = ROOT / "caption.txt"
HISTORY = ROOT / "folder_published.json"
W, H, FPS = 1080, 1920, 30
SECONDS_PER_PHOTO = 6
MAX_PHOTOS = 5
ALLOWED_BASES = {"owned", "written_permission", "licensed"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
GRAPH_BASE = os.getenv("INSTAGRAM_GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
GRAPH_VERSION = os.getenv("INSTAGRAM_GRAPH_VERSION", "v25.0")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_history() -> dict:
    if not HISTORY.exists():
        return {"used_photos": [], "publications": []}
    try:
        data = json.loads(HISTORY.read_text(encoding="utf-8"))
        data.setdefault("used_photos", [])
        data.setdefault("publications", [])
        return data
    except (OSError, ValueError, TypeError):
        raise SystemExit("folder_published.json is invalid; fix it before generating another Reel.")


def read_eligible_photos() -> list[dict]:
    if not CREDITS_CSV.is_file():
        raise SystemExit("Missing photos/credits.csv. Add the photo rights register before running.")
    required = {"filename", "actress", "credit", "rights_basis", "rights_reference"}
    records = []
    seen_names = set()
    with CREDITS_CSV.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise SystemExit("credits.csv must include: " + ", ".join(sorted(required)))
        for row in reader:
            filename = (row.get("filename") or "").strip()
            actress = (row.get("actress") or "").strip()
            credit = (row.get("credit") or "").strip()
            basis = (row.get("rights_basis") or "").strip().lower()
            reference = (row.get("rights_reference") or "").strip()
            path = (PHOTOS_DIR / filename).resolve()
            if path.parent != PHOTOS_DIR.resolve():
                print(f"[skip] Invalid photo path: {filename}")
                continue
            if not filename or not actress or not credit or not reference or basis not in ALLOWED_BASES:
                print(f"[skip] Missing/unsupported rights details for {filename or '(blank filename)'}.")
                continue
            if path.suffix.lower() not in IMAGE_EXTS or not path.is_file():
                print(f"[skip] Missing or unsupported image file: {filename}")
                continue
            digest = sha256(path)
            if digest in seen_names:
                print(f"[skip] Duplicate image content: {filename}")
                continue
            seen_names.add(digest)
            records.append({
                "filename": filename,
                "actress": actress,
                "credit": credit,
                "rights_basis": basis,
                "rights_reference": reference,
                "path": path,
                "sha256": digest,
            })
    return records


def load_font(size: int):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def render_slides(actress: str, photos: list[dict]) -> list[Path]:
    WORK.mkdir(parents=True, exist_ok=True)
    title_font = load_font(66)
    small_font = load_font(28)
    slides = []
    for index, record in enumerate(photos, 1):
        with Image.open(record["path"]) as source:
            frame = ImageOps.fit(source.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS, centering=(0.5, 0.42))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        draw.rectangle((0, 1530, W, H), fill=(0, 0, 0, 145))
        frame = Image.alpha_composite(frame.convert("RGBA"), overlay)
        draw = ImageDraw.Draw(frame)
        title = actress
        bbox = draw.textbbox((0, 0), title, font=title_font)
        draw.text(((W - (bbox[2] - bbox[0])) / 2, 1635), title, font=title_font, fill="white", stroke_width=2, stroke_fill="black")
        draw.text((48, 1815), "UNOFFICIAL FAN PAGE • PHOTO CREDIT IN CAPTION", font=small_font, fill="white", stroke_width=1, stroke_fill="black")
        target = WORK / f"slide_{index:02d}.jpg"
        frame.convert("RGB").save(target, quality=93)
        slides.append(target)
    return slides


def render_video(slides: list[Path]) -> None:
    segment = SECONDS_PER_PHOTO
    cmd = ["ffmpeg", "-y"]
    for slide in slides:
        cmd += ["-loop", "1", "-t", str(segment), "-i", str(slide)]
    filters = []
    for i in range(len(slides)):
        filters.append(
            f"[{i}:v]zoompan=z='min(zoom+0.00045,1.08)':d={segment * FPS}:"
            f"s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]"
        )
    concat_inputs = "".join(f"[v{i}]" for i in range(len(slides)))
    filters.append(f"{concat_inputs}concat=n={len(slides)}:v=1:a=0[vout]")
    silent = WORK / "silent.mp4"
    subprocess.run(cmd + [
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-r", str(FPS), "-t", str(len(slides) * segment), str(silent),
    ], check=True, capture_output=True, text=True)

    music_candidates = sorted(
        p for p in (ROOT / "instagram_assets" / "music").glob("*")
        if p.is_file() and p.suffix.lower() in {".mp3", ".wav", ".m4a", ".aac", ".ogg"}
    )
    if music_candidates:
        music = random.choice(music_candidates)
        audio_input = ["-stream_loop", "-1", "-i", str(music)]
    else:
        audio_input = ["-f", "lavfi", "-i", f"sine=frequency=261:duration={len(slides)*segment}"]
    duration = len(slides) * segment
    subprocess.run([
        "ffmpeg", "-y", "-i", str(silent), *audio_input,
        "-map", "0:v:0", "-map", "1:a:0",
        "-af", f"volume=0.35,afade=t=in:d=1,afade=t=out:st={max(0,duration-2)}:d=2",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-t", str(duration), "-movflags", "+faststart", str(OUTPUT),
    ], check=True, capture_output=True, text=True)
    silent.unlink(missing_ok=True)


def make_caption(actress: str, photos: list[dict]) -> str:
    lines = [f"{actress} | Mollywood Spotlight", "", "Unofficial fan page.", "", "Photo credits:"]
    for item in photos:
        lines.append(
            f"Photo: {item['credit']} ({item['rights_basis']}; {item['rights_reference']})"
        )
    lines += ["", "#Mollywood #MalayalamCinema #UnofficialFanPage"]
    return "\n".join(lines)


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required GitHub secret: {name}")
    return value


def cloudinary_upload() -> str:
    cloud = required_env("CLOUDINARY_CLOUD_NAME")
    key = required_env("CLOUDINARY_API_KEY")
    secret = required_env("CLOUDINARY_API_SECRET")
    endpoint = f"https://api.cloudinary.com/v1_1/{cloud}/video/upload"
    with OUTPUT.open("rb") as stream:
        response = requests.post(endpoint, auth=(key, secret),
            data={"folder": "popcorn-mollywood/folder-reels"},
            files={"file": (OUTPUT.name, stream, "video/mp4")}, timeout=240)
    body = response.json()
    if not response.ok or not body.get("secure_url"):
        raise SystemExit(f"Cloudinary upload failed (HTTP {response.status_code}): {body.get('error', {}).get('message', 'unknown error')}")
    return body["secure_url"]


def instagram_publish(video_url: str, caption: str) -> str:
    user = required_env("INSTAGRAM_USER_ID")
    token = required_env("INSTAGRAM_ACCESS_TOKEN")
    base = f"{GRAPH_BASE}/{GRAPH_VERSION}"
    created_response = requests.post(f"{base}/{user}/media", data={
        "media_type": "REELS", "video_url": video_url,
        "caption": caption, "share_to_feed": "true", "access_token": token,
    }, timeout=60)
    created = created_response.json()
    if not created_response.ok or not created.get("id"):
        raise SystemExit(f"Instagram container creation failed (HTTP {created_response.status_code}): {created.get('error', {}).get('message', 'unknown error')}")
    container_id = created["id"]
    deadline = time.time() + 600
    while time.time() < deadline:
        response = requests.get(f"{base}/{container_id}", params={
            "fields": "status_code,status", "access_token": token,
        }, timeout=30)
        state = response.json()
        if not response.ok or state.get("status_code") in {"ERROR", "EXPIRED"}:
            raise SystemExit(f"Instagram processing failed: {state.get('status', 'unknown error')}")
        if state.get("status_code") == "FINISHED":
            break
        time.sleep(15)
    else:
        raise SystemExit("Timed out waiting for Instagram to process the Reel.")
    published_response = requests.post(f"{base}/{user}/media_publish", data={
        "creation_id": container_id, "access_token": token,
    }, timeout=60)
    published = published_response.json()
    if not published_response.ok or not published.get("id"):
        raise SystemExit(f"Instagram publish failed (HTTP {published_response.status_code}): {published.get('error', {}).get('message', 'unknown error')}")
    return published["id"]


def main() -> None:
    history = read_history()
    used = set(history["used_photos"])
    all_photos = [item for item in read_eligible_photos() if item["sha256"] not in used]
    groups = {}
    for item in all_photos:
        groups.setdefault(item["actress"], []).append(item)
    eligible = sorted(name for name, group in groups.items() if len(group) >= 3)
    if not eligible:
        raise SystemExit("No actress has at least 3 unused, rights-registered photos. Nothing was published.")
    actress = eligible[0]
    chosen = groups[actress][:MAX_PHOTOS]
    slides = render_slides(actress, chosen)
    render_video(slides)
    caption = make_caption(actress, chosen)
    CAPTION.write_text(caption, encoding="utf-8")
    metadata = {
        "actress": actress,
        "photo_count": len(chosen),
        "photos": [{
            "filename": item["filename"],
            "sha256": item["sha256"],
            "credit": item["credit"],
            "rights_basis": item["rights_basis"],
            "rights_reference": item["rights_reference"],
        } for item in chosen],
        "caption": caption,
        "duration_seconds": len(chosen) * SECONDS_PER_PHOTO,
        "resolution": "1080x1920",
    }
    (ROOT / "reel_01.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[ok] Rendered {actress}: {len(chosen)} distinct photos, {len(chosen)*SECONDS_PER_PHOTO}s, 1080x1920.")
    publish = os.getenv("PUBLISH", "false").strip().lower() == "true"
    scheduled = os.getenv("GITHUB_EVENT_NAME") == "schedule"
    if not publish or not scheduled and os.getenv("CONFIRM_PUBLISH", "").lower() != "true":
        print("[review] Reel generated only; no Instagram publication attempted.")
        return

    # Record a pre-publication reservation to avoid accidental duplicate posts.
    media_url = cloudinary_upload()
    media_id = instagram_publish(media_url, caption)
    record = {
        "actress": actress,
        "instagram_media_id": media_id,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "photos": metadata["photos"],
    }
    history["used_photos"].extend(item["sha256"] for item in chosen)
    history["publications"].append(record)
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SUCCESS: published folder Reel. Instagram media ID: {media_id}")


if __name__ == "__main__":
    main()
