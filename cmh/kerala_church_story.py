"""Local preview pipeline for a sourced, non-repeating Kerala church story Short.

Preview-only by design. It never connects to YouTube or updates series history.
New church records must be researched and added to kerala_churches.json first.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "work_kerala_church"
BANK = HERE / "kerala_churches.json"
STATE = OUT / "series_state.json"

sys.path.insert(0, str(HERE))
import quiz_short as quiz  # noqa: E402
import church_photo  # noqa: E402

W, H = 1080, 1920
SUBSCRIBE_CTA = (
    "കേരളത്തിലെ പൈതൃക ദേവാലയങ്ങളുടെ കൂടുതൽ കഥകൾക്കായി "
    "ക്രിസ്ത്യൻ മെലഡി ഹബ് ചാനൽ സബ്സ്ക്രൈബ് ചെയ്യൂ."
)
STYLE = (
    "premium hand-painted historical animation, Kerala coastal heritage, cinematic watercolor and 2D animation, "
    "warm natural daylight, richly detailed period-appropriate setting, cohesive character design, "
    "vertical 9:16 frame, no text, no watermark, "
)


def load_local_env():
    """Read the existing local voice settings without printing secret values."""
    env_file = ROOT / ".env.local"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def key(text):
    return re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", text.casefold())


def choose_record(requested_id=None):
    bank = json.loads(BANK.read_text(encoding="utf-8"))
    if requested_id:
        matches = [c for c in bank["churches"] if c["id"] == requested_id]
        if not matches:
            raise ValueError(f"Church ID not found in {BANK.name}: {requested_id}")
        return bank["series"], matches[0]

    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    used = set(state.get("uploaded_church_ids", [])) | set(state.get("previewed_church_ids", []))
    available = [c for c in bank["churches"] if c["id"] not in used]
    if not available:
        raise RuntimeError("All curated churches are used. Add and source new records before creating more episodes.")
    return bank["series"], available[0]


def make_prompt(church):
    facts = "\n".join(f"- {fact}" for fact in church["verified_facts"])
    sources = "\n".join(f"- {s['title']}: {s['url']}" for s in church["sources"])
    return f"""Create one respectful, engaging Malayalam animated-history YouTube Short for Christian Melody Hub.
Church: {church['name']}, {church['location']} (district: {church['district']}).
Episode angle: {church['episode_angle']}.
Use ONLY these researched facts; do not add dates, quotations, motives, miracles, dialogue, legends, or details not listed:
{facts}
Editorial caution: {church['caution']}
Source links for the description and review packet:
{sources}

