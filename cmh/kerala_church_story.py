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
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "work_kerala_church"
BANK = HERE / "kerala_churches.json"
STATE = OUT / "series_state.json"

sys.path.insert(0, str(HERE))
import quiz_short as quiz  # noqa: E402

W, H = 1080, 1920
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

Write natural spoken Malayalam in Malayalam script, 85-115 words total. Tell a compact story with a strong first-line hook, chronological flow, and a gentle closing thought. Make clear the dates are according to the cited Kerala Tourism records. Do not preach at other faiths, sensationalize colonial history, or invent a witness's perspective.
Return JSON only with keys: title_ml (maximum 60 Malayalam characters), narration, scenes (exactly 4 objects, each with narration and image_prompt), hashtags (3-5 short tags).
Each scene's narration must be a consecutive, exact part of narration, preserving the order. The four scene narrations joined with no inserted words must equal narration.
The four image prompts must describe different, visually specific scenes grounded in the facts. Use a coherent premium illustrated historical-animation style; Kerala coastal setting, period-appropriate architecture and clothing, expressive but respectful composition, no text, no logos, no watermark. Do not depict a real person speaking words that are not in the record. For Vasco da Gama, show only a historically illustrative, non-photorealistic depiction and no invented personal interaction.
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
    for attempt in range(3):
        item = request_story_json(prompt)
        if not isinstance(item, dict):
            prompt += "\nReturn a single JSON object, not a list or plain text."
            continue
        scenes = item.get("scenes", [])
        narration = str(item.get("narration", "")).strip() if isinstance(item, dict) else ""
        if not (
            item.get("title_ml")
            and re.search(r"[\u0d00-\u0d7f]", narration)
            and 65 <= len(narration.split()) <= 140
            and len(scenes) == 4
            and all(re.search(r"[\u0d00-\u0d7f]", str(s.get("narration", ""))) and s.get("image_prompt") for s in scenes)
        ):
            prompt += "\nThe prior JSON was invalid. Return a complete valid response meeting every requirement."
            continue
        joined = "".join(str(s["narration"]) for s in scenes)
        if key(joined) != key(narration):
            prompt += "\nThe four scene narrations must exactly reproduce the full narration in order. Fix that."
            continue
        item["narration"] = narration
        return item
    raise RuntimeError("Story validation failed after three generation attempts; no video was rendered.")


def run(command):
    subprocess.run([str(part) for part in command], check=True)


