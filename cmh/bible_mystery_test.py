import os, re, json, hashlib, subprocess
from pathlib import Path
import requests
from PIL import Image, ImageEnhance, ImageFilter
import bible_story as bs

ROOT = Path(__file__).resolve().parent
WORK = Path("work_bible_mystery")
WORK.mkdir(exist_ok=True)
STATE = ROOT / "bible_mystery_state.json"
HISTORY_LIMIT = 250

def load_state():
    if STATE.exists():
        data = json.loads(STATE.read_text(encoding="utf-8"))
    else:
        data = {}
    data.setdefault("episodes", [])
    return data

def generate_episode(state):
    history = state["episodes"][-HISTORY_LIMIT:]
    used_refs = [x.get("reference", "") for x in history]
    used_topics = [x.get("topic", "") for x in history]
    prompt = f"""
Create ONE original Bible Mystery YouTube Short for Christian Melody Hub.
Language: natural spoken Malayalam, Malayalam script.
Audience: Malayalam-speaking Christian viewers.
Choose a genuinely different biblical person, event, object, place, or unusual detail.
Do not choose any already-used topic or passage.
Previously used references: {json.dumps(used_refs, ensure_ascii=False)}
Previously used topics: {json.dumps(used_topics, ensure_ascii=False)}
The mystery must be answerable directly from the cited Bible passage. Do not invent details,
speculate, sensationalize, or present disputed interpretations as facts.
Create a suspenseful but respectful 35-45 second script:
- hook in the first 2 seconds
- a clear question
- two or three clues grounded in the passage
- a short pause/invitation to guess
- reveal the answer
- explain it briefly and show the exact Bible reference
- natural subscribe invitation
Return JSON only:
{{"topic":"short unique topic label","title_ml":"short Malayalam title",
"reference":"precise Bible book chapter:verse range",
"answer":"one concise answer",
"narration":"complete Malayalam script, 75-105 Malayalam words",
"scenes":[{{"narration":"first narration segment","image":"English visual prompt"}} ,
{{"narration":"second narration segment","image":"English visual prompt"}},
{{"narration":"third narration segment","image":"English visual prompt"}}],
"hashtags":["MalayalamChristian","BibleMystery","ChristianMelodyHub"]}}
Each scene narration must be a contiguous part of the full narration, in order. Three scene narrations together must equal narration exactly.
For every scene image, write a detailed, scene-specific English visual prompt: show the actual biblical person or event being narrated, the correct ancient setting, period-appropriate clothing and props, meaningful action, and a distinct camera composition. Avoid generic empty corridors, random silhouettes, unrelated people, repeated backgrounds, modern objects, text, logos, and watermarks. Use cinematic historical-drama realism with natural faces, rich but believable colors, visible subject detail, balanced exposure, soft volumetric light, and a clear focal subject.
"""
    for attempt in range(5):
        c = bs.llm(prompt)
        if not isinstance(c, dict):
            continue
        topic = str(c.get("topic", "")).strip()
        title = str(c.get("title_ml", "")).strip()
        reference = str(c.get("reference", "")).strip()
        answer = str(c.get("answer", "")).strip()
        narration = str(c.get("narration", "")).strip()
        scenes = c.get("scenes", [])
        if not (topic and title and reference and answer and
                re.search(r"[\u0d00-\u0d7f]", narration) and
                55 <= len(narration.split()) <= 140 and len(scenes) == 3):
            continue
        if not all(re.search(r"[\u0d00-\u0d7f]", str(s.get("narration", ""))) and s.get("image") for s in scenes):
            continue
        if "".join(str(s["narration"]) for s in scenes).replace(" ", "") != narration.replace(" ", ""):
            continue
        ref_key = re.sub(r"[^a-z0-9]", "", reference.lower())
        topic_key = re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", topic.lower())
        title_key = re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", title.lower())
        recent = state["episodes"][-HISTORY_LIMIT:]
        duplicate = False
        for old in recent:
            old_ref = re.sub(r"[^a-z0-9]", "", old.get("reference", "").lower())
            old_topic = re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", old.get("topic", "").lower())
            old_title = re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", old.get("title_ml", "").lower())
            if ref_key and ref_key == old_ref or topic_key and topic_key == old_topic or title_key and title_key == old_title:
                duplicate = True
                break
        if duplicate:
            print("Duplicate topic/reference/title detected; requesting a fresh mystery.", flush=True)
            prompt += "\nPrevious attempt was rejected as duplicate. Choose a completely different person/event and passage."
            continue
        c["topic"], c["title_ml"], c["reference"] = topic, title, reference
        return c
    raise RuntimeError("Could not create a unique, validated Bible Mystery after 5 attempts.")

def make_mystery_music(total, out):
    """Create a soft, non-pulsing ambient instrumental bed; never use the old beep-like fallback."""
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i",
        "aevalsrc=0.040*sin(2*PI*110*t)+0.030*sin(2*PI*164.81*t)+0.024*sin(2*PI*220*t)+0.016*sin(2*PI*261.63*t)+0.008*sin(2*PI*329.63*t):s=44100:d=" + f"{total:.2f}",
        "-af", f"lowpass=f=850,highpass=f=65,volume=0.75,afade=t=in:d=2,afade=t=out:st={max(total-3,0):.2f}:d=3",
        "-c:a", "libmp3lame", "-b:a", "128k", out
    ]
    subprocess.run(cmd, check=True)
    return out


