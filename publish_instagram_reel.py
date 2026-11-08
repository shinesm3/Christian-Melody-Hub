#!/usr/bin/env python3
"""Publish one manually approved Popcorn Mollywood Reel.

The workflow downloads a private review artifact, verifies an APPROVED record,
uploads the MP4 to Cloudinary, then publishes it through Instagram Login.
Secrets are read only from the environment and are never printed.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
GRAPH_BASE = os.getenv("INSTAGRAM_GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
GRAPH_VERSION = os.getenv("INSTAGRAM_GRAPH_VERSION", "v25.0")
TIMEOUT = 30


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required GitHub Actions secret or variable: {name}")
    return value


def validate_mp4(path: Path) -> None:
    if not path.is_file() or path.stat().st_size < 100_000:
        raise SystemExit(f"Review MP4 is missing or unexpectedly small: {path}")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    )
    info = json.loads(probe.stdout)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video:
        raise SystemExit("Reel must contain a video stream.")
    if video.get("codec_name") != "h264":
        raise SystemExit("Reel video must use H.264 encoding.")
    if int(video.get("width", 0)) != 1080 or int(video.get("height", 0)) != 1920:
        raise SystemExit("Reel must be 1080x1920 (9:16).")
    if audio and audio.get("codec_name") != "aac":
        raise SystemExit("If audio is present, it must use AAC encoding.")
    duration = float(info.get("format", {}).get("duration", 0))
    if not 3 <= duration <= 90:
        raise SystemExit(f"Reel duration {duration:.1f}s is outside the allowed 3-90 second range.")
    audio_label = "H.264/AAC" if audio else "H.264 silent"
    print(f"Validated {path.name}: 1080x1920 {audio_label}, {duration:.1f}s.")


def upload_cloudinary(path: Path) -> str:
    cloud = required("CLOUDINARY_CLOUD_NAME")
    key = required("CLOUDINARY_API_KEY")
    secret = required("CLOUDINARY_API_SECRET")
    endpoint = f"https://api.cloudinary.com/v1_1/{cloud}/video/upload"
    with path.open("rb") as video_file:
        response = requests.post(
            endpoint,
            auth=(key, secret),
            data={"folder": "popcorn-mollywood/instagram-approved"},
            files={"file": (path.name, video_file, "video/mp4")},
            timeout=180,
        )
    try:
        payload = response.json()
    except ValueError:
        raise SystemExit(f"Cloudinary returned HTTP {response.status_code} with a non-JSON response.")
    if not response.ok or not payload.get("secure_url"):
        message = payload.get("error", {}).get("message", "Unknown Cloudinary upload error")
        raise SystemExit(f"Cloudinary upload failed (HTTP {response.status_code}): {message}")
    url = payload["secure_url"]
    if not url.startswith("https://"):
        raise SystemExit("Cloudinary did not return a secure HTTPS video URL.")
    print("Uploaded approved video to secure HTTPS media hosting.")
    return url


def instagram_request(method: str, path: str, **kwargs) -> dict:
    token = required("INSTAGRAM_ACCESS_TOKEN")
    url = f"{GRAPH_BASE}/{GRAPH_VERSION}/{path.lstrip('/')}"
    params = kwargs.pop("params", {})
    params["access_token"] = token
    response = requests.request(method, url, params=params, timeout=TIMEOUT, **kwargs)
    try:
        payload = response.json()
    except ValueError:
        raise SystemExit(f"Instagram API returned HTTP {response.status_code} with a non-JSON response.")
    if not response.ok or "error" in payload:
        error = payload.get("error", {})
        message = error.get("message", "Unknown Instagram API error")
        code = error.get("code", "unknown")
        raise SystemExit(f"Instagram API failed (HTTP {response.status_code}, code {code}): {message}")
    return payload


def publish(video_url: str, caption: str) -> str:
    user_id = required("INSTAGRAM_USER_ID")
    created = instagram_request(
        "POST", f"{user_id}/media",
        params={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
        },
    )
    container_id = created.get("id")
    if not container_id:
        raise SystemExit("Instagram did not return a media container ID.")
    print(f"Created Instagram media container {container_id}; waiting for processing.")

    deadline = time.time() + 600
    status = ""
    while time.time() < deadline:
        result = instagram_request(
            "GET", container_id,
            params={"fields": "status_code,status"},
        )
        status = result.get("status_code", "")
        if status == "FINISHED":
            break
        if status in {"ERROR", "EXPIRED"}:
            raise SystemExit(f"Instagram video processing ended with status {status}: {result.get('status', '')}")
        time.sleep(15)
    else:
        raise SystemExit("Timed out waiting for Instagram to finish processing the Reel.")

    published = instagram_request(
        "POST", f"{user_id}/media_publish",
        params={"creation_id": container_id},
    )
    media_id = published.get("id")
    if not media_id:
        raise SystemExit("Instagram did not return a published media ID.")
    return media_id


def main() -> None:
    reel_date = os.getenv("REEL_DATE", datetime.now(timezone.utc).strftime("%Y-%m-%d")).strip()
    reel_number = required("REEL_NUMBER")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", reel_date):
        raise SystemExit("REEL_DATE must use YYYY-MM-DD.")
    datetime.strptime(reel_date, "%Y-%m-%d")
    if reel_number not in {"01", "02", "03", "04"}:
        raise SystemExit("REEL_NUMBER must be 01, 02, 03 or 04.")
    auto_publish = os.getenv("AUTO_PUBLISH", "").lower() == "true"
    if not auto_publish and os.getenv("CONFIRM_PUBLISH", "").lower() != "true":
        raise SystemExit("Safety stop: manual publishing requires explicit confirmation.")

    source_run_number = os.getenv("SOURCE_RUN_NUMBER", os.getenv("SOURCE_RUN_ID", "")).strip()
    if not source_run_number.isdigit():
        raise SystemExit("SOURCE_RUN_NUMBER or SOURCE_RUN_ID must be numeric.")
    if not auto_publish:
        approval_path = ROOT / "approvals" / reel_date / f"run_{source_run_number}" / f"reel_{reel_number}.json"
        if not approval_path.is_file():
            raise SystemExit(f"No approval record found: {approval_path}")
        approval = json.loads(approval_path.read_text(encoding="utf-8"))
        if approval.get("decision") != "APPROVED" or str(approval.get("source_run_number")) != source_run_number:
            raise SystemExit("Safety stop: this exact review run and Reel do not have a matching APPROVED decision.")
    else:
        print("Scheduled automatic publishing enabled.")

    published_path = ROOT / "published" / reel_date / f"run_{source_run_number}" / f"reel_{reel_number}.json"
    if published_path.exists():
        previous = json.loads(published_path.read_text(encoding="utf-8"))
        raise SystemExit(f"Safety stop: this Reel was already published (media ID {previous.get('instagram_media_id', 'recorded')}).")

    artifact_root = Path(os.getenv("REVIEW_ARTIFACT_DIR", "review_artifact"))
    candidates = list(artifact_root.rglob(f"reel_{reel_number}.mp4"))
    if len(candidates) != 1:
        raise SystemExit(f"Expected exactly one reel_{reel_number}.mp4 in the downloaded review artifact; found {len(candidates)}.")
    video_path = candidates[0]
    brief_path = video_path.with_suffix(".json")
    if not brief_path.is_file():
        brief_path = video_path.parent / f"reel_{reel_number}.json"
    if not brief_path.is_file():
        raise SystemExit("Matching Reel caption JSON was not found in the review artifact.")
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    spotlight_path = video_path.parent / "spotlight.json"
    if not spotlight_path.is_file():
        spotlight_path = ROOT / "review_queue" / "spotlight.json"
    if not spotlight_path.is_file():
        raise SystemExit("Spotlight metadata missing; refusing to publish without photo credits.")
    spotlight = json.loads(spotlight_path.read_text(encoding="utf-8"))
    photos = spotlight.get("photos", [])
    if len(photos) < 1 or any(not all(p.get(k) for k in ("sha256", "file_page_url", "author", "license")) for p in photos):
        raise SystemExit("At least 1 Commons photo with complete author/licence data is required.")
    is_pixabay = spotlight.get("media_type") == "PIXABAY_LICENSED_FASHION_SPOTLIGHT"
    heading = "Glamorous Fashion Trends | Fashion Edit" if is_pixabay else f"{spotlight['actress']} | Mollywood Spotlight"
    caption_lines = [heading, ""]
    caption_lines.extend(f"• {fact}" for fact in spotlight.get("facts", [])[:3])
    caption_lines.extend(["", "Photo credits:"])
    seen_credits = set()
    for photo in photos:
        source_name = "Pixabay" if is_pixabay else "Wikimedia Commons"
        credit_key = (photo.get("author", ""), photo.get("license", ""), photo.get("file_page_url", ""))
        if credit_key in seen_credits:
            continue
        seen_credits.add(credit_key)
        caption_lines.append(f"Photo: {photo['author']} via {source_name} ({photo['license']}): {photo['file_page_url']}")
    if any("CC BY-SA" in str(photo.get("license", "")).upper() for photo in photos):
        caption_lines.append("Licensed under CC BY-SA 4.0; see each source link for the applicable licence.")
    caption_lines.extend(["", "Unofficial fashion inspiration edit." if is_pixabay else "Unofficial fan page.", "", " ".join(spotlight.get("hashtags", []))])
    caption = "\n".join(caption_lines).strip()
    if not caption:
        raise SystemExit("Caption is empty; refusing to publish.")

    if len(caption) > 2200:
        raise SystemExit("Caption including required photo credits exceeds Instagram's 2,200-character limit; refusing to publish.")
    if not any("Photo:" in line for line in caption.splitlines()) and "AI-generated fictional character" not in caption:
        raise SystemExit("Safety stop: caption must contain photo credits or the fictional-character disclosure.")
    validate_mp4(video_path)
    public_video_url = upload_cloudinary(video_path)
    media_id = publish(public_video_url, caption)

    published_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "reel_date": reel_date,
        "reel_number": reel_number,
        "source_run_number": source_run_number,
        "decision": "APPROVED",
        "instagram_username": "unseenmallu2026",
        "instagram_media_id": media_id,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "media_host": "Cloudinary",
        "source_video": video_path.name,
        "actress": spotlight["actress"],
        "photo_hashes": [photo["sha256"] for photo in photos],
        "photo_credits": [{k: photo[k] for k in ("file_page_url", "author", "license", "license_url")} for photo in photos],
    }
    published_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    history_path = ROOT / "published.json"
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else {"used_photo_hashes": [], "publications": []}
    history.setdefault("used_photo_hashes", [])
    history.setdefault("publications", [])
    history["used_photo_hashes"] = sorted(set(history["used_photo_hashes"]) | {photo["sha256"] for photo in photos})
    history["publications"].append({"actress": spotlight["actress"], "instagram_media_id": media_id, "published_at": record["published_at"], "photo_hashes": [photo["sha256"] for photo in photos]})
    history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SUCCESS: published approved Reel {reel_number} for {reel_date}. Instagram media ID: {media_id}")


if __name__ == "__main__":
    main()
