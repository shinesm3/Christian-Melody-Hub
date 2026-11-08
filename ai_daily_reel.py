#!/usr/bin/env python3
"""Generate a daily set of fictional adult South Indian glamour images and publish a Reel."""
from __future__ import annotations
import base64, os, random, subprocess, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "ai_reel_work"
OUT.mkdir(exist_ok=True)
VIDEO = ROOT / "ai_daily_reel.mp4"
CAPTION = ROOT / "ai_daily_caption.txt"
GRAPH = os.getenv("INSTAGRAM_GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
VERSION = os.getenv("INSTAGRAM_GRAPH_VERSION", "v25.0")
COUNT = int(os.getenv("AI_IMAGE_COUNT", "5"))
COUNT = max(3, min(COUNT, 5))
W, H, FPS, SECONDS = 1080, 1920, 30, 6

STYLES = [
    "a luxurious emerald silk saree with antique gold jewellery, jasmine flowers in her hair, elegant Kerala heritage mansion setting",
    "a modern ruby-red designer gown with tasteful sequins, statement earrings, cinematic hotel lounge lighting",
    "a midnight-blue saree with silver embroidery, sophisticated editorial pose, heritage palace corridor",
    "a champagne-gold contemporary festive outfit, soft curls, rooftop city lights at twilight",
    "a deep plum silk saree with intricate zari border, classic South Indian jewellery, warm studio portrait",
    "a black and gold high-fashion evening ensemble, confident red-carpet pose, dramatic softbox lighting",
    "a rose-pink silk saree with delicate floral embroidery, garden courtyard, golden-hour portrait",
    "a teal designer lehenga with tasteful beadwork, elegant festive event backdrop",
    "an ivory kasavu-inspired saree with gold border, brass lamps and lush courtyard",
    "a copper-toned contemporary saree with sculptural drape, cinematic editorial lighting",
]

def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing GitHub Actions secret: {name}")
    return value

def generate_images():
    key = required("OPENAI_API_KEY")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    date_seed = datetime.now(timezone.utc).strftime("%Y%m%d")
    rng = random.Random(date_seed)
    styles = rng.sample(STYLES, COUNT)
    files = []
    for i, style in enumerate(styles, 1):
        prompt = (
            "Create a photorealistic vertical fashion-editorial portrait of a clearly adult "
            "fictional South Indian woman, age 25 or older, inspired by Tamil and Malayalam "
            "cinema styling but not resembling any real actress or public figure. "
            + style +
            ". Tasteful glamorous fashion, confident elegant pose, fully clothed, "
            "non-explicit, natural anatomy, realistic skin texture, premium film-still "
            "photography, beautifully composed, no text, no logos, no watermark. "
            "Make this woman visually distinct from other images in this collection."
        )
        response = requests.post(
            "https://api.openai.com/v1/images/generations",
            headers=headers,
            json={"model": "gpt-image-2.5-flare", "prompt": prompt, "n": 1,
                  "size": "1024x1536", "quality": "medium", "output_format": "jpeg"},
            timeout=300,
        )
        data = response.json()
        if not response.ok or not data.get("data"):
            message = data.get("error", {}).get("message", "unknown image generation error")
            raise SystemExit(f"Image generation {i} failed (HTTP {response.status_code}): {message}")
        raw = base64.b64decode(data["data"][0]["b64_json"])
        path = OUT / f"ai_character_{i:02d}.jpg"
        path.write_bytes(raw)
        files.append(path)
        print(f"[ok] Generated fictional adult character image {i}/{COUNT}")
    return files

def make_slides(files):
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font = ImageFont.truetype(font_path, 40) if Path(font_path).exists() else ImageFont.load_default()
    slides = []
    for i, path in enumerate(files, 1):
        with Image.open(path) as im:
            frame = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        d.rectangle((0, 1740, W, H), fill=(0, 0, 0, 155))
        frame = Image.alpha_composite(frame.convert("RGBA"), overlay)
        d = ImageDraw.Draw(frame)
        label = "AI-GENERATED FICTIONAL CHARACTER"
        box = d.textbbox((0, 0), label, font=font)
        d.text(((W-(box[2]-box[0]))/2, 1815), label, font=font, fill="white", stroke_width=1, stroke_fill="black")
        target = OUT / f"slide_{i:02d}.jpg"
        frame.convert("RGB").save(target, quality=92)
        slides.append(target)
    return slides

def render_video(slides):
    args = ["ffmpeg", "-y"]
    for slide in slides:
        args += ["-loop", "1", "-t", str(SECONDS), "-i", str(slide)]
    filters = []
    for i in range(len(slides)):
        filters.append(f"[{i}:v]scale={W}:{H},zoompan=z='min(zoom+0.0004,1.06)':d={SECONDS*FPS}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(slides)))
    filters.append(f"{concat}concat=n={len(slides)}:v=1:a=0[vout]")
    subprocess.run(args + ["-filter_complex", ";".join(filters), "-map", "[vout]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS),
        "-t", str(len(slides)*SECONDS), "-movflags", "+faststart", str(VIDEO)],
        check=True, capture_output=True, text=True)

def publish(video_url, caption):
    user, token = required("INSTAGRAM_USER_ID"), required("INSTAGRAM_ACCESS_TOKEN")
    base = f"{GRAPH}/{VERSION}"
    r = requests.post(f"{base}/{user}/media", data={
        "media_type":"REELS", "video_url":video_url, "caption":caption,
        "share_to_feed":"true", "access_token":token}, timeout=60)
    body = r.json()
    if not r.ok or not body.get("id"):
        raise SystemExit(f"Instagram container creation failed: {body.get('error',{}).get('message','unknown error')}")
    cid = body["id"]
    deadline = time.time() + 600
    while time.time() < deadline:
        q = requests.get(f"{base}/{cid}", params={"fields":"status_code,status","access_token":token}, timeout=30)
        state = q.json()
        if not q.ok or state.get("status_code") in {"ERROR","EXPIRED"}:
            raise SystemExit(f"Instagram processing failed: {state}")
        if state.get("status_code") == "FINISHED":
            break
        time.sleep(15)
    else:
        raise SystemExit("Timed out waiting for Instagram video processing")
    r = requests.post(f"{base}/{user}/media_publish", data={"creation_id":cid,"access_token":token}, timeout=60)
    body = r.json()
    if not r.ok or not body.get("id"):
        raise SystemExit(f"Instagram publish failed: {body.get('error',{}).get('message','unknown error')}")
    return body["id"]

def main():
    files = generate_images()
    slides = make_slides(files)
    render_video(slides)
    date = datetime.now(timezone.utc).strftime("%d %b %Y")
    caption = (
        f"Popcorn Mollywood | AI Glamour Edit • {date}\n\n"
        "Featuring fictional, AI-generated adult characters inspired by Tamil and Malayalam fashion and cinema aesthetics. "
        "These are not real actresses or celebrity photographs.\n\n"
        "#PopcornMollywood #AIGenerated #TamilCinema #MalayalamCinema #SouthIndianFashion #AIGlamour"
    )
    CAPTION.write_text(caption, encoding="utf-8")
    cloud, key, secret = required("CLOUDINARY_CLOUD_NAME"), required("CLOUDINARY_API_KEY"), required("CLOUDINARY_API_SECRET")
    endpoint = f"https://api.cloudinary.com/v1_1/{cloud}/video/upload"
    with VIDEO.open("rb") as stream:
        r = requests.post(endpoint, auth=(key,secret), data={"folder":"popcorn-mollywood/ai-reels"},
                          files={"file":(VIDEO.name,stream,"video/mp4")}, timeout=300)
    body = r.json()
    if not r.ok or not body.get("secure_url"):
        raise SystemExit(f"Cloudinary upload failed: {body.get('error',{}).get('message','unknown error')}")
    media_id = publish(body["secure_url"], caption)
    print(f"SUCCESS: published AI-generated Reel. Instagram media ID: {media_id}")

if __name__ == "__main__":
    main()
