#!/usr/bin/env python3
"""Prepare 30-second private Instagram Reel review packages.

The workflow never downloads celebrity/movie footage or publishes to Instagram.
It creates original fictional-adult concepts and renders a 30-second vertical
montage only from media the repository owner supplies in instagram_assets/reel_NN/.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "review_queue"
MANIFEST = QUEUE / "manifest.json"
MAX_BATCH = 4

SCENES = [
    ("കേരള ഗ്ലാമർ ഫാഷൻ", "A clearly fictional adult South Indian woman, age 25+, in an elegant contemporary Kerala-inspired fashion look; confident runway walk, cinematic studio lighting, tasteful glamour editorial."),
    ("മൺസൂൺ ഗ്ലാം ലുക്ക്", "A clearly fictional adult South Indian woman, age 25+, in a stylish monsoon fashion outfit under soft rain; tasteful fashion-film mood, graceful movement, cinematic close-up."),
    ("ബീച്ച്‌വെയർ ഫാഷൻ എഡിറ്റ്", "A clearly fictional adult South Indian woman, age 25+, wearing tasteful fashionable resort/beachwear at a Kerala coastline; confident walk, golden-hour light, non-explicit fashion editorial."),
    ("സാരി ഗ്ലാമർ ട്രാൻസ്ഫർമേഷൻ", "A clearly fictional adult South Indian woman, age 25+, showcasing an elegant modern saree look; graceful turn, flowing fabric, premium fashion-commercial lighting."),
    ("സിനിമാറ്റിക് ഡാൻസ് ലുക്ക്", "A clearly fictional adult South Indian woman, age 25+, performing a short stylish dance in fashionable contemporary attire; energetic but tasteful choreography, full-body camera framing."),
    ("നൈറ്റ് ഔട്ട് ഗ്ലാം", "A clearly fictional adult South Indian woman, age 25+, in a sophisticated evening outfit at a city rooftop; confident pose, tasteful glamorous styling, cinematic bokeh."),
]

def require_model_key() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY"))

def generate_with_gemini(prompt: str) -> dict | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    try:
        from google import genai
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt,
        )
        text = (response.text or "").strip()
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group(0))
    except Exception as exc:
        print(f"[warning] Gemini text generation unavailable: {exc}")
    return None

def generate_with_groq(prompt: str) -> dict | None:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        return None
    try:
        import requests
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                "temperature": 0.8,
                "messages": [
                    {"role": "system", "content": "Return only valid JSON. Return only valid JSON. Create original Malayalam glamour, fashion and dance Reel concepts. All characters must be clearly fictional adult women aged 25 or older. Do not imitate or identify any real actress or celebrity. Keep the styling confident, attractive, sensual only in a tasteful non-explicit fashion-editorial way. No nudity, sexual activity, fetish framing, non-consensual scenarios or minors."},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=45,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group(0))
    except Exception as exc:
        print(f"[warning] Groq text generation unavailable: {exc}")
    return None

def create_package(index: int, scene: tuple[str, str]) -> dict:
    mal_title, visual = scene
    trend_hint = ""
    trend_file = ROOT / "trend_discovery.json"
    if trend_file.exists():
        try:
            trends = json.loads(trend_file.read_text(encoding="utf-8")).get("items", [])[:12]
            titles = [item.get("title", "") for item in trends if item.get("title")]
            trend_hint = "Topic inspiration only; do not copy footage, titles, scenes or real people: " + json.dumps(titles, ensure_ascii=False)
        except Exception:
            trend_hint = ""
    prompt = f"""
