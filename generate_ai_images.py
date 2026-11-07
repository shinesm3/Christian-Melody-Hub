#!/usr/bin/env python3
"""Generate one separate AI fan-art portrait of a Malayalam film actress per Reel."""
from __future__ import annotations
import json
import os
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "review_queue"
ASSETS = ROOT / "instagram_assets"
API_BASE = "https://gen.pollinations.ai"
MODEL = os.getenv("POLLINATIONS_IMAGE_MODEL", "flux")

# Public film actresses; choose one per Reel. Portraits are fan art, not official images.
ACTRESSES = [
    "Manju Warrier",
    "Aishwarya Lekshmi",
    "Kalyani Priyadarshan",
    "Mamitha Baiju",
    "Anaswara Rajan",
    "Nayanthara",
    "Parvathy Thiruvothu",
    "Nazriya Nazim",
    "Anna Ben",
    "Keerthy Suresh",
]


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

    run_number = int(os.getenv("GITHUB_RUN_NUMBER", "1"))
    for index, brief in enumerate(items, 1):
        # Deterministic rotation: each new Actions run selects the next actress.
        actress = ACTRESSES[(run_number - 1) % len(ACTRESSES)]

        folder = ASSETS / f"reel_{index:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        for stale in folder.glob("pixabay_*.mp4"):
            stale.unlink(missing_ok=True)

        direction = brief.get("visual_prompt") or brief.get("title_en") or "premium South Indian fashion editorial"
        looks = [
            "an elegant Kerala kasavu saree with antique gold jewellery in a heritage courtyard",
            "a rich jewel-tone silk saree in a softly lit traditional Kerala home",
            "a sophisticated contemporary designer saree on a luxury rooftop at golden hour",
            "a tasteful modern South Indian couture look in a cinematic studio portrait",
        ]
        look = looks[(run_number - 1) % len(looks)]
        image_path = folder / "ai_generated.png"
        image_path.unlink(missing_ok=True)  # Never reuse a previous run's portrait.
        prompt = (
            f"Create a high-quality, photorealistic AI fan-art fashion portrait depicting Malayalam film actress {actress}. "
            f"Make the subject recognizably resemble the named adult public figure, with a respectful, flattering likeness. "
            f"Style: {look}. Glamorous but tasteful fashion-editorial styling, fully clothed, elegant confident pose, "
            "natural makeup, realistic skin texture, premium jewellery, cinematic soft lighting and shallow depth of field. "
            "No nudity, no lingerie, no sexualized pose, no misleading endorsement, no brand logos, no text or watermark. "
            "One person, one standalone portrait, vertical composition, no collage, no panels. "
            f"Additional creative direction: {direction}. This is unofficial AI-generated fan art, not a real photograph. "
            f"Variation seed {run_number * 1000 + index}; create a fresh, distinct composition."
        )
        url = f"{API_BASE}/image/{quote(prompt, safe='')}"
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {key}"},
            params={"model": MODEL, "width": 1024, "height": 1536, "nologo": "true", "seed": run_number * 1000 + index},
            timeout=240,
        )
        if not response.ok:
            raise SystemExit(
                f"Pollinations image generation failed for Reel {index:02d} "
                f"(HTTP {response.status_code}): {response.text[:1000]}"
            )
        if not response.headers.get("content-type", "").lower().startswith("image/"):
            raise SystemExit("Pollinations returned a non-image response; check model access and API key.")
        image_path.write_bytes(response.content)
        if len(response.content) < 30_000:
            raise SystemExit(f"Generated image for Reel {index:02d} is unexpectedly small.")
        with Image.open(image_path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im = ImageOps.fit(im, (1024, 1536), method=Image.Resampling.LANCZOS)
            im.save(image_path, format="PNG", optimize=True)

        brief["featured_actress"] = actress
        brief["media_type"] = "AI_GENERATED_FAN_ART"
        brief["image_file"] = image_path.relative_to(ROOT).as_posix()
        brief["character_disclosure"] = f"AI-generated fan art of {actress}. Unofficial; not endorsed by or affiliated with the actress."
        brief["caption_ml"] = f"{actress} ✨ AI സൃഷ്ടിച്ച ഫാൻ ആർട്ട് പോർട്രെയ്റ്റ്."
        tags = brief.get("hashtags", [])
        if not isinstance(tags, list):
            tags = []
        brief["hashtags"] = list(dict.fromkeys(tags + ["#AIGenerated", "#FanArt", "#" + actress.replace(" ", "")]))
        (QUEUE / f"reel_{index:02d}.json").write_text(
            json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[ok] Generated one separate AI fan-art portrait featuring {actress} for Reel {index:02d}.")

    manifest["media_source"] = "Pollinations AI-generated Malayalam actress fan-art portrait"
    manifest["image_generation_model"] = MODEL
    manifest["items"] = items
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] Generated {len(items)} separate actress fan-art portrait(s).")


if __name__ == "__main__":
    main()