def main():
    os.environ["VOICE_ENGINE"] = "indicf5"
    os.environ["REQUIRE_CLONE"] = "1"
    state = load_state()
    c = generate_episode(state)
    print("Accepted unique topic:", c["topic"], "|", c["reference"], flush=True)

    bs.WORK = WORK
    bs.W, bs.H = 1080, 1920

    # Keep subtitles in a phone-safe lower-third area for vertical Shorts.
    def mystery_caption_png(text, path):
        from PIL import Image, ImageDraw
        canvas = Image.new("RGBA", (bs.W, bs.H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        top = int(bs.H * 0.70)
        for y in range(top, bs.H):
            alpha = int(175 * (y - top) / max(bs.H - top, 1))
            draw.line([(0, y), (bs.W, y)], fill=(0, 0, 0, alpha))
        fnt = bs.font("Malayalam", 48)
        lines = bs.wrap(draw, text, fnt, int(bs.W * 0.84))
        line_gap = 68
        y = int(bs.H * 0.76) - line_gap * (len(lines) - 1) // 2
        for line in lines:
            width = draw.textlength(line, font=fnt)
            x = (bs.W - width) / 2
            draw.text((x, y), line, font=fnt, fill=(255, 255, 255, 255),
                      stroke_width=3, stroke_fill=(0, 0, 0, 255))
            y += line_gap
        canvas.save(path)

    bs.caption_png = mystery_caption_png
    bs.STYLE = ("cinematic historical-drama biblical illustration, photorealistic painterly detail, "
                "clear visible subject, rich natural colors, balanced exposure, soft volumetric lighting, "
                "ancient Middle East, vertical 9:16 composition, no text, no watermark, ")

    # Bible Mystery only: request larger portrait source images and retain their
    # native resolution so the video encoder can downsample cleanly to 1080x1920.
    def fetch_mystery_hd(prompt, out):
        from io import BytesIO
        from PIL import Image
        data = None
        for attempt in range(4):
            try:
                url = "https://image.pollinations.ai/prompt/" + __import__("urllib.parse", fromlist=["quote"]).quote(bs.STYLE + prompt)
                headers = {}
                if os.environ.get("POLLINATIONS_API_KEY"):
                    headers["Authorization"] = "Bearer " + os.environ["POLLINATIONS_API_KEY"]
                response = requests.get(
                    url,
                    params={"width": 1440, "height": 2560, "seed": __import__("random").randint(1, 10**6),
                            "nologo": "true", "model": "flux"},
                    headers=headers, timeout=240
                )
                if response.status_code == 200 and response.headers.get("content-type", "").startswith("image"):
                    data = response.content
                    break
                print("HD image provider response:", response.status_code, flush=True)
            except Exception as exc:
                print("HD image generation attempt failed:", exc, flush=True)
            import time
            time.sleep(8 * (attempt + 1))
        if data is None:
            raise RuntimeError("Could not generate a high-resolution Bible Mystery scene image; refusing to use a blurry placeholder.")
        image = Image.open(BytesIO(data)).convert("RGB")
        if image.width < 1080 or image.height < 1920:
            raise RuntimeError(f"Image provider returned insufficient resolution: {image.width}x{image.height}")
        image.save(out, format="PNG", optimize=True)
        print(f"HD scene image ready: {image.width}x{image.height}", flush=True)
        return out

    bs.fetch_image = fetch_mystery_hd
    # Portrait-specific rendering: avoid stretching a landscape frame into 9:16.
    original_scene_clip = bs.scene_clip
    def portrait_hd_scene_clip(i, img, text, adur, out):
        dur = adur + bs.GAP
        words = text.split()
        chunks = [" ".join(words[j:j + 6]) for j in range(0, len(words), 6)]
        total_chars = sum(len(c) for c in chunks)
        t = 0.2
        available = adur - 0.2
        segments = []
        for chunk in chunks:
            length = available * len(chunk) / max(total_chars, 1)
            segments.append((t, t + length, chunk))
            t += length
        segments[-1] = (segments[-1][0], dur - 0.4, segments[-1][2])
        caption_files = []
        for j, (start, end, caption) in enumerate(segments):
            caption_path = WORK / f"hd_cap{i}_{j}.png"
            mystery_caption_png(caption, caption_path)
            caption_files.append(caption_path)
        frames = int(dur * 25)
        zoom = "z='min(zoom+0.0006,1.12)'" if i % 2 == 0 else "z='if(eq(on,1),1.12,max(zoom-0.0006,1.0))'"
        # Source is portrait; resize with Lanczos to a portrait canvas before zooming.
        filter_graph = (f"[0:v]scale=1440:2560:force_original_aspect_ratio=increase:flags=lanczos,"
                        f"crop=1440:2560,zoompan={zoom}:d={frames}:"
                        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                        f"s=1080x1920:fps=25,setsar=1[v0]")
        for j, (start, end, _) in enumerate(segments):
            filter_graph += f";[v{j}][{j+1}:v]overlay=enable='between(t,{start:.2f},{end:.2f})'[v{j+1}]"
        filter_graph += f";[v{len(segments)}]fade=t=in:st=0:d=0.5,fade=t=out:st={dur-0.5:.2f}:d=0.5[vout]"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(img)]
        for caption_path in caption_files:
            cmd += ["-i", str(caption_path)]
        cmd += ["-filter_complex", filter_graph, "-map", "[vout]", "-t", f"{dur:.2f}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-r", "25", str(out)]
        subprocess.run(cmd, check=True)
    bs.scene_clip = portrait_hd_scene_clip
    imgs, auds = [], []
    narrator = bs.Narrator()
    for i, scene in enumerate(c["scenes"]):
        img = bs.fetch_image(scene["image"], WORK / f"scene_{i}.png")
        # Apply a restrained Shorts grade: lift dark scenes and retain natural skin/earth tones.
        from PIL import ImageEnhance, ImageFilter
        graded = Image.open(img).convert("RGB")
        graded = ImageEnhance.Brightness(graded).enhance(1.12)
        graded = ImageEnhance.Contrast(graded).enhance(1.08)
        graded = ImageEnhance.Color(graded).enhance(1.10)
        graded = ImageEnhance.Sharpness(graded).enhance(1.12)
        graded = graded.filter(ImageFilter.UnsharpMask(radius=1.2, percent=65, threshold=3))
        graded.save(img, quality=95)
        wav = WORK / f"audio_{i}.wav"
        sec = narrator.speak(scene["narration"], wav)
        imgs.append(img)
        auds.append((wav, sec))
        print(f"Scene {i+1}/3 rendered with cloned voice ({sec:.1f}s)", flush=True)

    clips = []
    for i, (scene, audio, img) in enumerate(zip(c["scenes"], auds, imgs)):
        clip = WORK / f"clip_{i}.mp4"
        bs.scene_clip(i, img, scene["narration"], audio[1], clip)
        clips.append(clip)
    concat = WORK / "clips.txt"
    concat.write_text("\n".join(f"file '{p.resolve()}'" for p in clips), encoding="utf-8")
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(WORK/"video.mp4")], check=True)

    audio_list = WORK / "audio.txt"
    audio_list.write_text("\n".join(f"file '{p[0].resolve()}'" for p in auds), encoding="utf-8")
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(audio_list),"-c","copy",str(WORK/"narration.wav")], check=True)
    total = bs.duration(WORK / "narration.wav") + 1
    music = make_mystery_music(total, str(WORK / "music.mp3"))
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",str(WORK/"video.mp4"),"-i",str(WORK/"narration.wav"),"-i",music,
                    "-filter_complex","[2:a]volume=0.055[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                    "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-shortest",str(WORK/"bible_mystery_test.mp4")],check=True)
    bs.thumbnail(imgs[0], c["title_ml"], WORK / "thumbnail.jpg")
    report = {"topic":c["topic"],"title_ml":c["title_ml"],"reference":c["reference"],
              "answer":c["answer"],"narration":c["narration"],"hashtags":c.get("hashtags",[])}
    (WORK/"episode_review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    # Upload only this Bible Mystery workflow's finished video as UNLISTED.
    # Reuse the repository's existing channel verification and upload implementation.
    import bot as channel_bot
    channel_bot.MODE = os.environ.get("MODE", "test").strip().lower()  # test=unlisted; live=public
    if channel_bot.MODE not in ("test", "live"):
        raise RuntimeError("MODE must be test or live; refusing upload.")
    privacy = "public" if channel_bot.MODE == "live" else "unlisted"
    description = (
        f"{c['narration']}\n\n"
        f"📖 Bible Reference: {c['reference']}\n\n"
        "Subscribe to Christian Melody Hub for more Bible mysteries, faith and inspiration.\n\n"
        + " ".join("#" + re.sub(r"[^\w]", "", str(tag).lstrip("#")) for tag in c.get("hashtags", [])[:10])
    )
    tags = [str(tag).strip("# ") for tag in c.get("hashtags", [])[:15]]
    video_id = channel_bot.upload_video(
        WORK / "bible_mystery_test.mp4",
        c["title_ml"] or "ബൈബിൾ മിസ്റ്ററി | Christian Melody Hub",
        description,
        tags,
        thumbnail=WORK / "thumbnail.jpg",
    )
    report["youtube_video_id"] = video_id
    report["youtube_url"] = f"https://youtu.be/{video_id}"
    report["youtube_privacy"] = privacy
    # Save topic history only after the YouTube upload succeeds.
    state["episodes"].append({**report,"script_hash":hashlib.sha256(c["narration"].encode()).hexdigest()})
    STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (WORK / "episode_review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"{privacy.upper()} YOUTUBE UPLOAD COMPLETE:", report["youtube_url"], flush=True)

if __name__ == "__main__":
    main()
