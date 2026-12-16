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
    import time

    history = state["episodes"][-HISTORY_LIMIT:]
    used_refs = [x.get("reference", "") for x in history]
    used_topics = [x.get("topic", "") for x in history]
    used_chapters = set()

    def topic_tokens(value):
        words = re.findall(r"[a-z0-9]+|[\u0d00-\u0d7f]+", str(value).lower())
        stop = {"the", "and", "of", "a", "an", "in", "to", "story", "mystery", "secret"}
        return {word for word in words if len(word) > 1 and word not in stop}

    def chapter_key(value):
        value = re.sub(r"[:：].*$", "", str(value).lower()).strip()
        value = re.sub(r"\s+", " ", value)
        return re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", value)

    for ref in used_refs:
        used_chapters.add(chapter_key(ref))

    # Curated fallback subjects ensure the model has concrete, unused choices
    # instead of repeatedly inventing variations of the same familiar stories.
    topic_pool = [
        ("Balaam's donkey speaks", "Numbers 22"),
        ("The bronze serpent in the wilderness", "Numbers 21"),
        ("Rahab hides the spies", "Joshua 2"),
        ("The sun stands still", "Joshua 10"),
        ("Deborah and Barak", "Judges 4"),
        ("Gideon's fleece", "Judges 6"),
        ("Ruth's loyalty at the threshing floor", "Ruth 3"),
        ("The ark captured by the Philistines", "1 Samuel 4"),
        ("Jonathan's secret attack", "1 Samuel 14"),
        ("David spares Saul in the cave", "1 Samuel 24"),
        ("Solomon's judgment between two mothers", "1 Kings 3"),
        ("Elijah and the widow's flour and oil", "1 Kings 17"),
        ("Elisha and the floating axe head", "2 Kings 6"),
        ("Naaman washes in the Jordan", "2 Kings 5"),
        ("Esther approaches the king", "Esther 5"),
        ("Daniel interprets the writing on the wall", "Daniel 5"),
        ("Jonah and the plant", "Jonah 4"),
        ("The friends lower a man through the roof", "Mark 2"),
        ("Jesus calms the storm", "Mark 4"),
        ("The widow's two small coins", "Mark 12"),
        ("Peter escapes from prison", "Acts 12"),
        ("Paul and Silas sing in prison", "Acts 16"),
        ("Eutychus falls from the window", "Acts 20"),
    ]
    unused_pool = [(topic, ref) for topic, ref in topic_pool if chapter_key(ref) not in used_chapters]
    if not unused_pool:
        unused_pool = topic_pool

    prompt = f"""
Create ONE original Bible Mystery YouTube Short for Christian Melody Hub.
Language: natural spoken Malayalam, Malayalam script.
Audience: Malayalam-speaking Christian viewers.
Choose ONE subject from the suggested unused subjects below, or another genuinely different biblical person, event, object, place, or unusual detail.
Suggested subjects and chapters (prefer the first unused one): {json.dumps(unused_pool[:12], ensure_ascii=False)}
Do not choose any already-used topic, answer, person, event, or Bible chapter.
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

    last_error = None
    for attempt in range(1, 4):
        try:
            c = bs.llm(prompt)
        except SystemExit as exc:
            last_error = str(exc)
            print(f"Text model providers unavailable on attempt {attempt}/3: {last_error}", flush=True)
            # bs.llm already tried every configured provider. Repeating the same
            # failed provider list cannot repair an outage and wastes runner time.
            break
        except Exception as exc:
            last_error = repr(exc)
            print(f"Text generation error on attempt {attempt}/3: {last_error}", flush=True)
            if attempt < 3:
                time.sleep(min(10 * attempt, 30))
            continue

        if not isinstance(c, dict):
            print(f"Attempt {attempt}/3 rejected: provider did not return a JSON object.", flush=True)
            prompt += "\\nReturn a single JSON object with all required fields. Do not return a list or prose."
            continue
        topic = str(c.get("topic", "")).strip()
        title = str(c.get("title_ml", "")).strip()
        reference = str(c.get("reference", "")).strip()
        answer = str(c.get("answer", "")).strip()
        scenes = c.get("scenes", [])
        if not isinstance(scenes, list) or len(scenes) != 3 or not all(isinstance(scene, dict) for scene in scenes):
            print(f"Attempt {attempt}/3 rejected: expected exactly 3 scene objects.", flush=True)
            prompt += "\\nReturn exactly 3 scene objects, each with narration and image fields."
            continue

        scene_narrations = [str(scene.get("narration", "")).strip() for scene in scenes]
        image_texts = [str(scene.get("image", "")).strip() for scene in scenes]
        if not (topic and title and reference and answer):
            print(f"Attempt {attempt}/3 rejected: topic, Malayalam title, Bible reference, or answer is missing.", flush=True)
            prompt += "\\nInclude a non-empty topic, Malayalam title, precise Bible reference, and concise answer."
            continue
        if not all(re.search(r"[\\u0d00-\\u0d7f]", text) for text in scene_narrations):
            print(f"Attempt {attempt}/3 rejected: at least one scene narration is missing Malayalam text.", flush=True)
            prompt += "\\nEach of the three scene narrations must contain natural Malayalam script."
            continue
        if not all(len(image) >= 80 for image in image_texts):
            print(f"Attempt {attempt}/3 rejected: at least one scene image prompt is shorter than 80 characters.", flush=True)
            prompt += "\\nEach scene needs a detailed, distinct English image prompt of at least 80 characters."
            continue

        image_prompts = [re.sub(r"\\W+", " ", image.lower()).strip() for image in image_texts]
        if len(set(image_prompts)) != len(image_prompts):
            print(f"Attempt {attempt}/3 rejected: scene image prompts are repeated.", flush=True)
            prompt += "\\nWrite three distinctly different image prompts that match each scene."
            continue

        # Scene audio is what the viewer hears. Use the scene text as the canonical
        # narration so harmless punctuation or spacing differences in the model's
        # separate full-narration field cannot reject an otherwise usable episode.
        narration = " ".join(scene_narrations)
        word_count = len(narration.split())
        if not (55 <= word_count <= 140):
            print(f"Attempt {attempt}/3 rejected: scene narration has {word_count} words; expected 55-140.", flush=True)
            prompt += "\\nThe three Malayalam scene narrations together must contain 75-105 words."
            continue
        if str(c.get("narration", "")).strip() and re.sub(r"\\s+", " ", str(c.get("narration", "")).strip()) != re.sub(r"\\s+", " ", narration):
            print("Full narration differed from scene audio; using the combined scene narration.", flush=True)
        c["narration"] = narration
        c["scenes"] = [dict(scene, narration=scene_narrations[i], image=image_texts[i]) for i, scene in enumerate(scenes)]

        topic_set = topic_tokens(topic)
        title_set = topic_tokens(title)
        candidate_topic_title = topic_set | title_set
        duplicate_reason = ""
        for old in history:
            old_topic = topic_tokens(old.get("topic", ""))
            old_title = topic_tokens(old.get("title_ml", ""))
            old_answer = topic_tokens(old.get("answer", ""))
            old_topic_title = old_topic | old_title
            overlap = len(candidate_topic_title & old_topic_title) / max(1, min(len(candidate_topic_title), len(old_topic_title)))
            same_topic = overlap >= 0.60 and bool(candidate_topic_title & old_topic_title)
            same_answer = bool(topic_set & old_answer) and len(topic_set & old_answer) >= 2
            if chapter_key(reference) == chapter_key(old.get("reference", "")) or same_topic or same_answer:
                duplicate_reason = old.get("topic", "previous episode")
                break
        if duplicate_reason:
            print(f"Repeated Bible Mystery detected ({duplicate_reason}); selecting a fresh suggested subject.", flush=True)
            prompt += (
                f"\nIMPORTANT: Your last response repeated {duplicate_reason}. "
                f"Do not use that person, answer, event, or chapter. "
                f"Choose a different subject from this fresh list: {json.dumps(unused_pool[attempt % len(unused_pool):] + unused_pool[:attempt % len(unused_pool)], ensure_ascii=False)}"
            )
            continue

        c["topic"], c["title_ml"], c["reference"] = topic, title, reference
        return c

    raise RuntimeError(
        "Could not generate a unique validated Bible Mystery after 3 attempts. "
        f"Last provider error: {last_error or 'No valid unique response returned'}. "
        "No video was uploaded."
    )

def fetch_mystery_image(prompt, out):
    """Generate premium 9:16 artwork and reject undersized provider responses."""
    api_key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("POLLINATIONS_API_KEY is missing; refusing to publish low-quality fallback images.")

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
                    import time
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
        except RuntimeError:
            raise
        except Exception as exc:
            print(f"HD image attempt {attempt}/3 failed: {exc}", flush=True)
            if attempt == 3:
                raise RuntimeError(
                    "Could not generate a verified HD Bible Mystery image after 3 attempts. "
                    "Stopping before upload rather than publishing blurry artwork."
                ) from exc
            import time
            time.sleep(8 * attempt)

    raise RuntimeError(
        "Pollinations HD image generation is unavailable. No generic stock-image fallback is allowed; "
        "stopping before upload to protect visual relevance."
    )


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
