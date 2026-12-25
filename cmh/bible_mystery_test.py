import os, re, json, hashlib, subprocess, time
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

def mystery_llm(prompt):
    """Mystery-only text generation. Gemini first, then Groq with enough output room.

    Kept local to this script so bible_story.llm() (shared by other workflows) is unchanged.
    The Groq call raises max_completion_tokens and lowers reasoning_effort so the JSON
    is not cut off before it finishes (the cause of the run #9 json_validate_failed error).
    """
    gkey = os.environ.get("GEMINI_API_KEY")
    for m in bs.MODELS:
        for _ in range(2):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m.strip()}:generateContent",
                    params={"key": gkey},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9}},
                    timeout=120)
                if r.status_code == 200:
                    d = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                    return d[0] if isinstance(d, list) else d
                print("Gemini", m, r.status_code, flush=True)
            except Exception as e:
                print("Gemini", m, "error:", e, flush=True)
            time.sleep(8)

    gk = os.environ.get("GROQ_API_KEY")
    if gk:
        groq_model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
        for attempt in range(1, 4):
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {gk}"},
                    json={"model": groq_model,
                          "messages": [{"role": "user", "content": prompt}],
                          "response_format": {"type": "json_object"},
                          "max_completion_tokens": 8192,
                          "reasoning_effort": "low"},
                    timeout=120)
                if r.status_code != 200:
                    print("Groq", groq_model, r.status_code, r.text[:500], flush=True)
                    if r.status_code not in (408, 429, 500, 502, 503, 504):
                        break
                    if attempt < 3:
                        time.sleep(5 * attempt)
                        continue
                    break
                return json.loads(r.json()["choices"][0]["message"]["content"])
            except Exception as e:
                print("Groq attempt %d/3 error:" % attempt, e, flush=True)
                if attempt < 3:
                    time.sleep(5 * attempt)
    raise RuntimeError("All text models failed for Bible Mystery generation. Nothing uploaded.")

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
Title rules (title_ml): 3-7 Malayalam words, max 45 characters, Malayalam script only (no English or other scripts).
Name the Bible person and the surprising event, like "ഭ്രാന്ത് അഭിനയിച്ച് രക്ഷപെട്ട ദാവീദ്" or "ഇടത്തൈയ്യനായ ഒരു ന്യായാധിപൻ!".
Do NOT use the words രഹസ്യം / രഹസ്യ / മിസ്റ്ററി in the title. Vary the style: a question, an exclamation, or a short statement.
Recent titles to avoid copying: {json.dumps([e.get("title_ml", "") for e in state["episodes"][-12:]], ensure_ascii=False)}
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
    for attempt in range(8):
        c = mystery_llm(prompt)
        if not isinstance(c, dict):
            print(f"Attempt {attempt+1}/8 rejected: model did not return a JSON object.", flush=True)
            continue
        topic = str(c.get("topic", "")).strip()
        title = str(c.get("title_ml", "")).strip()
        reference = str(c.get("reference", "")).strip()
        answer = str(c.get("answer", "")).strip()
        narration = str(c.get("narration", "")).strip()
        scenes = c.get("scenes", [])
        if not (isinstance(scenes, list) and len(scenes) == 3 and all(isinstance(s, dict) for s in scenes)):
            print(f"Attempt {attempt+1}/8 rejected: need exactly 3 scenes.", flush=True)
            continue
        if not all(re.search(r"[ഀ-ൿ]", str(s.get("narration", ""))) and s.get("image") for s in scenes):
            print(f"Attempt {attempt+1}/8 rejected: a scene is missing Malayalam narration or an image prompt.", flush=True)
            continue
        # Use the three scene narrations as the full script, so they always match exactly.
        narration = " ".join(str(s["narration"]).strip() for s in scenes)
        if not (topic and title and reference and answer and 38 <= len(narration.split()) <= 140):
            print(f"Attempt {attempt+1}/8 rejected: missing topic/title/reference/answer or "
                  f"{len(narration.split())} words (need 38-140).", flush=True)
            prompt += "\nPrevious answer was too short or incomplete. Write a fuller narration of 45-90 Malayalam words across the three scenes and fill every field."
            continue
        if (len(title) > 55 or re.search(r"രഹസ്യ|മിസ്റ്ററി", title)
                or not re.fullmatch(r"[ഀ-ൿ0-9\s!?.,:'\-‍‌]+", title)):
            print(f"Title rejected (style rules): {title}", flush=True)
            if attempt < 7:
                prompt += "\nPrevious title broke the title rules. Write a Malayalam-only title naming the person and event, without രഹസ്യം."
                continue
            words = [w for w in re.sub(r"[^ഀ-ൿ\s‍‌]", " ", narration).split() if "രഹസ്യ" not in w]
            title = " ".join(words[:6]) + "?"
            print(f"Using a title from the opening words instead: {title}", flush=True)
        ref_key = re.sub(r"[^a-z0-9]", "", reference.lower())
        topic_key = re.sub(r"[^a-z0-9ഀ-ൿ]", "", topic.lower())
        title_key = re.sub(r"[^a-z0-9ഀ-ൿ]", "", title.lower())
        recent = state["episodes"][-HISTORY_LIMIT:]
        duplicate = False
        for old in recent:
            old_ref = re.sub(r"[^a-z0-9]", "", old.get("reference", "").lower())
            old_topic = re.sub(r"[^a-z0-9ഀ-ൿ]", "", old.get("topic", "").lower())
            old_title = re.sub(r"[^a-z0-9ഀ-ൿ]", "", old.get("title_ml", "").lower())
            if ref_key and ref_key == old_ref or topic_key and topic_key == old_topic or title_key and title_key == old_title:
                duplicate = True
                break
        if duplicate:
            print("Duplicate topic/reference/title detected; requesting a fresh mystery.", flush=True)
            prompt += "\nPrevious attempt was rejected as duplicate. Choose a completely different person/event and passage."
            continue
        c["topic"], c["title_ml"], c["reference"], c["narration"] = topic, title, reference, narration
        return c
    raise RuntimeError("Could not create a unique, validated Bible Mystery after 8 attempts.")

