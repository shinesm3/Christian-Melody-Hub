#!/usr/bin/env python3
"""Generate and publish one original AI fashion portrait per run (single photo, no Reel)."""
from __future__ import annotations
import base64, hashlib, json, os, random, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "ai_hourly_work"
OUT.mkdir(exist_ok=True)
HISTORY = ROOT / "ai_photo_published.json"
GRAPH = os.getenv("INSTAGRAM_GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
VERSION = os.getenv("INSTAGRAM_GRAPH_VERSION", "v25.0")

STYLES = [
    "emerald silk saree with antique gold jewellery, jasmine flowers, Kerala heritage courtyard",
    "ruby-red elegant evening gown, statement earrings, cinematic hotel lounge",
    "midnight-blue saree with silver embroidery, palace corridor editorial portrait",
    "champagne-gold festive outfit, soft curls, rooftop city lights at twilight",
    "deep plum silk saree with zari border, classic South Indian jewellery, warm studio portrait",
    "black-and-gold high-fashion evening ensemble, red-carpet pose, softbox lighting",
    "rose-pink silk saree with floral embroidery, garden courtyard, golden-hour portrait",
    "teal designer lehenga with tasteful beadwork, elegant festive backdrop",
    "ivory kasavu-inspired saree with gold border, brass lamps and lush courtyard",
    "copper-toned contemporary saree with sculptural drape, cinematic editorial lighting",
]

def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing GitHub Actions secret: {name}")
    return value

def read_history():
    if not HISTORY.exists():
        return {"used": [], "posts": []}
    return json.loads(HISTORY.read_text(encoding="utf-8"))

def generate():
    key = required("OPENAI_API_KEY")
    style = random.choice(STYLES)
    prompt = (
        "Create one photorealistic vertical 4:5 fashion-editorial photograph of a clearly adult "
        "fictional South Indian woman, age 25 or older. She must be an original fictional person "
        "and must not resemble Nayanthara or any real actress, celebrity, influencer, or public figure. "
        "South Indian cinema-inspired styling, sophisticated glamour, confident natural pose, "
        + style +
        ". Fully clothed, tasteful non-explicit fashion photography, realistic anatomy and skin texture, "
        "premium editorial lighting, clean composition, no text, no logos, no watermark."
    )
    r = requests.post("https://api.openai.com/v1/images/generations",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model":"gpt-image-1","prompt":prompt,"n":1,"size":"1024x1536",
              "quality":"medium","output_format":"jpeg"}, timeout=300)
    body = r.json()
    if not r.ok or not body.get("data"):
        msg = body.get("error", {}).get("message", "unknown image generation error")
        raise SystemExit(f"OpenAI image generation failed (HTTP {r.status_code}): {msg}")
    path = OUT / "ai_fictional_fashion_portrait.jpg"
    path.write_bytes(base64.b64decode(body["data"][0]["b64_json"]))
    # Visible disclosure remains embedded when the image is reposted.
    with Image.open(path) as source:
        im = source.convert("RGB")
    draw = ImageDraw.Draw(im)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font = ImageFont.truetype(font_path, 20) if Path(font_path).exists() else ImageFont.load_default()
    label = "AI-GENERATED • FICTIONAL CHARACTER"
    box = draw.textbbox((0,0), label, font=font)
    x = max(12, im.width - (box[2]-box[0]) - 28)
    y = max(12, im.height - (box[3]-box[1]) - 28)
    draw.rounded_rectangle((x-10,y-8,im.width-12,im.height-12), radius=8, fill=(0,0,0))
    draw.text((x,y), label, font=font, fill=(255,255,255))
    im.save(path, "JPEG", quality=92)
    return path

def upload_cloudinary(path):
    cloud = required("CLOUDINARY_CLOUD_NAME")
    key, secret = required("CLOUDINARY_API_KEY"), required("CLOUDINARY_API_SECRET")
    with path.open("rb") as f:
        r = requests.post(f"https://api.cloudinary.com/v1_1/{cloud}/image/upload",
            auth=(key,secret), data={"folder":"popcorn-mollywood/ai-hourly-photos"},
            files={"file":(path.name,f,"image/jpeg")}, timeout=180)
    body = r.json()
    if not r.ok or not body.get("secure_url"):
        raise SystemExit(f"Cloudinary upload failed: {body.get('error',{}).get('message',body)}")
    return body["secure_url"]

def publish(image_url):
    user, token = required("INSTAGRAM_USER_ID"), required("INSTAGRAM_ACCESS_TOKEN")
    base = f"{GRAPH}/{VERSION}"
    caption = (
        "Popcorn Mollywood | AI Fashion Edit ✨\n\n"
        "An original fictional AI-generated character. Not a real actress or celebrity.\n\n"
        "#PopcornMollywood #AIGenerated #SouthIndianFashion #MollywoodStyle "
        "#TamilCinemaStyle #FashionEditorial"
    )
    r = requests.post(f"{base}/{user}/media", data={
        "image_url":image_url, "caption":caption, "access_token":token}, timeout=90)
    body = r.json()
    if not r.ok or not body.get("id"):
        raise SystemExit(f"Instagram container creation failed: {body.get('error',{}).get('message',body)}")
    cid = body["id"]
    deadline = time.time()+600
    while time.time()<deadline:
        q = requests.get(f"{base}/{cid}", params={
            "fields":"status_code,status","access_token":token}, timeout=30)
        state = q.json()
        if not q.ok or state.get("status_code") in {"ERROR","EXPIRED"}:
            raise SystemExit(f"Instagram image processing failed: {state}")
        if state.get("status_code") == "FINISHED":
            break
        time.sleep(10)
    else:
        raise SystemExit("Timed out waiting for Instagram image processing")
    r = requests.post(f"{base}/{user}/media_publish",
        data={"creation_id":cid,"access_token":token}, timeout=90)
    body = r.json()
    if not r.ok or not body.get("id"):
        raise SystemExit(f"Instagram publish failed: {body.get('error',{}).get('message',body)}")
    return body["id"], caption

def main():
    history = read_history()
    path = generate()
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha in set(history.get("used",[])):
        raise SystemExit("Generated image duplicate detected; not publishing.")
    image_url = upload_cloudinary(path)
    media_id, caption = publish(image_url)
    history.setdefault("used",[]).append(sha)
    history.setdefault("posts",[]).append({
        "instagram_media_id":media_id,
        "published_at":datetime.now(timezone.utc).isoformat(),
        "image":"ai_fictional_fashion_portrait.jpg",
        "disclosure":"AI-generated fictional adult character",
        "caption":caption
    })
    HISTORY.write_text(json.dumps(history,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"SUCCESS: published one AI-generated photo. Instagram media ID: {media_id}")

if __name__ == "__main__":
    main()