def fetch_scene(prompt, output, scene_index=0):
    """Paint an original Kerala-coast illustration; no external image API is required."""
    import math
    import random
    rng = random.Random(4100 + scene_index)
    image = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(image)

    # Warm cinematic sky gradient, calm sea and distant hills.
    top = [(16, 34, 70), (30, 65, 105), (96, 119, 143), (244, 173, 112)]
    for y in range(H):
        t = y / H * (len(top) - 1)
        i, f = int(t), t % 1
        c1, c2 = top[min(i, len(top)-1)], top[min(i+1, len(top)-1)]
        color = tuple(round(c1[k] * (1-f) + c2[k] * f) for k in range(3))
        draw.line((0, y, W, y), fill=color)

    # Sun glow, soft clouds, sea and layered shore.
    sun_x, sun_y = (250 if scene_index % 2 == 0 else 810), 475
    for radius, alpha in [(260, 20), (190, 26), (120, 34)]:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((sun_x-radius, sun_y-radius, sun_x+radius, sun_y+radius),
                   fill=(255, 212, 148, alpha))
        image = Image.alpha_composite(image.convert("RGBA"), glow)
        draw = ImageDraw.Draw(image)
    draw.ellipse((sun_x-70, sun_y-70, sun_x+70, sun_y+70), fill=(255, 224, 166, 235))
    for cloud_x, cloud_y, scale in [(230, 315, 1), (770, 390, .8), (530, 235, .58)]:
        cloud = (246, 221, 199, 105)
        for dx, dy, rx, ry in [(-52, 8, 58, 20), (-8, -8, 62, 26), (46, 7, 56, 19)]:
            draw.ellipse((cloud_x+(dx-rx)*scale, cloud_y+(dy-ry)*scale,
                          cloud_x+(dx+rx)*scale, cloud_y+(dy+ry)*scale), fill=cloud)

    waterline = 1110
    draw.polygon([(0, 970), (150, 920), (300, 972), (480, 895), (650, 965),
                  (820, 905), (1080, 950), (1080, 1220), (0, 1220)], fill=(35, 72, 91, 230))
    draw.rectangle((0, waterline, W, H), fill=(28, 82, 103, 255))
    for row in range(40):
        y = waterline + 22 + row * 19
        for col in range(8):
            x = rng.randint(0, W)
            length = rng.randint(22, 115)
            draw.line((x, y, min(W, x+length), y+rng.randint(-2, 2)),
                      fill=(102, 160, 166, rng.randint(70, 155)), width=rng.choice([2,3,4]))
    draw.polygon([(0, 1335), (200, 1290), (360, 1365), (570, 1295),
                  (770, 1360), (1080, 1280), (1080, 1920), (0, 1920)], fill=(24, 52, 54, 255))

    # Illustrative church silhouette: a respectful visual motif, not a claim of exact reconstruction.
    cx = 565 if scene_index != 2 else 350
    base_y = 1330
    wall = (220, 197, 160, 255) if scene_index != 0 else (158, 116, 75, 255)
    shade = (116, 91, 74, 255)
    draw.polygon([(cx-245,base_y),(cx-210,950),(cx+205,950),(cx+240,base_y)], fill=wall)
    draw.polygon([(cx-250,965),(cx-232,910),(cx+225,910),(cx+248,965)], fill=shade)
    draw.polygon([(cx-205,950),(cx,815),(cx+205,950)], fill=(177,143,107,255))
    draw.line((cx-220,944,cx,820,cx+220,944), fill=(246,220,177,255), width=12)
    # Bell tower and cross.
    tower_top = 690 if scene_index in (1,3) else 735
    draw.rectangle((cx-70,tower_top+100,cx+70,955), fill=(207,181,143,255))
    draw.polygon([(cx-92,tower_top+110),(cx,tower_top),(cx+92,tower_top+110)], fill=(111,87,74,255))
    draw.arc((cx-43,tower_top+135,cx+43,tower_top+246), 180, 360, fill=(40,61,73,255), width=16)
    draw.line((cx,tower_top-92,cx,tower_top-8), fill=(248,226,181,255), width=13)
    draw.line((cx-27,tower_top-67,cx+27,tower_top-67), fill=(248,226,181,255), width=13)
    # Facade door, warm windows and arch details.
    draw.rectangle((cx-52,1135,cx+52,1330), fill=(63,54,51,255))
    draw.arc((cx-52,1090,cx+52,1195), 180, 360, fill=(237,213,175,255), width=8)
    for wx in [cx-153,cx+153]:
        draw.rounded_rectangle((wx-31,1030,wx+31,1140), radius=28, fill=(255,205,125,255), outline=(112,83,65,255), width=8)
        draw.line((wx,1035,wx,1135), fill=(118,89,67,255), width=6)
        draw.line((wx-26,1084,wx+26,1084), fill=(118,89,67,255), width=6)
    # Shoreline palms frame the church.
    for px, py, lean in [(95,1300,45),(940,1285,-55),(180,1210,28),(875,1195,-35)]:
        end=(px+lean,py-330)
        draw.line((px,py,end[0],end[1]), fill=(76,58,43,255), width=20)
        for j in range(7):
            ang=(-155 + j*30) * math.pi/180
            ex=end[0]+math.cos(ang)*150
            ey=end[1]+math.sin(ang)*90
            draw.line((end[0],end[1],ex,ey), fill=(55,95,66,255), width=14)
            for leaf in range(1,6):
                lx=end[0]+(ex-end[0])*leaf/6
                ly=end[1]+(ey-end[1])*leaf/6
                draw.line((lx,ly,lx-18,ly+16), fill=(69,112,73,255), width=5)

    if scene_index == 2:
        # A small distant sailing vessel suggests the recorded later journey, without depicting a named person.
        sx, sy = 825, 1010
        draw.polygon([(sx-100,sy),(sx+110,sy),(sx+72,sy+42),(sx-68,sy+42)], fill=(57,45,42,255))
        draw.line((sx,sy-210,sx,sy+5), fill=(55,48,43,255), width=11)
        draw.polygon([(sx-7,sy-192),(sx-115,sy-35),(sx-7,sy-35)], fill=(233,220,189,255))
        draw.polygon([(sx+10,sy-165),(sx+102,sy-30),(sx+10,sy-30)], fill=(201,184,153,255))
        # understated memorial marker on the shore
        draw.rectangle((115,1410,143,1525), fill=(202,188,161,255))
        draw.rectangle((84,1444,174,1472), fill=(202,188,161,255))

    # Fine grain and soft vignette for an illustrated, cinematic finish.
    overlay = Image.new("RGBA", (W,H), (0,0,0,0))
    od = ImageDraw.Draw(overlay)
    for side in range(65):
        alpha = int(36 * (1 - side/65))
        od.rectangle((side,side,W-side,H-side), outline=(8,18,29,alpha), width=2)
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    image.save(output, "PNG", optimize=True)
    return {"provider":"Original CMH illustration", "attribution":"Original procedural artwork"}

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