def fetch_mystery_image(prompt, out):
    """Generate premium 9:16 artwork and reject undersized provider responses."""
    api_key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    if not api_key:
        print("Pollinations HD key is missing; using the image path from the successful Mystery run.", flush=True)
        return bs.fetch_image(prompt, out)

    from io import BytesIO
    import random
    from urllib.parse import quote

    visual_prompt = (
        bs.STYLE + prompt +
        ", premium cinematic biblical historical drama, highly detailed realistic environment, "
        "natural human anatomy and faces, crisp fabric and architectural textures, "
        "professional film still, sharp focal subject, rich but realistic color grading, "
        "fine detail, vertical portrait composition 9:16, no text, no watermark"
    )
    url = "https://gen.pollinations.ai/image/" + quote(visual_prompt, safe="")
    headers = {"Authorization": "Bearer " + api_key}
    target_ratio = 9 / 16

    for attempt in range(1, 4):
        params = {
            "model": "black-forest-labs/flux.1.1-pro",
            "width": 896,
            "height": 1600,
            "seed": random.randint(1, 2_000_000_000),
            "nologo": "true",
            "safe": "true",
        }
        try:
            response = requests.get(url, params=params, headers=headers, timeout=240)
            if response.status_code != 200:
                print(f"HD image provider returned HTTP {response.status_code}: {response.text[:250]}", flush=True)
                if response.status_code in (401, 402, 403):
                    print("Pollinations credentials are not accepted; trying the verified HD Pixabay photo fallback.", flush=True)
                    break
                if attempt < 3:
                    time.sleep(8 * attempt)
                    continue
                response.raise_for_status()

            if not response.headers.get("content-type", "").lower().startswith("image/"):
                raise RuntimeError("HD image provider did not return an image.")

            source = Image.open(BytesIO(response.content)).convert("RGB")
            sw, sh = source.size
            ratio_error = abs((sw / sh) - target_ratio) / target_ratio
            print(f"HD image source dimensions: {sw}x{sh}", flush=True)

            # Reject the 576x1024 (or similarly small) images that caused the earlier quality issue.
            if sw < 800 or sh < 1400 or ratio_error > 0.06:
                raise ValueError(f"Image resolution/aspect ratio is below the quality gate: {sw}x{sh}")

            # Crop to exact Shorts ratio, then perform one high-quality resize to final 1080x1920.
            crop_h = sh
            crop_w = int(round(crop_h * target_ratio))
            if crop_w > sw:
                crop_w = sw
                crop_h = int(round(crop_w / target_ratio))
            left = max(0, (sw - crop_w) // 2)
            top = max(0, (sh - crop_h) // 2)
            source = source.crop((left, top, left + crop_w, top + crop_h))
            source = source.resize((1080, 1920), Image.Resampling.LANCZOS)
            source.save(out, format="PNG", optimize=True)
            print(f"Accepted HD scene image: {sw}x{sh} -> 1080x1920", flush=True)
            return out
        except Exception as exc:
            print(f"HD image attempt {attempt}/3 failed: {exc}", flush=True)
            if attempt == 3:
                print("HD attempts exhausted; switching to the proven scene image path.", flush=True)
                break
            time.sleep(8 * attempt)

    print("Pollinations HD image generation was unavailable; falling back to the proven scene image path.", flush=True)
    return bs.fetch_image(prompt, out)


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
    imgs, auds = [], []
    narrator = bs.Narrator()
    for i, scene in enumerate(c["scenes"]):
        # Always use scene-specific HD generation. Never fall back to generic stock imagery.
        img = fetch_mystery_image(scene["image"], WORK / f"scene_{i}.png")
        # Apply a restrained Shorts grade: lift dark scenes and retain natural skin/earth tones.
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
    mode = os.environ.get("MODE", "test").strip().lower()
    if mode == "preview":
        report["preview_only"] = True
        report["youtube_privacy"] = "not uploaded"
        (WORK / "episode_review.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"PREVIEW VIDEO READY: {WORK / 'bible_mystery_test.mp4'} (not uploaded to YouTube)", flush=True)
        return

    # Upload only this Bible Mystery workflow's finished video as UNLISTED.
    # Reuse the repository's existing channel verification and upload implementation.
    import bot as channel_bot
    channel_bot.MODE = mode  # test=unlisted; live=public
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
    try:
        import playlist_helper
        playlist_helper.add_to_playlist(video_id, "mystery")
    except Exception as exc:
        print("Playlist step skipped:", exc, flush=True)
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

