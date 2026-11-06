#!/usr/bin/env python3
"""Prepare and validate private Instagram Reel review packages.

This pipeline deliberately does not download celebrity/movie footage and never
publishes to Instagram during preparation. It creates original fictional-adult
scene briefs, Malayalam narration drafts, captions, and a manifest for review.
Rendered video files can be placed in review_queue/ by a separately approved
video-generation step once a genuinely free/authorized generator is configured.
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
    ("മഴയുള്ള രാത്രി", "A fictional adult Malayalam heroine waits beneath a bus-stop shelter during monsoon rain; cinematic close-up, reflective mood, tasteful styling."),
    ("കടൽക്കരയിലെ രഹസ്യം", "A fictional adult woman in a contemporary Kerala coastal town discovers an old letter at sunset; cinematic wide shot, gentle camera movement."),
    ("നഗരത്തിലെ അവസാന ട്രെയിൻ", "A fictional adult woman misses the last train in a modern Indian city and makes a brave decision; atmospheric neon, tasteful drama."),
    ("പഴയ തറവാട്ടിലെ വിളക്ക്", "A fictional adult woman returns to an ancestral Kerala home at dusk; a lamp flickers in the courtyard; suspenseful but non-violent cinematic scene."),
    ("സ്വപ്നത്തിലേക്കുള്ള യാത്ര", "A fictional adult woman prepares for an important performance backstage; focused expression, warm theatrical lighting, uplifting mood."),
    ("മലയോരത്തിലെ പുലരി", "A fictional adult woman walks through misty Kerala hill country at sunrise; graceful tracking shot, natural landscape, peaceful tone."),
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
                    {"role": "system", "content": "Return only valid JSON. Create original, respectful Malayalam entertainment content. All characters must be clearly fictional adults aged 25 or older. Do not imitate or identify a real actor or actress. Do not include sexualized nudity or non-consensual scenarios."},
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
    prompt = f"""
Create one short-form Malayalam cinema-style social video package.
Use only original content and a clearly fictional adult woman (age 25+).
Never name, depict, imitate, or claim endorsement by any real actress or celebrity.
Visual concept: {visual}
Return JSON fields:
title_ml, title_en, narration_ml (2-4 short Malayalam sentences),
caption_ml (brief Malayalam caption), hashtags (array of 5-8 relevant tags),
visual_prompt (a detailed original video-generation prompt for 9:16, 1080x1920),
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
            "narration_ml": "ചില നിമിഷങ്ങൾ നമ്മുടെ ജീവിതത്തിൽ പുതിയൊരു അധ്യായം തുറക്കുന്നു. ധൈര്യത്തോടെ മുന്നോട്ട് പോകൂ.",
            "caption_ml": "ഒരു പുതിയ സിനിമാറ്റിക് അനുഭവം. ഇത് പൂർണ്ണമായും സൃഷ്ടിച്ചെടുത്ത സാങ്കൽപ്പിക രംഗമാണ്.",
            "hashtags": ["#MalayalamReels", "#MollywoodStyle", "#AIShortFilm", "#KeralaStories", "#OriginalContent"],
            "visual_prompt": visual + " Vertical 9:16, 1080x1920, 6-10 seconds, realistic cinematic lighting, natural movement, fictional adult character, no text or logos.",
            "audio_direction": "Original Malayalam narration and royalty-free/original background ambience only.",
        }
    data.setdefault("title_ml", mal_title)
    data.setdefault("title_en", "Original Malayalam Cinematic Short")
    data.setdefault("narration_ml", "")
    data.setdefault("caption_ml", "സാങ്കൽപ്പിക കഥാപാത്രങ്ങളും യഥാർത്ഥമല്ലാത്ത രംഗങ്ങളും ഉൾക്കൊള്ളുന്ന AI സൃഷ്ടി.")
    data.setdefault("hashtags", ["#MalayalamReels", "#AIShortFilm", "#OriginalContent"])
    data.setdefault("visual_prompt", visual)
    data.setdefault("audio_direction", "Original/licensed audio only.")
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
        "publication_enabled": False,
        "items": packages,
        "review_instructions": "Review every script and visual prompt. Render videos through an approved generator, add them as the matching MP4 files, and approve individually before any publishing workflow is enabled.",
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared {batch} original review packages. No Instagram publishing was attempted.")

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
