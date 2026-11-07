#!/usr/bin/env python3
"""Generate one original 9:16 fictional-adult fashion image per Reel using Gemini."""
from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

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

        generated = []
        looks = [
            "hero portrait, elegant confident expression, premium close-up editorial framing",
            "three-quarter fashion portrait, different pose and camera angle, refined cinematic lighting",
            "fuller fashion portrait, graceful pose, different outfit detail and background composition",
        ]
        for variation, look in enumerate(looks, 1):
            image_path = folder / f"ai_portrait_{variation}.png"
            prompt = (
                "Create a photorealistic premium South Indian cinema-fashion editorial photograph, "
                "vertical 9:16 portrait. Show one clearly fictional adult woman aged 25 or older, "
                "with an original non-identifiable face. Do not resemble or imitate any real actress, "
                "celebrity, influencer or public figure. Glamorous, confident, stylish and attractive; "
                "tasteful non-explicit fashion editorial. No nudity, lingerie, sexual activity or fetish styling. "
                "Authentic refined wardrobe, realistic skin texture, detailed hair and jewellery, premium "
                "cinematic lighting, rich colour grading. No text, watermark, logos, collage or borders. "
                f"Composition variation: {look}. Creative direction: "
                f"{brief.get('visual_prompt', brief.get('title_en', 'South Indian fashion editorial'))}"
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
                raise SystemExit(f"Gemini image generation failed for Reel {index:02d}, portrait {variation} (HTTP {response.status_code}): {response.text[:1200]}")
            payload = response.json()
            parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            image_part = next((p.get("inlineData") or p.get("inline_data") for p in parts if p.get("inlineData") or p.get("inline_data")), None)
            if not image_part or not image_part.get("data"):
                raise SystemExit(f"Gemini returned no image for Reel {index:02d}, portrait {variation}. Check model access.")
            image_bytes = base64.b64decode(image_part["data"])
            if len(image_bytes) < 50_000:
                raise SystemExit(f"Generated portrait {variation} for Reel {index:02d} is unexpectedly small.")
            image_path.write_bytes(image_bytes)
            generated.append(Image.open(image_path).convert("RGB"))

        # Recreate the sample's three-panel vertical editorial collage with gold diagonal dividers.
        canvas = Image.new("RGB", (1080, 1920), (18, 14, 20))
        polygons = [
            [(0, 0), (700, 0), (570, 1920), (0, 1920)],
            [(700, 0), (1080, 0), (1080, 900), (640, 1040)],
            [(640, 1060), (1080, 920), (1080, 1920), (570, 1920)],
        ]
        for source, polygon in zip(generated, polygons):
            source = ImageOps.fit(source, (1080, 1920), method=Image.Resampling.LANCZOS)
            mask = Image.new("L", (1080, 1920), 0)
            ImageDraw.Draw(mask).polygon(polygon, fill=255)
            canvas.paste(source, (0, 0), mask)
        draw = ImageDraw.Draw(canvas)
        gold = (222, 181, 105)
        draw.line([(700, 0), (570, 1920)], fill=gold, width=7)
        draw.line([(700, 0), (640, 1040)], fill=gold, width=7)
        draw.line([(640, 1060), (1080, 920)], fill=gold, width=7)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 48)
            small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 27)
        except OSError:
            font, small = ImageFont.load_default(), ImageFont.load_default()
        draw.rounded_rectangle((42, 42, 430, 116), radius=18, fill=(18, 14, 20, 210), outline=gold, width=2)
        draw.text((62, 57), "POPCORN MOLLYWOOD", font=small, fill=(255, 224, 166))
        draw.text((52, 1510), "AI GLAMOUR EDIT", font=font, fill=(255, 220, 155), stroke_width=2, stroke_fill=(35, 20, 15))
        draw.text((55, 1580), "FICTIONAL SOUTH INDIAN FASHION", font=small, fill=(255, 244, 225), stroke_width=1, stroke_fill=(25, 15, 15))
        collage_path = folder / "ai_generated.png"
        canvas.save(collage_path, quality=95)
        brief["media_type"] = "AI_GENERATED_THREE_PANEL_COLLAGE"
        brief["image_files"] = [f"instagram_assets/reel_{index:02d}/ai_portrait_{n}.png" for n in range(1, 4)]
        brief["image_file"] = collage_path.relative_to(ROOT).as_posix()
        brief["character_disclosure"] = "AI-generated fictional adult character; not a real actress or celebrity."
        (QUEUE / f"reel_{index:02d}.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[ok] Generated three fictional-adult fashion portraits and sample-style collage for Reel {index:02d}.")
    manifest["media_source"] = "Gemini AI-generated fictional adult fashion images"
    manifest["image_generation_model"] = MODEL
    manifest["items"] = items
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] Generated {len(items)} original AI image(s).")

if __name__ == "__main__":
    main()