Create one short-form Malayalam and Tamil South Indian glamour-fashion Reel package.
Use only original content and a clearly fictional adult South Indian woman (age 25+).
Never name, depict, imitate, or claim endorsement by any real actress or celebrity.
Visual concept: {visual}
Trend inspiration: {trend_hint}
Return JSON fields:
title_ml, title_en, narration_ml (empty string; no narration or voice-over),
caption_ml (brief Malayalam caption), hashtags (array of 5-8 relevant tags),
visual_prompt (a detailed prompt for one original 9:16 photorealistic fashion-editorial image),
audio_direction (original/licensed sound only; no film songs or celebrity voices).
No unverified real-world claims. No copied movie scenes, celebrity likenesses,
nudity, or sexualized framing. Make it suitable for a general adult audience.
Suggested seed title: {mal_title}
"""
    data = generate_with_gemini(prompt) or generate_with_groq(prompt)
    if not data:
        # Fallback keeps the daily run useful without pretending an LLM worked.
        data = {
            "title_ml": mal_title,
            "title_en": "An Original Malayalam Cinematic Moment",
            "narration_ml": "",
            "caption_ml": "മലയാളി ഗ്ലാമർ ഫാഷൻ എഡിറ്റ് ✨ സാങ്കൽപ്പിക AI കഥാപാത്രം.",
            "hashtags": ["#MalayaliGlamour", "#MalayalamReels", "#KeralaFashion", "#AIFashion", "#OriginalContent"],
            "visual_prompt": visual + " Vertical 9:16, 1080x1920, 6-10 seconds, realistic cinematic lighting, natural movement, fictional adult character, no text or logos.",
            "audio_direction": "Original Malayalam narration and royalty-free/original background ambience only.",
        }
    data.setdefault("title_ml", mal_title)
    data.setdefault("title_en", "Original Malayalam Cinematic Short")
    data["narration_ml"] = ""
    data.setdefault("caption_ml", "സാങ്കൽപ്പിക കഥാപാത്രങ്ങളും യഥാർത്ഥമല്ലാത്ത രംഗങ്ങളും ഉൾക്കൊള്ളുന്ന AI സൃഷ്ടി.")
    data.setdefault("hashtags", ["#MalayalamReels", "#AIShortFilm", "#OriginalContent"])
    data.setdefault("visual_prompt", visual)
    data["audio_direction"] = "Original instrumental background music only. No narration or voice-over."
    data["character_disclosure"] = "Fictional adult character. Not a real actress and not an endorsement."
    data["status"] = "PENDING_REVIEW"
    data["video_file"] = f"reel_{index:02d}.mp4"
    return data

def prepare() -> None:
    QUEUE.mkdir(parents=True, exist_ok=True)
    batch = int(os.getenv("REVIEW_BATCH_SIZE", "4"))
    if batch < 1 or batch > MAX_BATCH:
        raise SystemExit("REVIEW_BATCH_SIZE must be between 1 and 4.")
    packages = []
    for i in range(batch):
        scene = SCENES[i % len(SCENES)]
        package = create_package(i + 1, scene)
        packages.append(package)
        (QUEUE / f"reel_{i+1:02d}.json").write_text(
            json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "PENDING_REVIEW",
        "publication_enabled": True,
        "items": packages,
        "review_instructions": "Each Reel target is 30 seconds, 9:16, 1080x1920. Add only media you own or are licensed to use under instagram_assets/reel_NN/. The workflow renders a private review MP4 when source media is present. Approve each Reel manually; nothing is published automatically.",
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Keep a dated, human-readable copy in the repository for daily review.
    daily_dir = ROOT / "daily_scripts" / datetime.now().strftime("%Y-%m-%d")
    daily_dir.mkdir(parents=True, exist_ok=True)
    for i, package in enumerate(packages, 1):
        stem = f"reel_{i:02d}"
        (daily_dir / f"{stem}.json").write_text(
            json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        hashtags = package.get("hashtags", [])
        if isinstance(hashtags, list):
            hashtags_text = " ".join(str(tag) for tag in hashtags)
        else:
            hashtags_text = str(hashtags)
        script_text = (
            f"TITLE (Malayalam): {package.get('title_ml', '')}\\n"
            f"TITLE (English): {package.get('title_en', '')}\\n\\n"
            f"NARRATION:\\n{package.get('narration_ml', '')}\\n\\n"
            f"CAPTION:\\n{package.get('caption_ml', '')}\\n\\n"
            f"HASHTAGS:\\n{hashtags_text}\\n\\n"
            f"VISUAL PROMPT:\\n{package.get('visual_prompt', '')}\\n\\n"
            f"AUDIO DIRECTION:\\n{package.get('audio_direction', '')}\\n\\n"
            "STATUS: PENDING_REVIEW - not approved for publishing."
        )
        (daily_dir / f"{stem}.txt").write_text(script_text, encoding="utf-8")
    print(f"Prepared {batch} original review packages and saved dated scripts to {daily_dir.relative_to(ROOT)}. No Instagram publishing was attempted.")

def validate_video(path: Path) -> None:
    if not path.exists():
        raise SystemExit(f"Video not found: {path}")
    import subprocess
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(result.stdout).get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video or not audio:
        raise SystemExit("Video must contain both video and audio streams.")
    if int(video.get("width", 0)) < 720 or int(video.get("height", 0)) < 1280:
        raise SystemExit("Source must be at least 720x1280 before review.")
    print(f"Validated {path.name}: {video['width']}x{video['height']} with audio.")

def check() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("publication_enabled") is not False:
        raise SystemExit("Safety check failed: review queue must remain non-publishing.")
    for item in manifest.get("items", []):
        if item.get("status") != "PENDING_REVIEW":
            raise SystemExit("Unexpected item state in review queue.")
    print("Review manifest is valid. No publishing permission or Instagram secrets are used.")

if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "prepare"
    if command == "prepare":
        prepare()
    elif command == "check":
        check()
    else:
        raise SystemExit("Usage: python instagram_review.py [prepare|check]")
