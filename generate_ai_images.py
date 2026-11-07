#!/usr/bin/env python3
"""Generate one separate AI glamour portrait per Reel using Pollinations."""
from __future__ import annotations
import json
import os
import random
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "review_queue"
ASSETS = ROOT / "instagram_assets"
API_BASE = "https://gen.pollinations.ai"
MODEL = os.getenv("POLLINATIONS_IMAGE_MODEL", "flux")


def main() -> None:
    key = os.getenv("POLLINATIONS_API_KEY", "").strip()
    if not key:
        raise SystemExit("POLLINATIONS_API_KEY is missing. Add it under GitHub Settings > Secrets and variables > Actions.")

    manifest_path = QUEUE / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit("Review manifest not found. Run instagram_review.py prepare first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest.get("items", [])
    if not items:
        raise SystemExit("No Reel briefs found in manifest.")

    actresses = [
        "Nayanthara",
        "Nithya Menen",
        "Namitha",
        "Manju Warrier",
        "Parvathy Thiruvothu",
        "Aishwarya Lekshmi",
        "Anusree",
        "Mamta Mohandas",
    ]
    # One portrait per Reel; rotate the featured actress deterministically by run date/index.
    for index, brief in enumerate(items, 1):
        folder = ASSETS / f"reel_{index:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        for stale in folder.glob("pixabay_*.mp4"):
            stale.unlink(missing_ok=True)

        seed_text = f"{manifest.get('date', '')}-{manifest.get('created_at', '')}-{index}-{brief.get('title_en', '')}"
        seed = sum(ord(ch) for ch in seed_text)
        actress = actresses[seed % len(actresses)]
        direction = brief.get("visual_prompt") or brief.get("title_en") or "premium Malayalam cinema fashion editorial"
        prompt = (
            f"Create a photorealistic, tasteful AI fan-art fashion portrait depicting Malayalam actress {actress}. "
            "A respectful, non-explicit celebrity fashion editorial, elegant confident expression, premium "
            "South Indian styling, beautiful saree or sophisticated contemporary couture, tasteful blouse, "
            "traditional jewellery, natural makeup, realistic skin texture, cinematic soft lighting, "
            "luxury editorial photography, shallow depth of field. Adult woman, fully clothed, no nudity, "
            "no lingerie, no sexualized pose. Single person, single standalone portrait, vertical composition, "
            "no collage, no panels, no text, no watermark, no logos. Clearly label the published post as "
            "AI-generated fan art, not an authentic photograph or endorsement. Creative direction: "
            f"{direction}. "
            "Keep the face recognizable as the named public figure, while avoiding any claim this is a real photo."
        )
        url = f"{API_BASE}/image/{quote(prompt, safe='')}"
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {key}"},
            params={"model": MODEL, "width": 1024, "height": 1536, "nologo": "true"},
            timeout=240,
        )
        if not response.ok:
            raise SystemExit(
                f"Pollinations image generation failed for Reel {index:02d} "
                f"(HTTP {response.status_code}): {response.text[:1000]}"
            )
        if not response.headers.get("content-type", "").lower().startswith("image/"):
            raise SystemExit("Pollinations returned a non-image response; check model access and API key.")
        image_path = folder / "ai_generated.png"
        image_path.write_bytes(response.content)
        if len(response.content) < 30_000:
            raise SystemExit(f"Generated image for Reel {index:02d} is unexpectedly small.")
        with Image.open(image_path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            # Render pipeline expects one portrait file; normalize to 2:3 source ratio.
            im = ImageOps.fit(im, (1024, 1536), method=Image.Resampling.LANCZOS)
            im.save(image_path, format="PNG", optimize=True)

        brief["media_type"] = "AI_GENERATED_SINGLE_CELEBRITY_FAN_ART_PORTRAIT"
        brief["image_file"] = image_path.relative_to(ROOT).as_posix()
        brief["featured_actress"] = actress
        brief["character_disclosure"] = (
            f"AI-generated fan art depicting {actress}; not an authentic photograph or endorsement."
        )
        (QUEUE / f"reel_{index:02d}.json").write_text(
            json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[ok] Generated one separate AI fan-art portrait for Reel {index:02d}: {actress}")

    manifest["media_source"] = "Pollinations AI-generated single celebrity fan-art portrait"
    manifest["image_generation_model"] = MODEL
    manifest["items"] = items
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] Generated {len(items)} separate portrait(s).")


if __name__ == "__main__":
    main()