Write natural, detailed spoken Malayalam in Malayalam script, aiming for approximately 65-220 whitespace-separated words total. Use the verified dates, location, historic changes, and architectural or festival details in a clear chronological story. Attribute dates and traditions to the named sources and never invent unlisted facts. Tell a compact story with a strong first-line hook, chronological flow, and a gentle closing thought. Make clear the dates are according to the cited Kerala Tourism records. Do not preach at other faiths, sensationalize colonial history, or invent a witness's perspective.
Return JSON only with keys: title_ml (maximum 60 Malayalam characters), scenes (exactly 4 objects, each with narration_ml in Malayalam script), hashtags (3-5 short tags). Do not return a separate full narration field and do not include the subscribe sentence; Python will append the required outro.
Do not invent or describe replacement church pictures. The video will show the actual church photograph supplied for this church ID throughout.
"""


def request_story_json(prompt):
    last_error = None
    models = [x.strip() for x in os.getenv(
        "GEMINI_MODELS", "gemini-2.5-flash,gemini-3.5-flash-lite,gemini-3.8-flash"
    ).split(",") if x.strip()]
    key_value = os.getenv("GEMINI_API_KEY", "").strip()
    if key_value:
        for model in models:
            for attempt in range(2):
                try:
                    response = requests.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                        params={"key": key_value},
                        json={"contents": [{"parts": [{"text": prompt}]}],
                              "generationConfig": {"responseMimeType": "application/json", "temperature": 0.55}},
                        timeout=90,
                    )
                    if response.ok:
                        payload = json.loads(response.json()["candidates"][0]["content"]["parts"][0]["text"])
                        return payload[0] if isinstance(payload, list) else payload
                    last_error = f"Gemini {model}: HTTP {response.status_code} {response.text[:300]}"
                    if response.status_code not in (408, 429, 500, 502, 503, 504):
                        break
                except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
                    last_error = f"Gemini {model}: {exc}"
                if attempt == 0:
                    import time
                    time.sleep(5)

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            response = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={"model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
                      "messages": [{"role": "user", "content": prompt}],
                      "response_format": {"type": "json_object"},
                      "max_completion_tokens": 8192, "reasoning_effort": "low"},
                timeout=90,
            )
            response.raise_for_status()
            return json.loads(response.json()["choices"][0]["message"]["content"])
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
            last_error = f"Groq: {exc}"
    raise RuntimeError(f"No story model returned usable JSON. {last_error or 'Set GEMINI_API_KEY or GROQ_API_KEY.'}")


def generate(church):
    prompt = make_prompt(church)
    for attempt in range(1, 4):
        item = request_story_json(prompt)
        failures = []
        if not isinstance(item, dict):
            print(f"Story validation attempt {attempt}/3: invalid response type {type(item).__name__}; retrying.", flush=True)
            prompt += "\nReturn a single JSON object, not a list or plain text."
            continue

        scenes = item.get("scenes")
        if not isinstance(scenes, list):
            scenes = []
            failures.append("scenes is not a JSON array")
        scene_count = len(scenes)
        if scene_count != 4:
            failures.append(f"expected exactly 4 scenes, received {scene_count}")

        normalized_scenes = []
        for index, scene in enumerate(scenes, start=1):
            if not isinstance(scene, dict):
                failures.append(f"scene {index} is not a JSON object")
                continue
            text = " ".join(str(scene.get("narration_ml", "")).split())
            if not text:
                failures.append(f"scene {index} narration_ml is empty")
            elif not re.search(r"[\u0d00-\u0d7f]", text):
                failures.append(f"scene {index} narration_ml contains no Malayalam characters")
            normalized_scenes.append({"narration_ml": text})

        if not item.get("title_ml") or not re.search(r"[\u0d00-\u0d7f]", str(item.get("title_ml", ""))):
            failures.append("title_ml is missing or has no Malayalam characters")
        if len(normalized_scenes) == 4 and all(s["narration_ml"] for s in normalized_scenes):
            last = normalized_scenes[-1]["narration_ml"]
            if not key(last).endswith(key(SUBSCRIBE_CTA)):
                normalized_scenes[-1]["narration_ml"] = (last + " " + SUBSCRIBE_CTA).strip()
            narration_ml = " ".join(s["narration_ml"] for s in normalized_scenes)
        else:
            narration_ml = " ".join(s["narration_ml"] for s in normalized_scenes)

        word_count = len(narration_ml.split())
        if not 65 <= word_count <= 220:
            failures.append(f"narration word count {word_count} is outside 65-220")
        if not key(narration_ml).endswith(key(SUBSCRIBE_CTA)):
            failures.append("required subscribe outro is missing at the end of narration")

        print(
            f"Story validation attempt {attempt}/3: words={word_count}, "
            f"scenes={scene_count}, failures={'; '.join(failures) if failures else 'none'}",
            flush=True,
        )
        if not failures:
            item["scenes"] = normalized_scenes
            item["narration_ml"] = narration_ml
            return item

        prompt += (
            "\nThe previous response failed validation: " + "; ".join(failures)
            + ". Return four complete Malayalam narration_ml scene objects and a Malayalam title_ml. "
              "Do not return a separate narration field or subscribe outro; Python adds the outro."
        )

    raise RuntimeError("Story validation failed after three generation attempts; no video was rendered.")


def run(command):
    subprocess.run([str(part) for part in command], check=True)


def fetch_church_photo(church, output):
    """Use this church's exact verified photograph; never draw a generic substitute."""
    photo = church.get("church_image") or {}
    required = ("image_url", "source_page", "author", "license")
    missing = [field for field in required if not str(photo.get(field, "")).strip()]
    if missing:
        raise RuntimeError(
            f"No verified real church photo for {church['id']}. Add church_image fields: "
            + ", ".join(missing)
        )
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Christian-Melody-Hub/1.0 (+https://github.com/shinesm3/Christian-Melody-Hub)",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    })
    retry = Retry(
        total=5, connect=5, read=5, status=5,
        backoff_factor=3, status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    response = session.get(photo["image_url"], timeout=90)
    response.raise_for_status()
    from io import BytesIO
    image = ImageOps.exif_transpose(Image.open(BytesIO(response.content))).convert("RGB")
    if image.width < 800 or image.height < 1000:
        raise RuntimeError(f"Church photograph is too small: {image.width}x{image.height}")
    # Preserve the complete real church photograph in the vertical frame.
    # A blurred, darkened copy fills the background; the original photo remains
    # fully visible in front so the church facade is never cropped away.
    background = ImageOps.fit(
        image, (W, H), method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5)
    ).filter(ImageFilter.GaussianBlur(radius=34))
    background = ImageEnhance.Brightness(background).enhance(0.48)
    foreground = ImageOps.contain(
        image, (W, H), method=Image.Resampling.LANCZOS
    )
    canvas = background.convert("RGB")
    offset = ((W - foreground.width) // 2, (H - foreground.height) // 2)
    canvas.paste(foreground, offset)
    canvas.save(output, "JPEG", quality=95, optimize=True)
    return {
        "source_page": photo["source_page"],
        "author": photo["author"],
        "license": photo["license"],
        "changes": "Cropped to 9:16 and animated with slow pan and zoom.",
    }


def caption_font(size):
    candidates = [
        Path(os.getenv("MALAYALAM_FONT", "")),
        Path(r"C:\Windows\Fonts\Nirmala.ttf"),
        Path(r"C:\Windows\Fonts\NirmalaUI.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf"),
    ]
    for candidate in candidates:
        if str(candidate) and candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size, layout_engine=ImageFont.Layout.RAQM)
            except OSError:
                pass
    raise RuntimeError("Malayalam font missing. Install Nirmala UI on Windows or Noto Sans Malayalam on Linux.")


def wrap_text(draw, text, font, max_width):
    lines, current = [], ""
    for word in text.split():
        trial = (current + " " + word).strip()
        if current and draw.textlength(trial, font=font) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def caption_png(text, output):
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    top = int(H * 0.69)
    for y in range(top, H):
        alpha = int(190 * (y - top) / max(H - top, 1))
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    font = caption_font(48)
    lines = wrap_text(draw, text, font, int(W * 0.84))
    gap = 66
    y = int(H * 0.78) - gap * (len(lines) - 1) // 2
    for line in lines:
        width = draw.textlength(line, font=font)
        draw.text(((W - width) / 2, y), line, font=font, fill="white", stroke_width=3,
                  stroke_fill=(0, 0, 0, 255))
        y += gap
    canvas.save(output)


def header_png(title, location, output):
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((55, 70, W - 55, 300), radius=36, fill=(8, 28, 47, 218),
                           outline=(244, 194, 103, 235), width=3)
    title_font, place_font = caption_font(46), caption_font(30)
    lines = wrap_text(draw, title, title_font, W - 170)[:2]
    y = 100 if len(lines) == 1 else 82
    for line in lines:
        width = draw.textlength(line, font=title_font)
        draw.text(((W - width) / 2, y), line, font=title_font, fill="white",
                  stroke_width=2, stroke_fill=(0, 0, 0, 255))
        y += 58
    width = draw.textlength(location, font=place_font)
    draw.text(((W - width) / 2, 235), location, font=place_font,
              fill=(255, 220, 151, 255))
    canvas.save(output)


def subscribe_png(output):
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Main outro panel
    draw.rounded_rectangle(
        (65, 570, W - 65, 1240),
        radius=46,
        fill=(5, 22, 42, 238),
        outline=(244, 194, 103, 245),
        width=4,
    )

    # Keep the channel's official English name as the visual brand.
    brand = "Christian Melody Hub"
    brand_font = caption_font(48)
    brand_width = draw.textlength(brand, font=brand_font)
    draw.text(
        ((W - brand_width) / 2, 680),
        brand,
        font=brand_font,
        fill=(255, 220, 151, 255),
    )

    # Malayalam message, split into short lines to avoid wrapping or clipping.
    body_font = caption_font(43)
    lines = [
        "കേരളത്തിലെ പൈതൃക ദേവാലയങ്ങളുടെ",
        "കൂടുതൽ കഥകൾക്കായി",
        "ക്രിസ്ത്യൻ മെലഡി ഹബ് ചാനൽ",
        "സബ്സ്ക്രൈബ് ചെയ്യൂ",
    ]

    y = 805
    line_gap = 76
    for line in lines:
        width = draw.textlength(line, font=body_font)
        draw.text(
            ((W - width) / 2, y),
            line,
            font=body_font,
            fill="white",
            stroke_width=2,
            stroke_fill=(0, 0, 0, 255),
        )
        y += line_gap

    # Subscribe button
    draw.rounded_rectangle(
        (265, 1120, 815, 1220),
        radius=48,
        fill=(190, 38, 48, 255),
    )
    button = "SUBSCRIBE"
    button_font = caption_font(36)
    button_width = draw.textlength(button, font=button_font)
    draw.text(
        ((W - button_width) / 2, 1148),
        button,
        font=button_font,
        fill="white",
    )

    canvas.save(output)


def make_clip(index, image_path, narration, audio_seconds, output, title=None, location=None, subscribe=False):
    duration = audio_seconds + 0.8
    words = narration.split()
    chunks = [" ".join(words[i:i + 6]) for i in range(0, len(words), 6)]
    total_chars = sum(len(chunk) for chunk in chunks) or 1
    start, available = 0.2, max(audio_seconds - 0.2, 0.5)
    timed = []
    for chunk in chunks:
        end = start + available * len(chunk) / total_chars
        timed.append((start, end, chunk))
        start = end
    timed[-1] = (timed[-1][0], duration - 0.25, timed[-1][2])
    overlays = []
    for number, (begin, end, chunk) in enumerate(timed):
        png = OUT / f"caption_{index:02d}_{number:02d}.png"
        caption_png(chunk, png)
        overlays.append((begin, end, png))
    if title:
        png = OUT / f"title_{index:02d}.png"
        header_png(title, location or "", png)
        overlays.append((0.0, min(5.0, duration - 0.2), png))
    if subscribe:
        png = OUT / f"subscribe_{index:02d}.png"
        subscribe_png(png)
        overlays.append((max(0.0, duration - 4.8), duration - 0.2, png))
    frames = int(duration * 25)
    zoom = "z='min(zoom+0.0003,1.05)'" if index % 2 == 0 else "z='if(eq(on,1),1.05,max(zoom-0.0003,1.0))'"
    filter_graph = (f"[0:v]scale=2400:4267:force_original_aspect_ratio=increase,crop=2400:4267,"
                    f"zoompan={zoom}:d={frames}:x='iw/2-(iw/zoom/2)':"
                    f"y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=25,setsar=1[v0]")
    for number, (begin, end, png) in enumerate(overlays):
        filter_graph += f";[v{number}][{number + 1}:v]overlay=enable='between(t,{begin:.2f},{end:.2f})'[v{number + 1}]"
    filter_graph += f";[v{len(overlays)}]fade=t=in:st=0:d=0.45,fade=t=out:st={duration - 0.45:.2f}:d=0.45[vout]"
    command = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", image_path]
    for _, _, png in overlays:
        command += ["-i", png]
    command += ["-filter_complex", filter_graph, "-map", "[vout]", "-t", f"{duration:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "25", output]
    run(command)


def render_preview(church_id=None):
    load_local_env()
    if not os.getenv("GEMINI_API_KEY", "").strip() and not os.getenv("GROQ_API_KEY", "").strip():
        raise RuntimeError("Set GEMINI_API_KEY or GROQ_API_KEY in .env.local before generating a story.")
    series, church = choose_record(church_id)
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Preparing preview: {church['name']} | {church['district']}", flush=True)
    global _CURRENT_CHURCH
    _CURRENT_CHURCH = church
    photos = church_photo.resolve_photos(church)
    story = generate(church)
    voice = quiz.Voice()  # Keep the existing IndicF5 reference voice.

    images, audios, image_credits = [], [], []
    for index, scene in enumerate(story["scenes"], start=1):
        image_path = OUT / f"church_scene_{index:02d}.png"
        image_credits.append(church_photo.make_scene(church, index, image_path, photos=photos, credit_font=caption_font(30)))
        audio_path = OUT / f"narration_{index:02d}.wav"
        seconds = voice.speak(scene["narration_ml"], audio_path)
        images.append(image_path)
        audios.append((audio_path, seconds))
        print(f"Scene {index}/4: real church photo and cloned narration ready ({seconds:.1f}s)", flush=True)

    clips = []
    for index, (scene, audio, image) in enumerate(zip(story["scenes"], audios, images)):
        clip = OUT / f"clip_{index:02d}.mp4"
        make_clip(index, image, scene["narration_ml"], audio[1], clip,
                  title=story["title_ml"] if index == 0 else None,
                  location=f"{church['location']} · {church['district']}" if index == 0 else None,
                  subscribe=index == len(story["scenes"]) - 1)
        clips.append(clip)

    concat = OUT / "clips.txt"
    concat.write_text("\n".join(f"file '{p.resolve()}'" for p in clips), encoding="utf-8")
    silent = OUT / "animation.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat,
         "-c", "copy", silent])

    # Keep voice pauses aligned with the scene transitions.
    silence = OUT / "pause.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
         "-t", "0.8", "-c:a", "pcm_s16le", silence])
    audio_list = OUT / "audio.txt"
    entries = []
    for audio_path, _ in audios:
        entries.extend([f"file '{audio_path.resolve()}'", f"file '{silence.resolve()}'"])
    audio_list.write_text("\n".join(entries), encoding="utf-8")
    narration = OUT / "narration.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", audio_list,
         "-c", "copy", narration])

    final = OUT / "kerala_church_story_preview.mp4"
    bgm = os.getenv("CMH_CHURCH_MUSIC", "").strip()
    duration = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", narration], text=True
    ).strip())
    music = OUT / "ambient_music.wav"
    if bgm and Path(bgm).is_file():
        music_input = ["-stream_loop", "-1", "-i", bgm]
    else:
        # Reuse the project's gentle, original chord-bed generator when no licensed track is supplied.
        quiz.music(duration, music)
        music_input = ["-i", music]
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", narration, *music_input,
         "-filter_complex",
         "[1:a]volume=1.8,asplit=2[voice_sc][voice_mix];"
         "[2:a]volume=1.3[bed];[bed][voice_sc]sidechaincompress=threshold=0.025:ratio=7:attack=80:release=650[duck];"
         "[voice_mix][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=10[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", final])

    total_seconds = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", final], text=True
    ).strip())
    if total_seconds > 180:
        raise RuntimeError(f"Preview is {total_seconds:.0f}s; exceeds the 3-minute Shorts limit.")
    report = {
        "series": series,
        "church_id": church["id"],
        "church": church["name"],
        "district": church["district"],
        "location": church["location"],
        "title_ml": story["title_ml"],
        "narration_ml": story["narration_ml"],
        "subscribe_outro_ml": SUBSCRIBE_CTA,
        "sources": church["sources"],
        "church_photos": image_credits,
        "editorial_caution": church["caution"],
        "duration_seconds": round(total_seconds, 2),
        "frame": "1080x1920",
        "voice": "Existing IndicF5 cloned voice",
        "upload": "Not uploaded to YouTube; GitHub review artifact only",
        "file": str(final.resolve()),
    }
    (OUT / "review_packet.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    previewed = set(state.get("previewed_church_ids", []))
    previewed.add(church["id"])
    state["previewed_church_ids"] = sorted(previewed)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PREVIEW READY (not uploaded): {final.resolve()}", flush=True)
    print(f"Review packet: {(OUT / 'review_packet.json').resolve()}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Create a source-backed animated Kerala church-history Short.")
    parser.add_argument("--church-id", help="Optional curated church ID; defaults to the first not-yet-uploaded record.")
    parser.add_argument("--preview", action="store_true", help="Render a review file; this tool never uploads.")
    args = parser.parse_args()
    if not args.preview:
        parser.error("--preview is required; uploading is intentionally not implemented in this draft.")
    render_preview(args.church_id)


if __name__ == "__main__":
    main()