def make_clip(index, image_path, narration, audio_seconds, output):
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
    frames = int(duration * 25)
    zoom = "z='min(zoom+0.0006,1.14)'" if index % 2 == 0 else "z='if(eq(on,1),1.14,max(zoom-0.0006,1.0))'"
    filter_graph = (f"[0:v]scale=2400:1350,zoompan={zoom}:d={frames}:"
                    f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=25,setsar=1[v0]")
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
    if not os.getenv("POLLINATIONS_API_KEY", "").strip():
        raise RuntimeError("Set POLLINATIONS_API_KEY in .env.local before generating scene illustrations.")
    series, church = choose_record(church_id)
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Preparing local preview: {church['name']} | {church['district']}", flush=True)
    story = generate(church)
    voice = quiz.Voice()  # Existing IndicF5 reference voice; no alternate voice fallback.

    global _CURRENT_CHURCH_QUERY
    _CURRENT_CHURCH_QUERY = church["name"] + " " + church["location"] + " " + church["district"] + " Kerala"
    images, audios, image_credits = [], [], []
    for index, scene in enumerate(story["scenes"], start=1):
        image_path = OUT / f"scene_{index:02d}.png"
        image_prompt = STYLE + scene["image_prompt"]
        image_credits.append(fetch_scene(image_prompt, image_path, index))
        audio_path = OUT / f"narration_{index:02d}.wav"
        seconds = voice.speak(scene["narration"], audio_path)
        images.append(image_path)
        audios.append((audio_path, seconds))
        print(f"Scene {index}/4: illustration and cloned narration ready ({seconds:.1f}s)", flush=True)

    clips = []
    for index, (scene, audio, image) in enumerate(zip(story["scenes"], audios, images)):
        clip = OUT / f"clip_{index:02d}.mp4"
        make_clip(index, image, scene["narration"], audio[1], clip)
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
         "[1:a]volume=1.8,acompressor=threshold=0.12:ratio=2.2:attack=15:release=180[voice];"
         "[2:a]volume=1.3[bed];[bed][voice]sidechaincompress=threshold=0.025:ratio=7:attack=80:release=650[duck];"
         "[voice][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=10[a]",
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
        "narration_ml": story["narration"],
        "sources": church["sources"],
        "scene_image_credits": image_credits,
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
    print(f"LOCAL PREVIEW READY (not uploaded): {final.resolve()}", flush=True)
    print(f"Review packet: {(OUT / 'review_packet.json').resolve()}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Create a local, source-backed animated Kerala church-history Short.")
    parser.add_argument("--church-id", help="Optional curated church ID; defaults to the first not-yet-uploaded record.")
    parser.add_argument("--preview", action="store_true", help="Render a local review file; this tool never uploads.")
    args = parser.parse_args()
    if not args.preview:
        parser.error("--preview is required; uploading is intentionally not implemented in this draft.")
    render_preview(args.church_id)


if __name__ == "__main__":
    main()

