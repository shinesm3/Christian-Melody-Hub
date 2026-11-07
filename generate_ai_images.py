#!/usr/bin/env python3
"""Generate one original 9:16 fictional-adult fashion image per Reel using Gemini."""
from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "review_queue"
ASSETS = ROOT / "instagram_assets"
MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")

def main() -> None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("GEMINI_API_KEY is required for AI image generation.")
    manifest_path = QUEUE / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit("Review manifest not found. Run instagram_review.py prepare first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest.get("items", [])
    if not items:
        raise SystemExit("No Reel briefs found in manifest.")
    for index, brief in enumerate(items, 1):
        folder = ASSETS / f"reel_{index:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("pixabay_*.mp4"):
            old.unlink(missing_ok=True)
        image_path = folder / "ai_generated.png"
        prompt = (
            "Generate one photorealistic, premium South Indian cinema-fashion editorial photograph, "
            "vertical portrait composition for Instagram Reels, 9:16. Show one clearly fictional adult "
            "woman aged 25 or older, with a natural South Indian appearance and original, non-identifiable "
            "face. She must not resemble, imitate, or be presented as any real actress, celebrity, influencer "
            "or public figure. Glamorous, confident, stylish and attractive, tasteful non-explicit fashion "
            "editorial only. No nudity, no lingerie, no sexual activity, no fetish styling. "
            "Use a distinctive cinematic scene, realistic skin texture, elegant lighting, premium colour "
            "grading, editorial photography, expressive pose and beautiful wardrobe. No text, no watermark, "
            "no logos, no collage, no extra fingers, no distorted anatomy. "
            f"Creative direction: {brief.get('visual_prompt', brief.get('title_en', 'South Indian fashion editorial'))}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
        response = requests.post(
            url, params={"key": key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseModalities": ["IMAGE"],
                    "imageConfig": {"aspectRatio": "9:16", "imageSize": "1K"}
                }
            }, timeout=180,
        )
        if not response.ok:
            raise SystemExit(f"Gemini image generation failed for Reel {index:02d} (HTTP {response.status_code}): {response.text[:1200]}")
        payload = response.json()
        parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        image_part = next((p.get("inlineData") or p.get("inline_data") for p in parts if p.get("inlineData") or p.get("inline_data")), None)
        if not image_part or not image_part.get("data"):
            raise SystemExit(f"Gemini returned no image for Reel {index:02d}. Check that this API key/model supports image generation.")
        image_bytes = base64.b64decode(image_part["data"])
        if len(image_bytes) < 50_000:
            raise SystemExit(f"Generated image for Reel {index:02d} is unexpectedly small.")
        image_path.write_bytes(image_bytes)
        brief["media_type"] = "AI_GENERATED_IMAGE"
        brief["image_file"] = image_path.relative_to(ROOT).as_posix()
        brief["character_disclosure"] = "AI-generated fictional adult character; not a real actress or celebrity."
        (QUEUE / f"reel_{index:02d}.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[ok] Generated fictional adult AI fashion image: {image_path.relative_to(ROOT)}")
    manifest["media_source"] = "Gemini AI-generated fictional adult fashion images"
    manifest["image_generation_model"] = MODEL
    manifest["items"] = items
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] Generated {len(items)} original AI image(s).")

if __name__ == "__main__":
    main()
